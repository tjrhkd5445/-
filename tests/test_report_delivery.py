import copy,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 턴처리 import TurnProcessor
from 보고전달검수 import validate_body,certify,verify

class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.s=load();self.body=TurnProcessor().report(True)
    def test_correct_report(self):validate_body(self.s,self.body,True)
    def test_wrong_portrait(self):
        import re
        path=re.search(r'!\[[^\]]*\]\(([^)]+)\)',self.body).group(1)
        with self.assertRaises(ValueError):validate_body(self.s,self.body.replace(path,path+'.missing'),True)
    def test_missing_arrivals(self):
        with self.assertRaises(ValueError):validate_body(self.s,self.body.replace('전선별 합류·투입 현황','삭제'),True)
    def test_tampering_and_stale_state(self):
        with tempfile.TemporaryDirectory() as folder:
            state=copy.deepcopy(self.s)
            processor=SimpleNamespace(root=Path(folder),load=lambda:state,_check=lambda s:None,report=lambda *args:self.body)
            self.assertEqual(certify(processor,True),self.body)
            p=Path(folder)/'보고전달/최종보고.txt';p.write_text(self.body+'변경')
            with self.assertRaises(ValueError):verify(processor)
            p.write_text(self.body);state['national']['현금']+=1
            with self.assertRaises(ValueError):verify(processor)
    def test_renderer_change(self):
        with tempfile.TemporaryDirectory() as folder:
            processor=SimpleNamespace(root=Path(folder),load=lambda:self.s,_check=lambda s:None,report=lambda *args:self.body)
            certify(processor,True);processor.report=lambda *args:self.body+'변경'
            with self.assertRaises(ValueError):verify(processor)
