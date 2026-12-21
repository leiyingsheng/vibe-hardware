"""KiCad 10 多工程入口。仅 new 和 continue 创建项目，review 在临时副本中分析。"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import yaml
from create import new
from scan import parse, children, get
from check_readability import parse as parse_sheet
from audit import validate

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "vendor"
CONFIG = Path("资料/设计规则/hardware-design.yaml")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+"\n",encoding="utf-8")


def inside(root, relative):
    """拒绝越出当前工程的跨页引用和库文件，避免带入其他工程的数据。"""
    p = (root / relative).resolve()
    if not p.is_relative_to(root.resolve()):
        raise ValueError(f"工程外文件须先本地化 {relative}")
    return p


def sheets(project):
    """只遍历根图实际引用的子图，跳过同目录无关草稿。"""
    root = project.parent
    pending = [project.with_suffix(".kicad_sch")]
    found = []
    while pending:
        page = pending.pop()
        if page in found:
            continue
        doc = parse_sheet(page.read_text(encoding="utf-8-sig"))
        found.append(page)
        for item in children(doc,"sheet"):
            filename = next(p[2] for p in children(item,"property") if p[1].replace(" ","").lower()=="sheetfile")
            file = inside(root, page.parent / filename)
            if file.suffix != ".kicad_sch":
                raise ValueError("非法子页引用")
            pending.append(file)
    return found


def snapshot(project, work):
    """按主工程引用复制设计及本地库，输出指纹。忽略此前的备份和报告。"""
    root = project.parent
    files = [project, project.with_suffix(".kicad_pcb"), *sheets(project)]
    for f in [root/"fp-lib-table", root/"sym-lib-table", project.with_suffix(".kicad_dru")]:
        if f.is_file():
            files.append(f)
    # 从本地库表定位嵌套库。仅复制设计依赖，不能把整个项目的历史与报告带入新副本。
    for table in (root/"fp-lib-table",root/"sym-lib-table"):
        if table.is_file():
            import re
            for uri in re.findall(r'\(uri\s+"([^"]+)"',table.read_text(encoding="utf-8")):
                prefix = "$"+"{KIPRJMOD}/"
                if uri.startswith(prefix):
                    lib=inside(root,uri[len(prefix):])
                    if lib.is_dir():
                        files.extend(lib.glob("*.kicad_mod"))
                        files.extend(lib.glob("*.kicad_sym"))
                    elif lib.is_file():
                        files.append(lib)
    for mask in ("*.kicad_sym", "*.pretty/*.kicad_mod", "*.kicad_wks"):
        files.extend(root.glob(mask))
    hashes = {}
    for src in sorted(set(files)):
        dest = work / src.relative_to(root)
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(inside(root,src), dest)
        hashes[str(src.relative_to(root))] = hashlib.sha256(dest.read_bytes()).hexdigest()
    return hashes


def draft(project):
    """记录工程中的设计事实，电流、阻抗等未知约束由后续设计补充。"""
    board = parse(project.with_suffix(".kicad_pcb").read_text())
    return dict(version=1, project=project.stem, requirements=[], pcb={}, schematic={}, apart=[],
                observed=dict(source="KiCad",layers=[x[1] for x in get(board,"layers") if x[1].endswith(".Cu")],
                pages=[str(p.relative_to(project.parent)) for p in sheets(project)],
                footprints=len(children(board,"footprint")),
                rules_mm=read(project).get("board",{}).get("design_settings",{}).get("rules",{})))


def config(project):
    """仅载入工程自己的约束。错误配置直接报告，不能退回通用模式掩盖错误。"""
    path = inside(project.parent,CONFIG)
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data,dict) or data.get("version")!=1 or data.get("project")!=project.stem:
        raise ValueError("设计约束版本或工程名不匹配")
    if set(data)-{"version","project","requirements","observed","pcb","schematic","apart","variant"}:
        raise ValueError("未知配置项")
    validate(data.get("pcb",{}))
    if not isinstance(data.get("apart",[]),list) or not isinstance(data.get("requirements",[]),list):
        raise ValueError("apart 和 requirements 必须是列表")
    if not isinstance(data.get('schematic',{}),dict) or set(data.get('schematic',{}))-{"sheets","assembly"}:
        raise ValueError("原理图配置有误")
    for q in data.get("requirements",[]):
        if not isinstance(q,dict) or not all(q.get(k) for k in ("item","source","status")):
            raise ValueError("需求应注明内容、来源、确认状态")
    return data


def constrain(placement, profile, apart):
    """在向上 Y 轴的布局坐标系中应用物理禁放区，缺少关注器件时拒绝静默跳过。"""
    import math
    refs = [p["ref"] for p in placement["parts"]]
    for ref in profile.get("required",[]):
        if refs.count(ref)!=1 or any(r.startswith(ref+"#") for r in refs):
            raise ValueError("布局缺少或重复位号 "+ref)
    for a,b,mm in apart:
        if a==b or not math.isfinite(mm) or mm<=0:
            raise ValueError("间距约束无效")
        for ref in (a,b):
            if refs.count(ref)!=1 or any(r.startswith(ref+"#") for r in refs):
                raise ValueError("缺少或重复位号 "+ref)
        placement["apart"].append(dict(a=a,b=b,min=mm))
    placement["keepouts"].extend(dict(name=f"H{i}",circle=[x,-y,keep],side="both")
        for i,(x,y,_,keep) in enumerate(profile.get("holes",[]),1))


def check(project, out, baseline, work):
    """先生成同一副本的原生证据，再执行开源分析和项目检查，保留各自原始输出。"""
    def run(log, *cmd, findings=False):
        # 仅特定检查用 1 表示发现差异。工具崩溃、无报告或输入异常必须暴露。
        with (out / log).open("w") as stdout, (out / "stderr.txt").open("a") as stderr:
            print(f"[{log}]", file=stderr, flush=True)
            result = subprocess.run(cmd, cwd=work, stdout=stdout, stderr=stderr)
        if result.returncode and (not findings or result.returncode != 1 or
                                  not (out / log).stat().st_size):
            raise RuntimeError(f"{log} 未完成，退出码 {result.returncode}，查看 stderr.txt")
        return result.returncode

    cfg=config(project)
    save(out / "inputs.json", snapshot(project, work))
    save(out / "constraints.json", cfg)
    save(out / "observed.json", draft(project))
    pcb = work / project.with_suffix(".kicad_pcb").name
    sch = work / project.with_suffix(".kicad_sch").name
    py = (sys.executable, "-B")
    xml = out / "net.xml"
    run("net.txt", "kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", xml, sch)
    run("erc.txt", "kicad-cli", "sch", "erc", "--severity-all", "--format", "json",
        "-o", out / "erc.json", sch)
    run("drc.txt", "kicad-cli", "pcb", "drc", "--refill-zones", "--all-track-errors",
        "--schematic-parity", "--severity-all", "--format", "json", "-o", out / "drc.json", pcb)
    erc = [v for s in read(out / "erc.json")["sheets"] for v in s["violations"]]
    drc = read(out / "drc.json")
    pins = run("pads.txt", *py, VENDOR / "john/check_pin_pad.py", xml, "--pcb", pcb, findings=True)
    if baseline:
        # 先由严格校验输入结构的比较器排除无效网表，再核对 DNP 与字段。
        changes = [run("kei.txt", *py, VENDOR / "keitark/compare_connectivity.py", baseline, xml,
                       findings=True),
                   run("john.txt", *py, VENDOR / "john/compare_netlist.py", baseline, xml,
                       "--names", findings=True)]
    else:
        changes = None
    mods = sorted(work.rglob("*.kicad_mod"))
    if mods:
        run("fp.txt", *py, VENDOR / "hminhphi/fp_sizes.py", *mods)
    pages=sheets(work/project.name)
    if len({p.name for p in pages})!=len(pages):
        raise ValueError("存在同名子图，需显式区分后再做逐脚检查")
    profile=cfg.get("schematic",{})
    options=[]
    if profile:
        save(out/"drawing-profile.json",profile)
        options=["--profile",out/"drawing-profile.json"]
    run("read.json", *py, HERE / "check_readability.py", *pages, *options,
        "--xml", xml, findings=True)
    drawing = read(out / "read.json")
    groups = [g for page in drawing["sheets"].values() for g in page["groups"]]
    save(out/"board-profile.json",cfg.get("pcb",{}))
    run("audit.json", *py, HERE / "audit.py", pcb, "--profile", out/"board-profile.json")
    board = read(out / "audit.json")
    run("import.txt", *py, VENDOR / "studio/placement_from_kicad.py", pcb,
        "-o", out / "placement.json")
    placement = read(out / "placement.json")
    if not placement["parts"] or len(placement["parts"]) != read(out/"observed.json")["observed"]["footprints"]:
        raise ValueError("空板或布局导入不完整，检查原生报告")
    constrain(placement, board["profile"],cfg.get("apart",[]))
    save(out / "profiled.json", placement)
    run("profiled.txt", *py, VENDOR / "studio/placement_check.py", out / "profiled.json",
        findings=True)
    lines = (out / "profiled.txt").read_text().splitlines()
    if not lines or not lines[-1].startswith("SUMMARY "):
        raise ValueError("缺少布局统计")
    happy = VENDOR / "happy"
    run("happy-sch.txt", *py, happy / "kicad/scripts/analyze_schematic.py", sch,
        "-o", out / "sch.json")
    run("happy-pcb.txt", *py, happy / "kicad/scripts/analyze_pcb.py", pcb, "--full",
        "--proximity", "--schematic", out / "sch.json", "-o", out / "pcb.json")
    run("happy-emc.txt", *py, happy / "emc/scripts/analyze_emc.py", "-s", out / "sch.json",
        "-p", out / "pcb.json", "-o", out / "emc.json")
    # 原生违规、项目限制与通用启发式分开汇总，禁止用任一总数代替投板结论。
    return {
        "status": "screening_only", "kicad": drc["kicad_version"],
        "erc_active": sum(not v.get("excluded") for v in erc),
        "erc_excluded": sum(bool(v.get("excluded")) for v in erc),
        "drc": {k: len(drc[k]) for k in ("violations", "unconnected_items", "schematic_parity", "ignored_checks")},
        "pin_pad_diff": bool(pins), "baseline_diff_codes": dict(zip(("keitark", "john"), changes)) if changes else None, "library_files": len(mods),
        "direct": sum(g["status"] == "direct" for g in groups), "groups": len(groups),
        "assembly": drawing["assembly"]["issues"], "layout_total": lines[-1],
        "project_layout": [x for x in lines if x.startswith(("ERROR KEEPOUT", "ERROR CLOSE"))],
        "pcb": {k: board[k] for k in ("mounts", "holes_missing", "pad_outliers", "unresolved", "no_box")},
        "bends": len(board["bends"]), "shortcuts": board["shortcuts"],
        "manufacturing": board["manufacturing"],
        "project": project.stem, "variant":cfg.get("variant"), "profile":bool(cfg),
        "unchecked":[k for k,v in {"holes":board["profile"].get("holes"),"pair_endpoints":board["profile"].get("pairs"),
            "reference":board["profile"].get("reference"),"rf":board["proximity"],"assembly":profile.get("assembly"),
            "direct_wires":groups,"baseline":baseline,"local_footprints":mods}.items() if not v],
        "width_steps":dict(Counter(v["net"] for v in board["width_steps"])),
        "proximity": board["proximity"],
        "emc": read(out / "emc.json")["trust_summary"]["by_confidence"],
    }


def main():
    """从空目录创建、准备可回退的编辑副本，或只读复核现有板。"""
    cli=argparse.ArgumentParser(description=__doc__)
    modes=cli.add_subparsers(dest="mode",required=True)
    fresh=modes.add_parser("new")
    fresh.add_argument("directory",type=Path)
    fresh.add_argument("--demo",action="store_true")
    fresh.add_argument("--size",type=float,nargs=2,metavar=("WIDTH_MM","HEIGHT_MM"))
    for mode in ("continue","review","init"):
        p=modes.add_parser(mode)
        p.add_argument("project",type=Path)
        if mode!="init":
            p.add_argument("out",type=Path)
        if mode=="review":
            p.add_argument("--baseline",type=Path)
    args=cli.parse_args()
    try:
        if args.mode=="new":
            project=new(args.directory.absolute(),args.demo,args.size)
        else:
            project=args.project.resolve(strict=True)
            if project.suffix!=".kicad_pro":
                raise ValueError("请选择 .kicad_pro 主工程")
        if args.mode in ("init","new"):
            data=draft(project)
            if args.mode=="new" and args.demo:
                data["schematic"]={"sheets":{project.stem+".kicad_sch":{
                    "input":["J1.1","R1.1"],"sense":["R1.2","J3.1","R2.1"],"return":["R2.2","J2.1"]}}}
                data["pcb"]={"nets":["/IN","/SENSE","/RETURN"]}
            dest=inside(project.parent,CONFIG)
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open("x",encoding="utf-8") as f:
                yaml.safe_dump(data,f,allow_unicode=True,sort_keys=False)
            print(project,dest)
            return 0
        out=args.out.resolve()
        if args.mode=="continue":
            cfg=config(project)
            out.mkdir(parents=True,exist_ok=False)
            target=out/"design"
            target.mkdir()
            save(out/"inputs.json",snapshot(project,target))
            if cfg:
                (target/CONFIG).parent.mkdir(parents=True)
                shutil.copyfile(project.parent/CONFIG,target/CONFIG)
            subprocess.run(["kicad-cli","sch","export","netlist","--format","kicadxml",
                "-o",out/"before.xml",target/project.with_suffix(".kicad_sch").name],cwd=target,check=True)
            print(target/project.name,out/"before.xml")
            return 0
        baseline=args.baseline.resolve(strict=True) if args.baseline else None
        out.mkdir(parents=True,exist_ok=False)
        with tempfile.TemporaryDirectory() as folder:
            result=check(project,out,baseline,Path(folder))
        save(out/"summary.json",result)
        print("筛查完成，需复核风险和未覆盖项",out/"summary.json")
        return 0
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,IndexError,AttributeError,
            StopIteration,yaml.YAMLError,subprocess.CalledProcessError) as exc:
        print("未完成",exc,file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
