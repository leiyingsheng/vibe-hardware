"""只读检查 KiCad 图上真实导线、重复标签和可选装配约束。Python 3.10+。"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET


def parse(text):
    """读取 S 表达式，保留引号内的括号和转义，不接受截断的图纸。"""
    stack = [[]]
    for m in re.finditer(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+|"', text):
        t = m.group()
        if t == '(':
            stack.append([])
        elif t == ')':
            if len(stack) < 2 or not stack[-1]:
                raise ValueError("括号或节点异常")
            item = stack.pop()
            stack[-1].append(item)
        elif t == '"':
            raise ValueError("字符串未闭合")
        else:
            stack[-1].append(re.sub(r'\\(["\\])', r'\1', t[1:-1]) if t[0] == '"' else t)
    if len(stack) != 1 or len(stack[0]) != 1 or stack[0][0][0] != "kicad_sch":
        raise ValueError("需要完整的 KiCad 原理图")
    return stack[0][0]


def children(node, key):
    return [v for v in node if isinstance(v, list) and v[0] == key]


def first(node, key, default=None):
    items = children(node, key)
    return items[0][1:] if items else default


def point(coords):
    """统一到 KiCad 整数坐标，避免浮点旋转误差。"""
    return tuple(round(float(v)*1_000_000) for v in coords[:2])


def mm(pt):
    return [v/1_000_000 for v in pt]


def transform(sym, pos):
    """引脚在库中的 y 方向与纸面相反。先旋转，再按纸面轴镜像。"""
    at = first(sym, "at")
    x, y = point(at)
    a, b = point(pos)
    b = -b
    angle = float(at[2]) if len(at) > 2 else 0
    if angle % 90:
        raise ValueError("无法定位非正交符号")
    for _ in range(int(angle // 90) % 4):
        a, b = b, -a
    axis = first(sym, "mirror", [""])[0]
    if axis == "x":
        b = -b
    if axis == "y":
        a = -a
    return x+a, y+b


def pin_map(doc):
    """匹配嵌入库的单元、共用引脚及符号样式。无法解析时显式列出。"""
    libs = {v[1]: v for v in children(first(doc, "lib_symbols", []), "symbol")}
    pins, unknown = defaultdict(list), []
    for sym in children(doc, "symbol"):
        ref = next((v[2] for v in children(sym, "property") if v[1] == "Reference"), "")
        if ref.startswith("#"):
            continue
        lib = libs.get(first(sym, "lib_id", [""])[0])
        if not lib or not ref or children(lib, "extends"):
            unknown.append(ref or "?")
            continue
        unit = int(first(sym, "unit", [1])[0])
        style = int(first(sym, "body_style", first(sym, "convert", [1]))[0]) or 1
        for block in [lib] + children(lib, "symbol"):
            if block is not lib:
                suffix = re.search(r"_(\d+)_(\d+)$", block[1])
                if not suffix or int(suffix[1]) not in (0,unit) or int(suffix[2]) not in (0,style):
                    continue
            for pin in children(block, "pin"):
                key = ref+"."+first(pin, "number")[0]
                pins[key].append(transform(sym, first(pin, "at")))
    return pins, unknown


def check_sheet(doc, groups):
    """按纸面几何建图。名称相同的标签或电源符号绝不合并两段导线。"""
    pins, unknown = pin_map(doc)
    wires = []
    for wire in children(doc, "wire"):
        pts = [point(q[1:]) for q in children(first(wire,"pts",[]),"xy")]
        if len(pts)<2:
            raise ValueError("导线缺少端点")
        wires.extend(zip(pts,pts[1:]))
    junctions = {point(first(j,"at")) for j in children(doc,"junction")}
    labels = [(q[1],point(first(q,"at"))) for k in ("label","global_label","hierarchical_label")
              for q in children(doc,k)]
    # 无接点的十字交叉不形成节点。缺失接点的 T 形连接单列，不能据此判定电气连通。
    nodes = {p for ab in wires for p in ab} | junctions
    terminals = {p for ps in pins.values() for p in ps} | {p for _,p in labels}
    adjacent = defaultdict(set)
    for a,b in wires:
        dx,dy = b[0]-a[0],b[1]-a[1]
        ordered = sorted(p for p in nodes if min(a[0],b[0])<=p[0]<=max(a[0],b[0])
                         and min(a[1],b[1])<=p[1]<=max(a[1],b[1])
                         and (p[0]-a[0])*dy==(p[1]-a[1])*dx)
        for u,v in zip(ordered,ordered[1:]):
            adjacent[u].add(v)
            adjacent[v].add(u)
    # 只沿导线追踪，电阻、电容、开关以及总线入口均不作为短路处理。
    islands = {}
    for pt in sorted(nodes | terminals):
        if pt in islands:
            continue
        todo = [pt]
        while todo:
            p = todo.pop()
            if p in islands:
                continue
            islands[p] = pt
            todo.extend(adjacent[p])
    names, members = defaultdict(list), defaultdict(set)
    for ref,points in pins.items():
        for p in points:
            members[islands[p]].add(ref)
    for name,p in labels:
        names[name].append(p)
    repeats = {}
    for name,pts in names.items():
        if len({islands[p] for p in pts}) > 1:
            repeats[name] = [dict(at_mm=mm(p),pins=sorted(members[islands[p]])) for p in pts]
    results = []
    ambiguous = {islands[p] for p in nodes-junctions if len(adjacent[p])>=3}
    labelled = {p for _,p in labels}
    for name,keys in groups.items():
        if not isinstance(keys,list) or len(set(keys)) < 2 or not all(isinstance(k,str) for k in keys):
            raise ValueError("每组至少指定两个不同引脚")
        missing = [k for k in keys if len(pins[k])!=1 or (not adjacent[pins[k][0]] and pins[k][0] not in labelled)
                   or islands[pins[k][0]] in ambiguous]
        split = defaultdict(list)
        for k in keys:
            if k not in missing:
                split[islands[pins[k][0]]].append(k)
        status = "unresolved" if missing else ("direct" if len(split)==1 else "split")
        results.append(dict(group=name,status=status,unknown=missing,paths=list(split.values())))
    return dict(wires=len(wires),junctions=len(junctions),labels=len(labels),
                global_labels=len(children(doc,"global_label")),repeated=repeats,
                missing_junctions=[mm(p) for p in sorted(nodes-junctions) if len(adjacent[p])>=3],
                four_way=[mm(p) for p in sorted(junctions) if len(adjacent[p])>=4],
                unresolved_symbols=unknown,groups=results)


def crosscheck(root, sheets):
    """按引脚集合核对 XML 电气网，防止仅凭图上重合给出通过结论。"""
    node_nets = defaultdict(set)
    for n in root.findall("nets/net"):
        for t in n.findall("node"):
            node_nets[t.get("ref")+"."+t.get("pin")].add(n.get("name"))
    for page in sheets.values():
        for group in page["groups"]:
            nets = [node_nets[k] for path in group["paths"] for k in path]
            group["net_names"] = sorted(set().union(*nets))
            if group["status"]=="direct" and (any(len(n)!=1 for n in nets) or len(group["net_names"])!=1):
                group["status"]="net_mismatch"


def assembly(root, rules):
    """用指定版本的 KiCad XML 核对 DNP、互斥和明确要求的标称值。"""
    parts = root.findall("components/comp")
    if not parts or root.tag!="export":
        raise ValueError("需要 KiCad XML 网表")
    index = {c.get("ref"):c for c in parts}
    if len(parts)!=len(index):
        raise ValueError("重复位号")
    dnp = {ref for ref,c in index.items() if c.find("property[@name='dnp']") is not None}
    issues = []
    for refs in rules.get("one_of",[]):
        if not isinstance(refs,list) or len(set(refs))<2:
            raise ValueError("互斥组无效")
        if set(refs)-index.keys() or len(set(refs)-dnp)!=1:
            issues.append(["one_of",refs])
    for key in ("fitted","dnp"):
        for ref in rules.get(key,[]):
            if ref not in index or (ref in dnp)!=(key=="dnp"):
                issues.append([key,ref])
    for ref,value in rules.get("values",{}).items():
        if ref not in index or index[ref].findtext("value")!=value:
            issues.append(["value",ref,value])
    return dict(dnp=sorted(dnp),issues=issues)


def main():
    """按显式路径读取图纸，审核报告发至标准输出。项目模式要求每个配置页存在。"""
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sheets",nargs="+",type=Path)
    ap.add_argument("--profile",type=Path)
    ap.add_argument("--xml",type=Path)
    args=ap.parse_args()
    cfg=json.loads(args.profile.read_text(encoding="utf-8")) if args.profile else {}
    if set(cfg)-{"sheets","assembly"} or (args.profile and not (cfg.get("sheets") or cfg.get("assembly"))):
        raise ValueError("配置缺项或未知字段")
    rules=cfg.get("assembly",{})
    if set(rules)-{"dnp","fitted","one_of","values"} or (rules and not args.xml):
        raise ValueError("请核对装配配置并提供 --xml")
    checks=cfg.get("sheets",{})
    if any(not isinstance(groups,dict) or not groups for groups in checks.values()):
        raise ValueError("指定图页必须配置至少一个引脚组")
    if len({f.name for f in args.sheets})!=len(args.sheets) or set(checks)-{f.name for f in args.sheets}:
        raise ValueError("缺少配置页或存在同名页")
    report={"sheets":{}, "assembly":None}
    failed=False
    for f in args.sheets:
        data=f.read_bytes()
        result=check_sheet(parse(data.decode("utf-8-sig")),checks.get(f.name,{}))
        result["sha256"]=hashlib.sha256(data).hexdigest()
        report["sheets"][f.name]=result
        failed |= any(g["status"]!="direct" for g in result["groups"])
    if args.xml:
        raw=args.xml.read_bytes()
        root=ET.fromstring(raw)
        report["assembly"]=assembly(root,rules)
        crosscheck(root, report["sheets"])
        failed |= any(g["status"]=="net_mismatch" for page in report["sheets"].values() for g in page["groups"])
        report["assembly"]["sha256"]=hashlib.sha256(raw).hexdigest()
        failed |= bool(report["assembly"]["issues"])
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return int(failed)


if __name__=="__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, IndexError, KeyError, TypeError, AttributeError, ET.ParseError) as exc:
        print("无法完成检查",exc,file=sys.stderr)
        sys.exit(2)

