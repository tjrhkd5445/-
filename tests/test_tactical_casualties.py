import copy,sys,unittest
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'outputs'),str(Path(__file__).resolve().parent)]
from 게임자료 import load
from 판정지원 import war_grade
from 전쟁손실 import rates,GRADES,REVERSE
from 전시인력 import battle
from 전쟁전술 import outcome
from test_manpower_retreat_recovery import RetreatRecovery

class TacticalCasualties(unittest.TestCase):
    def setUp(self):
        RetreatRecovery.setUp(self)
        self.rule=copy.deepcopy(load()['rules']['war_tactical_casualties'])
        self.s['rules']['war_tactical_casualties']=self.rule

    def test_all_eighteen_approved_pairs(self):
        expected={'cautious':[(50,2),(10,3),(4,2),(2,6),(2,15),(2,50)],'balanced':[(60,3),(20,5),(8,4),(4,10),(4,25),(3,60)],'bold':[(70,5),(30,7),(12,6),(6,15),(6,35),(5,70)]}
        for key,pairs in expected.items():
            for grade,pair in zip(GRADES,pairs):
                with self.subTest(tactic=key,grade=grade):
                    self.assertEqual(rates(self.s,self.p,grade,{'key':key}),list(pair))

    def test_unequal_armies_use_smaller_engaged_force(self):
        self.f['manpower'].update(player=300000,enemy=19000)
        self.f['defender_deployment']['remaining_by_stage']={'1':10000,'2':2000,'3':3000,'4':4000}
        battle(self.s,self.p,self.f,'실패',{'key':'bold'},0,0)
        row=self.f['manpower']['history'][-1]
        self.assertEqual(row['loss_basis'],10000)
        self.assertEqual(row['losses'],{'player':1200,'enemy':600})

    def test_super_grade_losses_and_conservation(self):
        for key in ('cautious','balanced','bold'):
            p=copy.deepcopy(self.p);f=p['fronts'][0]
            battle(self.s,p,f,'초성공',{'key':key},0,2)
            row=f['manpower']['history'][-1]
            pair=self.rule['profiles'][key]['초성공']
            self.assertEqual(row['losses'],{'player':1000*pair[0]//100,'enemy':1000*pair[1]//100})
            self.assertEqual(f['manpower']['enemy'],sum(f['defender_deployment']['remaining_by_stage'].values()))

    def test_defending_player_keeps_player_enemy_rate_orientation(self):
        self.p['attacker_side']='enemy'
        self.assertEqual(rates(self.s,self.p,REVERSE['초실패'],{'key':'bold'}),[5,70])
        self.assertEqual(rates(self.s,self.p,REVERSE['초성공'],{'key':'bold'}),[70,5])

    def test_grade_boundaries_and_historical_compatibility(self):
        for margin,g in [(-8,'초실패'),(-7.9,'대실패'),(-4,'대실패'),(-3.9,'실패'),(0,'성공'),(3.9,'성공'),(4,'대성공'),(7.9,'대성공'),(8,'초성공')]:
            self.assertEqual(war_grade(margin,self.s),g)
        self.assertEqual(war_grade(8),'대성공')
        self.s['period']['turn']=self.rule['effective_from_turn']-1
        self.assertEqual(war_grade(8,self.s),'대성공')
        self.assertEqual(rates(self.s,self.p,'실패',{'key':'bold'}),[7,3])

    def test_movement_and_endurance_unchanged(self):
        for key in ('cautious','balanced','bold'):
            tactic={'key':key,**self.s['rules']['war_tactics']['profiles'][key]}
            self.assertEqual(outcome(tactic,'초성공'),outcome(tactic,'대성공'))
            self.assertEqual(outcome(tactic,'초실패'),outcome(tactic,'대실패'))
        self.assertEqual(outcome({'outcomes':{'대성공':[3,0]}},'초성공'),(3,0))

    def test_current_front_settlement_supports_both_extreme_grades(self):
        from 전쟁계획 import settle_front_battle
        for grade in ('초성공','초실패'):
            state=load();state['period']['turn']+=1
            p=next(p for p in state['projects'] if p.get('fronts'))
            front=next(f for f in p['fronts'] if f['id']=='front3')
            tactic={'key':'cautious',**state['rules']['war_tactics']['profiles']['cautious']}
            settle_front_battle(state,p,front['id'],grade,tactic)
            row=front['manpower']['history'][-1]
            self.assertEqual(row['loss_rates'],self.rule['profiles']['cautious'][grade])
            self.assertEqual(row['loss_basis'],min(row['engaged'].values()))
