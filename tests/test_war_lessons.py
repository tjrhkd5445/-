import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from test_event_capacity_system import state
from 전훈평가 import BRANCHES,accumulate,evaluate,process_due
from 전쟁계획 import finish_war
from 보고출력 import automatic_reports,render_completion
from 게임자료 import digest

class WarLessons(unittest.TestCase):
    def fixture(self):
        s=state();s['rules']['war_lessons']={'enabled':True}
        p={'id':'war-test','name':'시험전쟁','enemy':'중화민국','project_type':'war_campaign','status':'진행 중','attacker_side':'player'}
        s['projects'].append(p);return s,p
    def add(self,s,p,branch,grade,number):
        return accumulate(s,p,{'id':'battle-'+str(number),'front_id':'front'+str(number%2),'title':'시험 거점'+str(number)},grade,list(BRANCHES)[branch],s['period']['turn'])
    def test_all_three_branches_independent_and_no_midwar_award(self):
        s,p=self.fixture();before=copy.deepcopy(s['capacity_registry'])
        for i,(branch,grade) in enumerate([(0,'초성공')]*3+[(1,'초성공')]+[(2,'초실패')]*2):self.add(s,p,branch,grade,i)
        self.assertEqual(s['capacity_registry'],before)
        finish_war(s,p,'attacker','최종 목표 완료');s['period']['turn']+=1
        report=process_due(s)[0]
        self.assertEqual([(r['score'],r['polarity']) for r in report['evaluation']],[(3,1),(1,0),(-2,-1)])
        self.assertEqual(sum(len(b['components']) for b in s['capacity_registry']),1)
        self.assertEqual(sum(len(b['negative_components']) for b in s['capacity_registry']),1)
        snap=digest(s);self.assertIsNone(evaluate(s,p));self.assertEqual(process_due(s),[]);self.assertEqual(digest(s),snap)
        completions,_=automatic_reports([report]);text=render_completion(s,completions[0])
        self.assertIn('특별 사건',text);self.assertIn('전훈평가',text);self.assertIn('추가 없음',text)
    def test_thresholds_and_cancellation(self):
        for n,want in [(1,0),(2,1),(-1,0),(-2,-1),(7,1),(-7,-1)]:
            with self.subTest(n=n):
                s,p=self.fixture()
                for i in range(abs(n)):self.add(s,p,0,'초성공' if n>0 else '초실패',i)
                p['status']='패배';report=evaluate(s,p)
                self.assertEqual(report['evaluation'][0]['polarity'],want)
        s,p=self.fixture();self.add(s,p,0,'초성공',1);self.add(s,p,0,'초실패',2);p['status']='승리'
        self.assertEqual(evaluate(s,p)['evaluation'][0]['score'],0)
    def test_duplicate_battle_and_normal_grades(self):
        s,p=self.fixture();self.add(s,p,0,'초성공',1);self.assertIsNone(self.add(s,p,0,'초성공',1))
        for i,g in enumerate(('성공','실패','대성공','대실패'),2):self.add(s,p,0,g,i)
        self.assertEqual(p['war_lessons']['scores'][list(BRANCHES)[0]],1)
    def test_two_separate_events_next_turn_no_early_evaluation(self):
        s,p=self.fixture();self.add(s,p,0,'초성공',1);self.add(s,p,0,'초성공',2)
        with self.assertRaises(ValueError):evaluate(s,p)
        finish_war(s,p,'defender','지속력 소진');finish_war(s,p,'defender','중복')
        events=[e for e in s['scheduled_events'] if e.get('war_project_id')==p['id']]
        self.assertEqual(len(events),2);self.assertEqual({e['event_kind'] for e in events},{'special','war_lessons'})
        self.assertEqual(process_due(s),[]);s['period']['turn']+=1;self.assertEqual(len(process_due(s)),1)
        self.assertTrue(any(e['id']=='war-test-peace' for e in s['scheduled_events']))
    def test_no_unknown_extreme_allocation(self):
        s,p=self.fixture()
        with self.assertRaises(ValueError):accumulate(s,p,{'id':'bad'},'초성공',None,1)
        self.assertEqual(p['war_lessons']['battles'],[])

if __name__=='__main__':unittest.main()
