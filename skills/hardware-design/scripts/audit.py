"""KiCad 10 离线几何检查。仅向标准输出写 JSON，不编辑工程。"""
import argparse
from collections import defaultdict, Counter
import hashlib
import heapq
import json
import math
from pathlib import Path
import re
from scan import parse, children, get, xy


def val(node, key, default=""):
    """缺字段不能当作零尺寸或已连接。"""
    return get(node, key)[0] if children(node, key) else default


def project(fp, pt):
    """将已落板的局部坐标转成板坐标。背面实例已翻面，不能再次镜像。"""
    x, y = xy(fp)
    a = math.radians(float((get(fp, "at") + [0])[2]))
    u, v = pt
    return x + u*math.cos(a) + v*math.sin(a), y - u*math.sin(a) + v*math.cos(a)


def box(fp):
    """仅使用本面直线、多边形、矩形外框的轴对齐包围盒，缺失时返回未知。"""
    pts = []
    side = val(fp, "layer").split(".")[0]
    for g in fp:
        if not isinstance(g, list) or val(g, "layer") != side + ".CrtYd":
            continue
        if g[0] == "fp_poly":
            pts.extend(tuple(map(float, p[1:3])) for p in children(get(g, "pts"), "xy"))
        elif g[0] in ("fp_line", "fp_rect"):
            (x, y), (u, v) = xy(g, "start"), xy(g, "end")
            pts.extend([(x, y), (u, v)])
            if g[0] == "fp_rect":
                pts.extend([(x, v), (u, y)])
        else:
            return None
    if len(pts) < 3:
        return None
    xs, ys = zip(*(project(fp, p) for p in pts))
    return (min(xs), min(ys), max(xs), max(ys))


def gap(a, b):
    """包围盒之间的平面净距，投影相交取零。"""
    return math.hypot(max(a[0]-b[2], b[0]-a[2], 0), max(a[1]-b[3], b[1]-a[3], 0))


def arc_length(a, m, b):
    """按中点选大弧或小弧，退化几何不允许静默换成弦长。"""
    u, v = math.dist(a, m), math.dist(m, b)
    cross = abs((m[0]-a[0])*(b[1]-a[1]) - (m[1]-a[1])*(b[0]-a[0]))
    if cross < 1e-12:
        raise ValueError("退化圆弧")
    radius = u*v*math.dist(a, b)/(2*cross)
    return sum(2*radius*math.asin(min(1, d/(2*radius))) for d in (u, v))


def path(lines, vias, source, target, layers):
    """同网同层精确端点建图。仅显式过孔连层，找不到路径时不猜测焊盘内连接。"""
    graph = defaultdict(list)
    def join(a, b, length):
        graph[a].append((b, length))
        graph[b].append((a, length))
    for layer, a, b, _, length in lines:
        join((layer, *a), (layer, *b), length)
    for via in vias:
        first, last = get(via, "layers")[:2]
        i, j = sorted((layers.index(first), layers.index(last)))
        for k in range(i, j):
            join((layers[k], *xy(via)), (layers[k+1], *xy(via)), 0)
    def locate(end):
        layer, coord = end
        return [p for p in graph if p[0] == layer and math.dist(p[1:], coord) < 0.001]
    start, finish = locate(source), locate(target)
    if len(start) != 1 or len(finish) != 1:
        return None
    todo, seen = [(0., start[0])], set()
    while todo:
        dist, p = heapq.heappop(todo)
        if p in seen:
            continue
        seen.add(p)
        if p == finish[0]:
            return round(dist, 6)
        for q, length in graph[p]:
            if q not in seen:
                heapq.heappush(todo, (dist+length, q))
    return None


def inside(p, polygon):
    """按奇偶规则筛查已填充多边形投影，包括折返桥连接的内孔。"""
    x, y = p
    hit = False
    for (u, v), (w, z) in zip(polygon, polygon[1:]+polygon[:1]):
        if (v > y) != (z > y) and x < u+(y-v)*(w-u)/(z-v):
            hit = not hit
    return hit


def sample_return(lines, planes, mapping, step):
    """仅抽样直线段中心投影。铜区外可能还有同网走线、焊盘或其他回流。"""
    gaps, unknown, count = [], set(), 0
    for layer, a, b, _, length in lines:
        ref = mapping.get(layer)
        if not ref or not planes.get(ref):
            unknown.add(layer)
            continue
        n = max(1, math.ceil(length/step))
        missing = []
        for i in range(n+1):
            p = tuple(round(u+(v-u)*i/n, 6) for u, v in zip(a, b))
            count += 1
            if not any(inside(p, poly) for poly in planes[ref]):
                missing.append(p)
        if missing:
            gaps.append(dict(layer=layer, reference=ref, first=missing[0], last=missing[-1],
                             samples_missing=len(missing)))
    return dict(samples=count, unknown_layers=sorted(unknown), outside_fill=gaps)


