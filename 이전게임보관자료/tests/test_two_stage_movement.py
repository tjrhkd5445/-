import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전쟁전술 import select,outcome
from 전쟁손실 import GRADES,rates
from 전쟁계획 import settle_front_battle

class TwoStageMovement(unittest.TestCase):
    def setUp(self):
        self.s=load()

    def tactic(self,key):
        return select(self.s,{'event_kind':'war'},{'war_tactic':key})

    def test_eighteen_approved_movements(self):
        expected={'cautious':[-1,0,0,1,1,1],'balanced':[-2,-1,0,1,1,2],'bold':[-2,-1,0,1,2,2]}
        for key,steps in expected.items():
            for grade,step in zip(GRADES,steps):
                with self.subTest(tactic=key,grade=grade):
                    self.assertEqual(outcome(self.tactic(key),grade)[0],step)
                    self.assertLessEqual(abs(step),2)

    def test_endurance_modifiers_and_casualty_rates_unchanged(self):
        for key in ('cautious','balanced','bold'):
            tactic=self.tactic(key);old=self.s['rules']['war_tactics']['profiles'][key]
            self.assertEqual(tactic['modifier'],old['modifier'])
            for grade in GRADES:
                base={'초실패':'대실패','초성공':'대성공'}.get(grade,grade)
                self.assertEqual(outcome(tactic,grade)[1],old['outcomes'][base][1])
                self.assertEqual(rates(self.s,{'attacker_side':'player'},grade,tactic),self.s['rules']['war_tactical_casualties']['profiles'][key][grade])

    def test_older_turn_retains_three_stage_breakthrough(self):
        self.s['period']['turn']=self.s['rules']['war_two_stage_movement']['effective_from_turn']-1
        self.assertEqual(outcome(self.tactic('bold'),'대성공')[0],3)

    def test_settlement_clamps_retreat_at_zero_and_progress_at_final_goal(self):
        for grade in ('초성공','초실패'):
            s=copy.deepcopy(self.s);s['period']['turn']+=1
            p=next(p for p in s['projects'] if p.get('fronts'))
            f=next(f for f in p['fronts'] if f['id']=='front3')
            before=len(f['stages'])-1 if grade=='초성공' else 1
            f['completed_stages']=list(range(1,before+1))
            tactic=select(s,{'event_kind':'war'},{'war_tactic':'bold'})
            settle_front_battle(s,p,f['id'],grade,tactic)
            self.assertEqual(len(f['completed_stages']),len(f['stages']) if grade=='초성공' else 0)
