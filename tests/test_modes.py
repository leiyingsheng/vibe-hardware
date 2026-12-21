"""工程边界与几何约束回归，全部使用独立临时目录。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from run import config, constrain, draft, snapshot, CONFIG
from create import new
from vendor.studio.placement_check import check


class ProjectModes(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = new(self.root/'Alpha',demo=True)

    def test_no_inheritance(self):
        f=self.project.parent/CONFIG
        f.parent.mkdir(parents=True)
        f.write_text('version: 1\nproject: Alpha\npcb: {required: [R1]}\n')
        self.assertEqual(config(self.project)["pcb"]["required"],["R1"])
        self.assertEqual(config(new(self.root/'Beta')),{})

    def test_misplaced_profile(self):
        f=self.project.parent/CONFIG
        f.parent.mkdir(parents=True)
        f.write_text('version: 1\nproject: Other\n')
        with self.assertRaises(ValueError):
            config(self.project)

    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            new(self.project.parent)
        self.assertEqual(draft(self.project)["observed"]["footprints"],5)

    def test_snapshot(self):
        unrelated=self.project.parent/'old.kicad_sch'
        unrelated.write_text('invalid')
        result=snapshot(self.project,self.root/'copy')
        self.assertNotIn(unrelated.name,result)
        self.assertIn("Demo.pretty/Probe.kicad_mod",result)

    def test_invalid_size(self):
        with self.assertRaises(ValueError):
            new(self.root/'bad',size=[0,10])

    def test_geometry(self):
        data=dict(board=dict(w=20,h=20,origin=[0,-20]), parts=[
            dict(ref=r,x=5,y=-10,w=1,h=1,side=s,**{"class":"ic"})
            for r,s in [("J1","top"),("R1","bottom")]],keepouts=[],apart=[])
        self.assertFalse(check(data)[0])
        constrain(data,dict(holes=[[5,10,1,2]]),[["J1","R1",1]])
        hits=check(data)[0]
        self.assertEqual(sum(e.startswith("KEEPOUT") for e in hits),2)
        self.assertEqual(sum(e.startswith("CLOSE") for e in hits),1)

    def test_missing_component(self):
        with self.assertRaises(ValueError):
            constrain(dict(parts=[],apart=[],keepouts=[]),{},[["J1","R1",1]])

    def test_template_not_demo(self):
        p=new(self.root/'Control',size=[80,60])
        self.assertEqual(draft(p)["observed"]["footprints"],0)
        self.assertIn('(end 95 77)',p.with_suffix('.kicad_pcb').read_text())
