"""创建独立 KiCad 10 项目。通用模式生成空白图纸，分压示例提供可验证的完整板。"""
import json
from pathlib import Path
import re
from uuid import uuid4


def props(ref, value, fp, x, y):
    """绘制位号、数值和隐藏的封装关联，保留常用符号属性。"""
    return "\n".join(f'(property "{k}" "{v}" (at {x} {y+dy} 0) '
                     f'(effects (font (size 1.27 1.27)) {hide}))'
                     for k,v,dy,hide in [('Reference',ref,-5,''),('Value',value,5,''),
                                         ('Footprint',fp,0,'(hide yes)'),('Datasheet','',0,'(hide yes)')])


def divider(name, root, directory):
    """自含的两电阻三端子演示板。坐标按 3.81 mm 引脚偏移和 0805 焊盘中心计算。"""
    syms, library, placed, copper, wires = [], [], [], [], []
    for kind, ref in [('Probe','J'), ('Resistor','R')]:
        resistor = kind == 'Resistor'
        shape = ('(rectangle (start -2.54 1.27) (end 2.54 -1.27)' if resistor
                 else '(circle (center 0 0) (radius 1.27)')
        pins = [(-3.81,0)] + ([(3.81,180)] if resistor else [])
        pin_text = ''.join(f'(pin passive line (at {dx} 0 {angle}) (length {1.27 if resistor else 2.54}) '
                           f'(name "~" (effects (font (size 1 1)))) (number "{i}" (effects (font (size 1 1)))))'
                           for i,(dx,angle) in enumerate(pins,1))
        symbol = f'''(symbol "{kind}" (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))
          (in_bom yes) (on_board yes) {props(ref,kind,'',0,0)}
          (symbol "{kind}_0_1" {shape} (stroke (width 0.254) (type default)) (fill (type none))))
          (symbol "{kind}_1_1" {pin_text}))'''
        library.append(symbol)
        syms.append(symbol.replace(f'(symbol "{kind}"',f'(symbol "Demo:{kind}"',1))
    (directory/'Demo.kicad_sym').write_text('(kicad_symbol_lib (version 20241209) (generator "hardware_design")\n'+'\n'.join(library)+')\n')
    (directory/'Demo.pretty').mkdir()
    for table,ext in [('sym','kicad_sym'),('fp','pretty')]:
        (directory/f'{table}-lib-table').write_text(f'({table}_lib_table (version 7) (lib (name "Demo") (type "KiCad") (uri "${{KIPRJMOD}}/Demo.{ext}") (options "") (descr "")))\n')
    for ref, value, x, y, angle, bx, by, nets in [
            ('J1','IN',50.8,76.2,180,20,30,['IN']),
            ('R1','10k',76.2,76.2,0,30,30,['IN','SENSE']),
            ('R2','10k',127,76.2,0,50,30,['SENSE','RETURN']),
            ('J2','RETURN',152.4,76.2,0,60,30,['RETURN']),
            ('J3','SENSE',101.6,55.88,90,40,24,['SENSE'])]:
        uid = uuid4()
        resistor = ref.startswith('R')
        kind = 'Resistor' if resistor else 'Probe'
        fp = 'Demo:'+kind
        pins = ''.join(f'(pin "{i}" (uuid "{uuid4()}"))' for i in range(1,len(nets)+1))
        placed.append(f'''(symbol (lib_id "{fp}") (at {x} {y} {angle}) (unit 1)
            (in_bom yes) (on_board yes) (dnp no) (uuid "{uid}")
            {props(ref,value,fp,x,y)} {pins}
            (instances (project "{name}" (path "/{root}" (reference "{ref}") (unit 1)))))''')
        def pads(on_board):
            """库封装不绑定网络，板上实例按连接关系写入网名。"""
            result = []
            for i,net in enumerate(nets,1):
                at = (i*2-3) if resistor else 0
                binding = f'(net "/{net}") (pintype "passive")' if on_board else ''
                layers = '"F.Cu" "F.Paste" "F.Mask"' if resistor else '"F.Cu" "F.Mask"'
                geo = 'rect' if resistor else 'circle'
                size = '1.1 1.4' if resistor else '2 2'
                result.append(f'(pad "{i}" smd {geo} (at {at} 0) (size {size}) (layers {layers}) {binding})')
            return '\n'.join(result)
        w,h = (1.9,1.1) if resistor else (1.3,1.3)
        body = f'''(attr smd)
           (fp_rect (start {-w} {-h}) (end {w} {h}) (stroke (width 0.05) (type default)) (fill no) (layer "F.CrtYd"))'''
        fields = lambda r,v: f'''(property "Reference" "{r}" (at 0 -2) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))
          (property "Value" "{v}" (at 0 2) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))'''
        (directory/'Demo.pretty'/f'{kind}.kicad_mod').write_text(f'(footprint "{kind}" (version 20241229) (generator "hardware_design") (layer "F.Cu") {fields("REF**",kind)} {body} {pads(False)})\n')
        copper.append(f'''(footprint "{fp}" (layer "F.Cu") (uuid "{uuid4()}") (at {bx} {by})
          {fields(ref,value)} (path "/{uid}") {body} {pads(True)})''')
    for x,y,x2,y2 in [(54.61,76.2,72.39,76.2),(80.01,76.2,101.6,76.2),
                      (101.6,76.2,123.19,76.2),(130.81,76.2,148.59,76.2),(101.6,59.69,101.6,76.2)]:
        wires.append(f'(wire (pts (xy {x} {y}) (xy {x2} {y2})) (stroke (width 0) (type default)) (uuid "{uuid4()}"))')
    wires.append(f'(junction (at 101.6 76.2) (diameter 0) (color 0 0 0 0) (uuid "{uuid4()}"))')
    for x,net in [(60.96,'IN'),(88.9,'SENSE'),(135.89,'RETURN')]:
        wires.append(f'(label "{net}" (at {x} 76.2 90) (effects (font (size 1.27 1.27)) (justify left)) (uuid "{uuid4()}"))')
    for x,y,end,net in [(20,30,29,'IN'),(31,30,40,'SENSE'),(40,30,49,'SENSE'),(51,30,60,'RETURN'),(40,24,40,'SENSE')]:
        copper.append(f'(segment (start {x} {y}) (end {end} 30) (width 0.3) (layer "F.Cu") (net "/{net}") (uuid "{uuid4()}"))')
    return '\n'.join(syms), '\n'.join(placed+wires), '\n'.join(copper)


