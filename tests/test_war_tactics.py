import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전쟁전술 import select,assign
from 전쟁계획 import settle_battle
from 턴공통 import evaluate_case

class Tactics(unittest.TestCase):
    def setUp(self):
        self.s=load()
        self.s['period'].update(turn=254,phase='선택 대기')
        self.s['current_events']=copy.deepcopy(self.s['ledger']['turn254']['events'])
        self.s['ledger']['turn254']['judgments']=[]
        self.event=next(e for e in self.s['current_events'] if e.get('field')=='전쟁2')
        self.p=next(p for p in self.s['projects'] if p['id']==self.event['war_project_id'])
        self.p['attacker_endurance']=6
        for front in self.p['fronts']:
            front['completed_stages']=[]
            front.pop('last_battle_turn',None)
    def test_war_sovereign_rejected_in_input_and_calculation(self):
        from 턴공통 import validate_actions
        from 판정지원 import mechanical_basis
        action={'event_id':self.event['id'],'choice':1,'sovereign':True,'bonus_review':[]}
        with self.assertRaisesRegex(ValueError,'황권보정 사용 불가'):
            validate_actions(self.s,[action])
        basis=dict(self.event['choices'][0]['bonus_basis'],sovereign_explicit_addition=True)
        with self.assertRaisesRegex(ValueError,'황권보정 사용 불가'):
            mechanical_basis(self.s,basis,self.event)
        general=next(e for e in self.s['current_events'] if e['field']=='정')
        basis=dict(general['choices'][0]['bonus_basis'],sovereign_explicit_addition=True)
        self.assertIn('황권',mechanical_basis(self.s,basis,general))

    def test_current_and_next_order(self):
        self.assertEqual([select(self.s,self.event,c)['modifier'] for c in self.event['choices']],[0,2,-2])
        e=copy.deepcopy(self.event)
        for c in e['choices']:c.pop('war_tactic')
        self.s['period']['turn']=255;assign(self.s,e)
        self.assertEqual([c['war_tactic'] for c in e['choices']],['cautious','balanced','bold'])
    def test_all_outcomes_and_landing_limit(self):
        expected={'cautious':[(0,1),(0,0),(1,0),(1,0)],'balanced':[(0,2),(0,1),(1,0),(1,0)],'bold':[(0,3),(0,2),(1,0),(1,0)]}
        for key,values in expected.items():
            for grade,(advance,loss) in zip(['대실패','실패','성공','대성공'],values):
                s=copy.deepcopy(self.s);p=next(p for p in s['projects'] if p['id']==self.p['id'])
                tactic=dict(s['rules']['war_tactics']['profiles'][key],key=key)
                settle_battle(s,p['id'],grade,'front2',tactic)
                self.assertEqual(len(p['fronts'][1]['completed_stages']),advance)
                self.assertEqual(p['attacker_endurance'],6-loss)
    def test_approved_breakthrough_three_stages(self):
        self.p['fronts'][1]['stages'][0]['approved_advance_limit']=3
        settle_battle(self.s,self.p['id'],'대성공','front2',self.s['rules']['war_tactics']['profiles']['bold'])
        self.assertEqual(self.p['fronts'][1]['completed_stages'],[1,2,3])
    def test_pipeline_adds_tactic_to_actual_roll(self):
        class Fixed:
            def roll(self,key,sides):return 5
        results=[]
        for n in [1,2,3]:
            s=copy.deepcopy(self.s)
            r=evaluate_case(s,self.event,{'choice':n,'bonus_review':[]},Fixed())
            results.append(r[1])
        # Same dice and national basis: cautious and bold differ by four.
        self.assertEqual(results[1]['player_final']-results[2]['player_final'],4)

if __name__=='__main__':unittest.main()
