import unittest, importlib.util, struct
from pathlib import Path
s=importlib.util.spec_from_file_location('profiles',Path(__file__).resolve().parents[1]/'tegnexo_xxmi/game_profiles.py'); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
class Tests(unittest.TestCase):
 def test_known(self): self.assertEqual(m.detect_layout({'stride':'40'},{'stride':'20'},{'stride':'32'}),'split_40_20_32')
 def test_unknown(self): self.assertIsNone(m.detect_layout({'stride':'12'},{'stride':'20'},{'stride':'32'}))
 def test_missing(self): self.assertIsNone(m.detect_layout({}, {}, {}))
 def test_formats(self):
  for l in m.LAYOUTS.values():
   for k in ('position','texcoord','blend'): self.assertEqual(struct.calcsize(l[k+'_fmt']),l[k])
 def test_labels(self): self.assertEqual(len({x[0] for x in m.PROFILES}),len(m.PROFILES)); self.assertEqual(m.profile_label('AUTO'),'Auto / layout only')
