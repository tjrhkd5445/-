import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 판정지원 import war_grade
from 전쟁계획 import advance
from war_fixture import stage

class WarStageOutcomes(unittest.TestCase):
    def state(self,progress):
        s=load();s['peace_state']['status']='전쟁 중'
        s['projects'].append({'id':'전쟁시험','project_type':'war_campaign','name':'시험','status':'진행 중','enemy':'시험 적','stages':[stage(n,str(n)) for n in range(1,6)],'completed_stages':list(range(1,progress+1))})
        return s
    def test_four_grade_boundaries(self):
        for margin,expected in [(-100,'대실패'),(-4,'대실패'),(-3,'실패'),(-1,'실패'),(0,'성공'),(3,'성공'),(4,'대성공'),(100,'대성공')]:
            self.assertEqual(war_grade(margin),expected)
    def test_each_outcome_and_retake_after_retreat(self):
        for grade,after in [('대실패',1),('실패',2),('성공',3),('대성공',4)]:
            s=self.state(2);national=copy.deepcopy(s['national']);r=advance(s,'전쟁시험',grade)
            self.assertEqual(r,{'target':'전쟁 단계','before':2,'after':after})
            self.assertEqual(s['projects'][-1]['completed_stages'],list(range(1,after+1)))
            self.assertEqual(s['national'],national)
        s=self.state(2);advance(s,'전쟁시험','대실패');advance(s,'전쟁시험','성공')
        self.assertEqual(s['projects'][-1]['completed_stages'],[1,2])
    def test_bounds_and_victory_next_turn(self):
        s=self.state(0);self.assertEqual(advance(s,'전쟁시험','대실패')['after'],0)
        s=self.state(4);self.assertEqual(advance(s,'전쟁시험','대성공')['after'],5)
        self.assertEqual(s['projects'][-1]['status'],'승리')
        q=[x for x in s['scheduled_events'] if x.get('war_project_id')=='전쟁시험']
        self.assertEqual(len(q),1);self.assertEqual(q[0]['turn'],s['period']['turn']+1)

class WarEndurance(WarStageOutcomes):
    def test_six_failures_end_attacker_war_once(self):
        from 전쟁계획 import settle_battle
        s=self.state(0);national=copy.deepcopy(s['national'])
        for _ in range(6):settle_battle(s,'전쟁시험','실패')
        p=s['projects'][-1];self.assertEqual(p['status'],'패배');self.assertEqual(p['attacker_endurance'],0)
        q=[x for x in s['scheduled_events'] if x.get('war_project_id')=='전쟁시험']
        self.assertEqual(len(q),1);self.assertEqual(q[0]['demanding_side'],'enemy')
        self.assertEqual(q[0]['interaction_type'],'actual_opposition');self.assertEqual(s['national'],national)
        with self.assertRaises(ValueError):settle_battle(s,'전쟁시험','성공')
    def test_three_great_failures_and_no_healing(self):
        from 전쟁계획 import settle_battle
        s=self.state(0);settle_battle(s,'전쟁시험','실패');settle_battle(s,'전쟁시험','성공')
        self.assertEqual(s['projects'][-1]['attacker_endurance'],5)
        s=self.state(0)
        for _ in range(3):settle_battle(s,'전쟁시험','대실패')
        self.assertEqual(s['projects'][-1]['status'],'패배')
    def test_defender_wins_by_enemy_exhaustion(self):
        from 전쟁계획 import settle_battle
        s=self.state(0);s['projects'][-1]['attacker_side']='enemy'
        for _ in range(3):settle_battle(s,'전쟁시험','대성공')
        p=s['projects'][-1];self.assertEqual(p['status'],'승리');self.assertEqual(p['attacker_endurance'],0)
        q=s['scheduled_events'][-1];self.assertEqual(q['peace_winner'],'player');self.assertEqual(q['turn'],s['period']['turn']+1)
    def test_defender_loses_when_enemy_completes_stages(self):
        from 전쟁계획 import settle_battle
        s=self.state(4);s['projects'][-1]['attacker_side']='enemy'
        settle_battle(s,'전쟁시험','실패');self.assertEqual(s['projects'][-1]['status'],'패배')
        self.assertEqual(s['projects'][-1]['attacker_endurance'],6)
