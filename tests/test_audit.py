"""使用内存几何样本验证筛查逻辑，无需 KiCad、网络或实际工程。"""
import math
import unittest
from audit import (arc_length, box, gap, inspect, manufacturing, path, project,
                   sample_return, shortcuts, validate)
from scan import parse

LAYERS = ["F.Cu", "B.Cu"]


def board(items=""):
    """创建双层测试板，保持样本的输入边界与解析器一致。"""
    return parse('(kicad_pcb (layers (0 F.Cu signal) (2 B.Cu signal)) (setup) '+items+')')


class AuditTests(unittest.TestCase):
    """覆盖临界尺寸、无证据、错误配置以及几何误判风险。"""

    def test_rotation(self):
        f=board('(footprint "C" (at 5 6 90) (layer B.Cu) (fp_rect (start -2 -1) (end 2 1) (layer B.CrtYd)))')[-1]
        self.assertEqual(project(f,(2,0)),(5,4))
        self.assertEqual(box(f),(4,4,6,8))
        self.assertEqual(gap(box(f),(7,6,7,6)),1)

    def test_mount_and_missing_hole(self):
        f=board('(footprint X (property Reference R1) (at 1 0) (layer B.Cu) (fp_rect (start -0.2 -0.2) (end 0.2 0.2) (layer B.CrtYd)))')
        r=inspect(f,{"holes":[[0,0,.5,1]]})
        self.assertEqual(r["mounts"][0]["margin_mm"],-.2)
        self.assertEqual(len(r["holes_missing"]),1)

    def test_arc(self):
        self.assertAlmostEqual(arc_length((1,0),(0,1),(0,-1)),1.5*math.pi)
        with self.assertRaises(ValueError):
            arc_length((1,0),(2,0),(3,0))

    def test_path_branch(self):
        traces=[("F.Cu",(0,0),(1,0),.2,1),("F.Cu",(1,0),(1,8),.2,8),("F.Cu",(1,0),(2,0),.2,1)]
        self.assertEqual(path(traces,[],("F.Cu",(0,0)),("F.Cu",(2,0)),LAYERS),2)

    def test_via_required(self):
        traces=[("F.Cu",(0,0),(1,0),.2,1),("B.Cu",(1,0),(2,0),.2,1)]
        ends=(("F.Cu",(0,0)),("B.Cu",(2,0)),LAYERS)
        self.assertIsNone(path(traces,[],*ends))
        via=board('(via (at 1 0) (layers F.Cu B.Cu))')[-1]
        self.assertEqual(path(traces,[via],*ends),2)

    def test_return_unknown(self):
        r=sample_return([("F.Cu",(0,0),(2,0),.2,2)],{}, {},.2)
        self.assertEqual((r["samples"],r["unknown_layers"]),(0,["F.Cu"]))

    def test_return_gap(self):
        poly=[(-1,-1),(.9,-1),(.9,1),(-1,1)]
        r=sample_return([("F.Cu",(0,0),(2,0),.2,2)],{"B.Cu":[poly]}, {"F.Cu":"B.Cu"},.5)
        self.assertEqual(r["outside_fill"][0]["samples_missing"],3)

    def test_width_and_fixed_end(self):
        b=board('(segment (start 0 0) (end 1 1) (layer F.Cu) (width 0.2) (net X)) (segment (start 1 1) (end 2 0) (layer F.Cu) (width 0.3) (net X))')
        r=inspect(b,{})
        self.assertEqual(len(r["width_steps"]),1)
        self.assertEqual(r["shortcuts"],[])
        edges={("X","F.Cu",(1,1)):[((0,0),.2),((2,0),.2)]}
        self.assertEqual(len(list(shortcuts(edges,set()))),1)
        self.assertEqual(list(shortcuts(edges,{("X",1,1)})),[])

    def test_manufacturing_threshold(self):
        cfg={"board":{"design_settings":{"rules":{"min_via_annular_width":.0762},"rule_severities":{}}}}
        for size,count in ((.4572,0),(.457,1)):
            b=board(f'(via (at 1 2) (size {size}) (drill 0.3048))')
            self.assertEqual(len(manufacturing(b,cfg)["below"]),count)

    def test_unknown_net_and_pin(self):
        r=inspect(board(),{"pairs":[[["A","U.1","R.1"],["B","U.2","R.2"]]]})
        self.assertIsNone(r["pairs"][0]["delta_mm"])
        self.assertIn("A",r["unresolved"])

    def test_config(self):
        for cfg in ({"netts":[]},{"holes":[[0,0,2,1]]},{"pairs":[[]]}):
            with self.assertRaises(ValueError):
                validate(cfg)
        with self.assertRaises(ValueError):
            inspect(board(),{"required":["J1"]})

    def test_unparseable_board(self):
        with self.assertRaises(ValueError):
            parse("(kicad_pcb (")


if __name__=="__main__":
    unittest.main()

