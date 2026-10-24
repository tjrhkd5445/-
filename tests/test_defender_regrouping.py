import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전쟁계획 import settle_battle
from 방어병력 import deployment,current_personnel
from 작전보정 import calculate
from war_fixture import stage

class DefenderRegrouping(unittest.TestCase):
    def setup_war(self,defender='enemy'):
        s=load();s['peace_state']['status']='전쟁 중';steps=[]
        for n,men in enumerate([50000,20000,20000,10000],1):
            row=stage(n,str(n));row['forces'][defender]['personnel']=men;steps.append(row)
        p={'id':'재합류','name':'시험 전쟁','project_type':'war_campaign','status':'진행 중','enemy':'일본','stages':steps,'completed_stages':[],'attacker_side':'player' if defender=='enemy' else 'enemy','attacker_endurance':6,'airfields':[]}
        s['projects'].append(p);return s,p
    def assert_conserved(self,p):
        d=deployment(p)
        self.assertEqual(sum(d['remaining_by_stage'].values())+d['unavailable_personnel']+d['peace_remaining_personnel'],100000)
    def test_user_example_and_terminal_survivors(self):
        s,p=self.setup_war();national=copy.deepcopy(s['national']);inventory=copy.deepcopy(s['military_inventory_report'])
        for expected in [35000,30500,19150]:
            settle_battle(s,p['id'],'성공');number=len(p['completed_stages'])+1
            self.assertEqual(current_personnel(p,p['stages'][number-1],'enemy'),expected);self.assert_conserved(p)
        settle_battle(s,p['id'],'성공');self.assertEqual(p['status'],'승리')
        self.assertEqual(deployment(p)['peace_remaining_personnel'],5745);self.assert_conserved(p)
        self.assertEqual(s['national'],national);self.assertEqual(s['military_inventory_report'],inventory)
        self.assertEqual(len([x for x in s['scheduled_events'] if x.get('war_project_id')==p['id']]),1)
    def test_two_stage_breakthrough_applies_ratio_once(self):
        s,p=self.setup_war();settle_battle(s,p['id'],'대성공')
        self.assertEqual(deployment(p)['remaining_by_stage'],{'1':0,'2':0,'3':41000,'4':10000})
        self.assertEqual(deployment(p)['unavailable_personnel'],49000);self.assert_conserved(p)
    def test_retreat_does_not_regenerate_original_garrison(self):
        s,p=self.setup_war();settle_battle(s,p['id'],'성공');settle_battle(s,p['id'],'대실패')
        self.assertEqual(deployment(p)['remaining_by_stage']['1'],35000)
        self.assertEqual(deployment(p)['remaining_by_stage']['2'],0);self.assert_conserved(p)
        settle_battle(s,p['id'],'성공')
        self.assertEqual(deployment(p)['remaining_by_stage']['2'],10500);self.assert_conserved(p)
    def test_failed_attack_changes_no_defender_population(self):
        s,p=self.setup_war();before=copy.deepcopy(deployment(p));settle_battle(s,p['id'],'실패')
        self.assertEqual(deployment(p),before)
    def test_player_defender_follows_same_regrouping_rule(self):
        s,p=self.setup_war('player');settle_battle(s,p['id'],'실패')
        self.assertEqual(current_personnel(p,p['stages'][1],'player'),35000);self.assert_conserved(p)
    def test_operational_ratio_uses_regrouped_personnel(self):
        s,p=self.setup_war();settle_battle(s,p['id'],'성공')
        p['stages'][1]['forces']['player']['personnel']=40000
        out=calculate(s,{'war_project_id':p['id'],'stage_number':2})
        self.assertEqual(out['personnel'],0) # 40000/35000, not 40000/20000.