def shortcuts(turns, protected):
    """只找同宽两段可几何直连的候选。排除固定端点，障碍和电气复核交给设计者。"""
    for (net,layer,p), ends in turns.items():
        if len(ends)!=2 or (net,*p) in protected:
            continue
        (a,w),(b,t) = ends
        dx,dy = abs(a[0]-b[0]),abs(a[1]-b[1])
        saving = math.dist(a,p)+math.dist(p,b)-math.dist(a,b)
        if a!=b and w==t and min(dx,dy,abs(dx-dy)) < .000001 and saving > .0001:
            yield dict(net=net,layer=layer,start=a,turn=p,end=b,saving_mm=round(saving,5))


def manufacturing(board, project):
    """比较项目中的全局制造下限。域规则、焊盘形状、覆铜和净距由原生 DRC 复核。"""
    settings=project.get("board",{}).get("design_settings",{})
    rules=settings.get("rules",{})
    result=dict(limits_mm={}, below=[], ignored=[k for k,v in settings.get("rule_severities",{}).items() if v=="ignore"],
                exclusions=len(settings.get("drc_exclusions",[])))
    for key in ("min_track_width","min_via_diameter","min_through_hole_diameter","min_via_annular_width","min_clearance"):
        result["limits_mm"][key]=rules.get(key)
    def check(item,key,value,at):
        lower=rules.get(key)
        if lower is not None and value+1e-9 < lower:
            result["below"].append(dict(rule=key,mm=round(value,8),at=at,net=val(item,"net")))
    for seg in children(board,"segment")+children(board,"arc"):
        check(seg,"min_track_width",float(val(seg,"width")),xy(seg,"start"))
    for via in children(board,"via"):
        if "micro" in via:
            continue
        size,drill=float(val(via,"size")),float(val(via,"drill"))
        check(via,"min_via_diameter",size,xy(via))
        check(via,"min_through_hole_diameter",drill,xy(via))
        check(via,"min_via_annular_width",(size-drill)/2,xy(via))
    return result


def validate(cfg):
    """拒绝拼错的字段，防止漏查后给出看似正常的空结果。"""
    allowed={"board","required","ground","reference","sample_mm","holes","pad_box","ports","watch","bypass","nets","pairs"}
    if not isinstance(cfg,dict) or set(cfg)-allowed:
        raise ValueError("配置必须为对象且只包含已定义的字段")
    for key in ("ports","watch","required","nets"):
        v=cfg.get(key,[])
        if not isinstance(v,list) or not all(isinstance(n,str) and n for n in v):
            raise ValueError("无效列表 "+key)
    if not isinstance(cfg.get("ground","GND"),str) or not cfg.get("ground","GND"):
        raise ValueError("地网必须是非空名称")
    for key in ("reference","pad_box"):
        if not isinstance(cfg.get(key,{}),dict):
            raise ValueError("配置必须为映射 "+key)
    for ref,r in cfg.get("pad_box",{}).items():
        if not ref or not math.isfinite(r) or r<=0:
            raise ValueError("焊盘筛查范围无效")
    for item in cfg.get("bypass",[]):
        if not isinstance(item,list) or len(item)!=3 or not all(isinstance(x,str) and x for x in item):
            raise ValueError("旁路检查需要网络、芯片、电容")
    for x,y,r,keep in cfg.get("holes",[]):
        if not all(math.isfinite(a) for a in (x,y,r,keep)) or not 0<r<=keep:
            raise ValueError("孔和禁放半径无效")
    for pair in cfg.get("pairs",[]):
        if not isinstance(pair,list) or len(pair)!=2 or any(not isinstance(q,list) or len(q)!=3 or q[1]==q[2] or not all(isinstance(x,str) and x for x in q) for q in pair) or pair[0][0]==pair[1][0]:
            raise ValueError("差分需要两组不同网络及起止焊盘")


