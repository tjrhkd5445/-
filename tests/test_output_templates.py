import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,digest
from 출력틀 import fill
from 보고출력 import render_events,render_completion,render_start,render_periodic

class OutputTemplates(unittest.TestCase):
    def setUp(self):
        self.s=load();self.name=self.s['portraits'][0]['name']
    def event(self):
        c={'proposer':'제안자 직책·친미파','title':'제안','mode':'즉시','difficulty':'보통·DC 없음','opposition':'개별대항','speech':'폐하, 제안합니다.','numeric_effect':'교육 상승/하락','basis':'교육·민심 / 친미파'}
        return {'reporter':self.name,'title':'사건','speech':'폐하, 보고드립니다.','choices':[dict(c) for _ in range(3)]}
    def test_choices_under_report_in_fixed_order(self):
        before=digest(self.s);report=render_events(self.s,[self.event()])
        self.assertIn('| 보고자 | 보고 및 선택지 |',report)
        self.assertLess(report.index('보고드립니다'),report.index('1. 제안자'))
        self.assertLess(report.index('[즉시'),report.index('제안합니다'))
        self.assertIn('3. 제안자',report);self.assertNotIn('자유명령',report)
        self.assertEqual(digest(self.s),before)
    def test_missing_fields_not_filled_with_invention(self):
        e=self.event();del e['choices'][0]['basis']
        with self.assertRaises(KeyError):render_events(self.s,[e])
        with self.assertRaises(KeyError):fill('notice',title='안내')
    def test_completion_portrait_and_read_only(self):
        before=digest(self.s)
        r={'reporter':self.name,'project':'시험사업','grade':'성공','speech':'폐하, 완료했습니다.','judgment':'우리 D20 12 · 최종값 17','status':'완료','changes':'기술 410→411'}
        report=render_completion(self.s,r)
        self.assertIn('완료 결과 보고',report);self.assertIn(self.name,report)
        self.assertIn('기술 410→411',report);self.assertEqual(digest(self.s),before)
    def test_optional_blocks_and_compact_periodic(self):
        s=copy.deepcopy(self.s);s['projects']=[];s['current_events']=[]
        report=render_start(s)
        self.assertNotIn('| 사업 |',report);self.assertNotIn('정기정산',report)
        records=[{'kind':'production','reporter':self.name,'speech':'폐하, 장비를 인수했습니다.','quantities':'전차 3대 · 전투기 2대','changes':'육군 311→312'}, {'kind':'foreign_growth','reporter':self.name,'speech':'폐하, 외국이 성장했습니다.'}]
        report=render_periodic(s,records)
        self.assertEqual(report.count('| 보고자 | 정기정산 |'),1)
        self.assertIn('점수표에 반영했습니다.',report);self.assertNotIn('명시 보정',report)

if __name__=='__main__':unittest.main()
