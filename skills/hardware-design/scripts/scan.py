"""通用 KiCad 10 直线段筛查。"""
import argparse
import collections
import math
from pathlib import Path
import re

# 只解析几何所需的层次，字符串中的括号不参与层次判断。
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+')

def parse(text):
    """读取单个 S 表达式，拒绝不完整文件，避免把缺失数据当成零项。"""
    stack = [[]]
    for item in TOKEN.findall(text):
        if item == '(':
            stack.append([])
        elif item == ')':
            if len(stack) < 2:
                raise ValueError("多余的右括号")
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(item[1:-1] if item.startswith('"') else item)
    if len(stack) != 1 or len(stack[0]) != 1 or stack[0][0][0] != 'kicad_pcb':
        raise ValueError("预期完整的 KiCad PCB 文件")
    return stack[0][0]

def children(node, key):
    return [v for v in node if isinstance(v, list) and v and v[0] == key]

def get(node, key):
    return children(node, key)[0][1:]

def xy(node, key='at'):
    return tuple(map(float, get(node, key)[:2]))

def scan(board):
    """按同层同网端点统计，不合并交叉、圆弧、过孔或焊盘内的隐式连接。"""
    edges = collections.defaultdict(list)
    counts = collections.Counter()
    seen = set()
    samples = collections.defaultdict(list)
    for seg in children(board, 'segment'):
        a, b = xy(seg, 'start'), xy(seg, 'end')
        net, layer = get(seg, 'net')[-1], get(seg, 'layer')[0]
        width = float(get(seg, 'width')[0])
        dx, dy = abs(a[0]-b[0]), abs(a[1]-b[1])
        key = (net, layer, width, tuple(sorted((a,b))))
        counts['直线段'] += 1
        for name, hit in [('短于0.05mm', math.dist(a,b) < .05),
                          ('非常用角度', min(dx,dy,abs(dx-dy)) > .001),
                          ('完全重复', key in seen)]:
            if hit:
                counts[name] += 1
                if len(samples[name]) < 6:
                    samples[name].append((net,layer,a,b))
        seen.add(key)
        edges[net,layer,a].append(b)
        edges[net,layer,b].append(a)
    # 使用转向角，避免把直行算成 180 度折返。
    for (_, _, (x,y)), ends in edges.items():
        if len(ends) == 2:
            (a,b),(c,d) = ends
            turn = abs(math.degrees(math.atan2((x-a)*(d-y)-(y-b)*(c-x),
                                                (x-a)*(c-x)+(y-b)*(d-y))))
            counts['二度端点折角'] += int(turn > .1)
            counts['转向超过45.1度'] += int(turn > 45.1)
    print('直线段筛查',dict(counts),'圆弧另查',len(children(board,'arc')))
    for k, values in samples.items():
        print(k, values)
    return counts

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("board", type=Path)
    scan(parse(cli.parse_args().board.read_text(encoding="utf-8")))
