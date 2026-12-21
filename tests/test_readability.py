"""通过微型图纸复现可读性问题，不需要真实工程或网络。"""
import unittest
import xml.etree.ElementTree as ET
from check_readability import parse, check_sheet, transform, assembly, crosscheck


def sheet(body):
    """将两个单脚符号分别置于 (0,0)、(10,0)，保证样例只改变导线。"""
    return parse(f'''(kicad_sch
      (lib_symbols (symbol "Test:Pin" (symbol "Pin_1_1"
        (pin passive line (at 0 0 0) (number "1")))))
      (symbol (lib_id "Test:Pin") (at 0 0 0) (property "Reference" "A"))
      (symbol (lib_id "Test:Pin") (at 10 0 0) (property "Reference" "B"))
      {body})''')


def result(body):
    return check_sheet(sheet(body),{"sig":["A.1","B.1"]})


WIRE="(wire (pts (xy 0 0)(xy 10 0)))"


class TestReadability(unittest.TestCase):
    """正常路径、标签跳接、视图与网表矛盾分别测试。"""

    def test_stubs(self):
        r=result('''(wire (pts (xy 0 0)(xy 1 0))) (global_label "V" (at 1 0 0))
           (wire (pts (xy 9 0)(xy 10 0))) (global_label "V" (at 9 0 180))''')
        self.assertEqual(r["groups"][0]["status"],"split")
        self.assertEqual(len(r["repeated"]["V"]),2)

    def test_labels_only(self):
        r=result('(label "V" (at 0 0 0)) (label "V" (at 10 0 0))')
        self.assertEqual(r["groups"][0]["status"],"split")

    def test_bent_trace(self):
        r=result('(wire (pts (xy 0 0)(xy 0 5)(xy 10 5)(xy 10 0)))')
        self.assertEqual(r["groups"][0]["status"],"direct")

    def test_crossing(self):
        line="(wire (pts (xy 5 -1)(xy 5 1)))"
        self.assertFalse(result(WIRE+line)["four_way"])
        r=result(WIRE+line+"(junction (at 5 0))")
        self.assertEqual(r["four_way"],[[5,0]])

    def test_missing_junction(self):
        r=result(WIRE+"(wire (pts (xy 5 0)(xy 5 2)))")
        self.assertEqual(r["missing_junctions"],[[5,0]])
        self.assertEqual(r["groups"][0]["status"],"unresolved")

    def test_missing_pin(self):
        r=check_sheet(sheet(WIRE),{"wrong":["A.2","B.1"]})
        self.assertEqual(r["groups"][0]["unknown"],["A.2"])

    def test_rotation(self):
        self.assertEqual(transform(["symbol",["at","2","3","90"]],["1","0"]),(2000000,2000000))

    def test_mirror(self):
        self.assertEqual(transform(["symbol",["at","2","3","0"],["mirror","y"]],["1","0"]),(1000000,3000000))

    def test_bad_xml_mapping(self):
        r=result(WIRE)
        root=ET.fromstring('<export><nets><net name="V"><node ref="A" pin="1"/></net></nets></export>')
        crosscheck(root,{"p":r})
        self.assertEqual(r["groups"][0]["status"],"net_mismatch")

    def test_assembly(self):
        xml=ET.fromstring('<export><components><comp ref="A"><value>10k</value></comp><comp ref="B"><property name="dnp"/></comp></components></export>')
        ok={"one_of":[["A","B"]],"values":{"A":"10k"},"dnp":["B"]}
        self.assertFalse(assembly(xml,ok)["issues"])
        self.assertEqual(len(assembly(xml,{"one_of":[["A","C"]],"fitted":["B"],"values":{"A":"2k"}})["issues"]),3)

    def test_both_fitted(self):
        xml=ET.fromstring('<export><components><comp ref="A"/><comp ref="B"/></components></export>')
        self.assertTrue(assembly(xml,{"one_of":[["A","B"]]})["issues"])

    def test_invalid_sheet(self):
        with self.assertRaises(ValueError):
            parse("(kicad_sch (wire)")


if __name__=="__main__":
    unittest.main()