def inspect(board, cfg):
    """从 PCB 和显式项目约束提取几何证据，不推断载流合格或阻抗数值。"""
    validate(cfg)
    layers = [t[1] for t in get(board, "layers") if t[1].endswith(".Cu")]
    if not layers or any(k not in layers or v not in layers or k==v for k,v in cfg.get("reference",{}).items()):
        raise ValueError("铜层或参考层映射无效")
    ground = cfg.get("ground", "GND")
    fps, boxes, pads, pins, dnp = {}, {}, defaultdict(list), defaultdict(list), []
    for fp in children(board, "footprint"):
        ref = next((t[2] for t in children(fp,"property") if t[1]=="Reference"), "")
        if not ref or ref in fps:
            raise ValueError("缺失或重复位号 "+ref)
        fps[ref], boxes[ref] = fp, box(fp)
        if "dnp" in (get(fp,"attr") if children(fp,"attr") else []):
            dnp.append(ref)
        for pad in children(fp, "pad"):
            net = val(pad, "net")
            if net:
                pin = ref+"."+pad[1]
                point = project(fp, xy(pad))
                pads[net].append((pin, point))
                pins[pin].append((net, val(fp,"layer"), point))
    expected = set(cfg.get("required",[])) | set(cfg.get("ports",[])) | set(cfg.get("watch",[])) | set(cfg.get("pad_box",{}))
    missing = sorted(expected-set(fps))
    if missing:
        raise ValueError("不匹配的项目，缺少 "+str(missing))
    lines, vias, turns = defaultdict(list), defaultdict(list), defaultdict(list)
    arcs = Counter()
    for seg in children(board, "segment")+children(board, "arc"):
        net, layer = val(seg,"net"), val(seg,"layer")
        a, b, width = xy(seg,"start"), xy(seg,"end"), float(val(seg,"width"))
        if seg[0] == "arc":
            length = arc_length(a, xy(seg,"mid"), b)
            arcs[net] += 1
        else:
            length = math.dist(a,b)
            turns[net,layer,a].append((b,width))
            turns[net,layer,b].append((a,width))
        lines[net].append((layer,a,b,width,length))
    for via in children(board, "via"):
        vias[val(via,"net")].append(via)
    step = float(cfg.get("sample_mm",0.5))
    if not math.isfinite(step) or step < 0.01:
        raise ValueError("采样步距必须有限且至少 0.01 mm")
    planes = defaultdict(list)
    for z in children(board,"zone"):
        if val(z,"net") == ground:
            for poly in children(z,"filled_polygon"):
                pts = [tuple(map(float,p[1:3])) for p in children(get(poly,"pts"),"xy")]
                if len(pts) >= 3:
                    planes[val(poly,"layer",val(z,"layer"))].append(pts)
    out = dict(layers=layers, stackup_present=bool(children(get(board,"setup"),"stackup")),
               dnp=sorted(dnp), no_box=sorted(r for r,b in boxes.items() if not b),
               width_steps=[], bends=[], mounts=[], holes_missing=[], pad_outliers=[],
               proximity=[], bypass=[], routes={}, pairs=[], unresolved=[], plane_counts={k:len(v) for k,v in planes.items()})
    # 变宽和短折角均是复核线索，焊盘扇出、绕障及调长有可能合理。
    for (net,layer,p), ends in turns.items():
        if len(ends)!=2:
            continue
        (a,w),(b,t) = ends
        if abs(w-t) > 0.000001:
            out["width_steps"].append(dict(net=net, layer=layer, at=p, widths_mm=[w,t],
                                           adjacent_mm=[round(math.dist(p,q),5) for q in (a,b)]))
        degrees = abs(math.degrees(math.remainder(math.atan2(b[1]-p[1], b[0]-p[0])
                          -math.atan2(p[1]-a[1], p[0]-a[0]),2*math.pi)))
        if degrees > 45.1 or min(math.dist(p,q) for q in (a,b)) < .05:
            out["bends"].append(dict(net=net,layer=layer,at=p,turn_deg=round(degrees,2)))
    protected = {(net,round(x,6),round(y,6)) for net,items in pads.items() for _,(x,y) in items}
    protected.update((net,*xy(v)) for net,items in vias.items() for v in items)
    for arc in children(board,"arc"):
        protected.update((val(arc,"net"),*xy(arc,tag)) for tag in ("start","end"))
    out["shortcuts"]=list(shortcuts(turns,protected))
    # 双面装配空间按外框投影筛查，未提供真实工具和壳体尺寸时只报候选。
    circles = [(xy(c,"center"),math.dist(xy(c,"center"),xy(c,"end"))) for c in children(board,"gr_circle")
               if val(c,"layer")=="Edge.Cuts"]
    for x,y,r,keep in cfg.get("holes",[]):
        if not any(math.dist((x,y),pt)<.002 and abs(radius-r)<.002 for pt,radius in circles):
            out["holes_missing"].append([x,y,r])
        for ref,b in boxes.items():
            if b and gap(b,(x,y,x,y)) < keep-1e-6:
                out["mounts"].append(dict(ref=ref,side=val(fps[ref],"layer"),hole=[x,y],
                                          margin_mm=round(gap(b,(x,y,x,y))-keep,4)))
    for ref,limit in cfg.get("pad_box",{}).items():
        for pad in children(fps[ref],"pad"):
            if max(map(abs,xy(pad))) > limit:
                out["pad_outliers"].append(dict(ref=ref,pin=pad[1],local=xy(pad),net=val(pad,"net")))
    for port in cfg.get("ports",[]):
        for ref in cfg.get("watch",[]):
            a,b = boxes[port],boxes[ref]
            out["proximity"].append(dict(port=port,ref=ref,side=val(fps[ref],"layer"),
                origin_mm=round(math.dist(xy(fps[port]),xy(fps[ref])),4),
                envelope_mm=round(gap(a,b),4) if a and b else None))
    for net,ic,cap in cfg.get("bypass",[]):
        def points(name,rail):
            return [(pin,p) for pin,p in pads[rail] if pin.split(".")[0]==name]
        pair = min(((math.dist(p,q),pin,c) for pin,p in points(ic,net) for c,q in points(cap,net)),default=None)
        if not pair or not points(cap,ground):
            out["unresolved"].append([net,ic,cap])
            continue
        out["bypass"].append(dict(net=net,pin=pair[1],cap=pair[2],projection_mm=round(pair[0],4),
                                  same_face=val(fps[ic],"layer")==val(fps[cap],"layer")))
    # 网络总铜线长度包含所有支路。差分另算指定端点间的中心线路径。
    available = set(lines)|set(pads)|set(vias)
    auto = re.compile(r"USB.*D[MP+-]$|RMII|SDIO|EMMC|CLK|XTAL|ANT|^SW[0-9]*$|[-_]SW\)",re.I)
    watched = {n for n in available if not n.startswith("unconnected-") and auto.search(n)}
    watched.update(cfg.get("nets",[]))
    for pair in cfg.get("pairs",[]):
        watched.update([q[0] for q in pair])
    for net in sorted(watched):
        if net not in available:
            out["unresolved"].append(net)
            continue
        tracks = lines[net]
        straight = tracks[:len(tracks)-arcs[net]]
        out["routes"][net] = dict(pins=[pin for pin,_ in pads[net]], arcs=arcs[net],
            widths_mm=sorted({v[3] for v in tracks}), layers=sorted({v[0] for v in tracks}),
            sum_mm=round(sum(v[4] for v in tracks),6), via_count=len(vias[net]),
            vias=[dict(at=xy(v), ground_origin_mm=round(min(math.dist(xy(v),xy(g)) for g in vias[ground]),4)
                       if vias[ground] else None) for v in vias[net]],
            reference=sample_return(straight,planes,cfg.get("reference",{}),step))
    for pair in cfg.get("pairs",[]):
        lengths = []
        for net,start,end in pair:
            def pos(key):
                return [(side,p) for n,side,p in pins[key] if n==net]
            s,t = pos(start),pos(end)
            length = path(lines[net],vias[net],s[0],t[0],layers) if len(s)==len(t)==1 else None
            if length is None:
                out["unresolved"].append([net,start,end])
            lengths.append(length)
        out["pairs"].append(dict(paths=pair,length_mm=lengths,
              delta_mm=None if None in lengths else round(abs(lengths[0]-lengths[1]),6)))
    return out


def main():
    """显式指定项目配置，读入错误中止。成功退出只代表完成筛查。"""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("board",type=Path)
    ap.add_argument("--profile",type=Path)
    args=ap.parse_args()
    f = args.profile
    data=args.board.read_bytes()
    cfg=json.loads(f.read_text(encoding="utf-8")) if f else {}
    doc=parse(data.decode("utf-8"))
    if not str(val(doc,"version")).startswith("2026") and not str(val(doc,"generator_version")).startswith("10."):
        raise ValueError("仅支持 KiCad 10 文本 PCB，其他格式请使用对应原生工具")
    report=inspect(doc,cfg)
    pro=args.board.with_suffix(".kicad_pro")
    report["manufacturing"]=None
    if pro.is_file():
        raw=pro.read_bytes()
        report["manufacturing"]=manufacturing(doc,json.loads(raw))
        report["project_sha256"]=hashlib.sha256(raw).hexdigest()
    report.update(sha256=hashlib.sha256(data).hexdigest(), profile=cfg, status="screening_only")
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":
    main()

