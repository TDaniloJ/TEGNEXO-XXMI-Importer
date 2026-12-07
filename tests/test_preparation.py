import unittest, importlib.util
from pathlib import Path
s=importlib.util.spec_from_file_location('rules',Path(__file__).resolve().parents[1]/'tegnexo_xxmi/preparation_rules.py'); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
class Tests(unittest.TestCase):
 def test_roles(self):
  self.assertEqual(m.suggest_role('BodyA_33912'),'BODY'); self.assertEqual(m.suggest_role('Face - 脸.001'),'FACE'); self.assertEqual(m.suggest_role('unknown',['Hair']),'HAIR')
 def test_ambiguous(self): self.assertEqual(m.suggest_role('Body Hair'),'OTHER')
 def test_unknown(self): self.assertEqual(m.suggest_role('Component 1'),'OTHER')
 def test_bones(self):
  r=m.bone_suggestions(['mixamorig:LeftArm','upper_arm.L','pelvis','Bone_001']); self.assertEqual(len(r['LeftUpperArm']),2); self.assertEqual(r['Hips'],['pelvis']); self.assertEqual(r['Head'],[])
if __name__=='__main__': unittest.main()