def new(directory, demo=False, size=None):
    """创建新目录。只有示例或显式指定尺寸时才绘制板框。"""
    name = directory.name
    if not re.fullmatch(r'[\w.-]+',name) or name in ('.','..'):
        raise ValueError('请用字母、数字、中文、点、下划线或连字符命名新项目')
    if size and (demo or not all(0 < x < 10000 for x in size)):
        raise ValueError('自定义板框需给出正尺寸，示例使用固定尺寸')
    directory.mkdir(parents=True,exist_ok=False)
    root=uuid4()
    symbols,items,pcb = divider(name,root,directory) if demo else ('','','')
    if demo or size:
        w,h = (50,20) if demo else size
        pcb+=f'\n(gr_rect (start 15 17) (end {15+w} {17+h}) (stroke (width 0.05) (type default)) (fill no) (layer "Edge.Cuts") (uuid "{uuid4()}"))'
    project = directory/(name+'.kicad_pro')
    project.write_text(json.dumps(dict(meta=dict(filename=project.name,version=3)),indent=2))
    project.with_suffix('.kicad_sch').write_text(f'''(kicad_sch (version 20260306) (generator "eeschema") (generator_version "10.0")
      (uuid "{root}") (paper "A4") (lib_symbols {symbols}) {items}
      (sheet_instances (path "/" (page "1"))))\n''')
    project.with_suffix('.kicad_pcb').write_text(f'''(kicad_pcb (version 20260206) (generator "pcbnew") (generator_version "10.0")
      (general (thickness 1.6)) (paper "A4")
      (layers (0 "F.Cu" signal) (2 "B.Cu" signal)
        (13 "F.Paste" user "F.Paste") (5 "F.SilkS" user "F.Silkscreen")
        (1 "F.Mask" user "F.Mask") (25 "Edge.Cuts" user "Edge.Cuts")
        (31 "F.CrtYd" user "F.Courtyard") (35 "F.Fab" user "F.Fab"))
      (setup (pad_to_mask_clearance 0)) {pcb})\n''')
    return project
