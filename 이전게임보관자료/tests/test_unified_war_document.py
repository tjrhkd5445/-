import copy,sys,unittest,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전쟁문서 import render_documents,render_current_rules,export
class UnifiedTests(unittest.TestCase):
    def test_unique_sections_and_country_specific_rules(self):
        s=load();before=copy.deepcopy(s);p=next(p for p in s['projects'] if p.get('fronts'));t=render_documents(s,p)['combined']
        for marker in ['## 전선별 합류·투입 현황','## 동원·전력화 기반 추정','## 일본 전황','## 전투 종료·재합류 보고']:
            self.assertEqual(t.count(marker),1,marker)
        self.assertIn('현재·남은 단계 전력',t);self.assertIn('중국전쟁 고유 기반 비중',t)
        for marker in ['비용 재검토','집결·수송 완료 조건','중국전쟁_현행규칙.md']:self.assertNotIn(marker,t)
        rules=render_current_rules(s);self.assertNotIn('china_stage_weights',rules);self.assertNotIn('unassigned_china',rules)
        self.assertIn('war_tactics',rules);self.assertEqual(s,before)
    def test_only_unified_campaign_file_is_exported(self):
        s=load()
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/'보관 자료').mkdir();(Path(root)/'현재 사용 폴더').mkdir()
            export(s,root)
            names={p.name for p in (Path(root)/'보관 자료').iterdir()}
            self.assertIn('중국전쟁.md',names);self.assertIn('전쟁규칙.md',names)
            self.assertNotIn('중국전쟁_전력배치.md',names);self.assertNotIn('중국전쟁_현행규칙.md',names)
