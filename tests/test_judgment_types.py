import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,digest
from war_fixture import stage as war_stage
from 판정유형 import interaction_type,validate_interaction
from 판정지원 import mechanical_basis,compare_war
from 전쟁선택지검수 import validate_war_choice_diversity

class JudgmentTypes(unittest.TestCase):
    def setUp(self):self.s=load()
    def test_history_both_types_no_nonopposed(self):
        e={'event_kind':'history'}
        self.assertEqual(interaction_type(self.s,e,1),'policy_competition')
        self.assertEqual(interaction_type(self.s,e,2),'actual_opposition')
        with self.assertRaises(ValueError):interaction_type(self.s,{**e,'interaction_type':'nonopposed'})
    def test_completion_overrides_war_stage(self):
        e={'event_kind':'war','stage':'project_completion'}
        self.assertEqual(interaction_type(self.s,e),'nonopposed')
        validate_war_choice_diversity(self.s,{**e,'interaction_type':'nonopposed'})
        with self.assertRaises(ValueError):validate_interaction(self.s,{**e,'interaction_type':'actual_opposition'})
    def test_war_type_fixed_without_d2(self):
        e={'event_kind':'war'}
        self.assertEqual(interaction_type(self.s,e),'actual_opposition')
        for kind in ['policy_competition','nonopposed']:
            with self.assertRaises(ValueError):interaction_type(self.s,{**e,'interaction_type':kind})
    def test_no_faction_or_attitude_on_both_sides(self):
        ours={'national_fields':['육군','공군'],'political_faction':'친미파','cooperating_country':'영국'}
        enemy={'national_fields':['육군','공군'],'national_country':'일본','political_faction':'친일파','cooperating_country':'일본'}
        war={'event_kind':'war','interaction_type':'actual_opposition','war_project_id':'작전시험','stage_number':1}
        self.s['projects'].append({'id':'작전시험','project_type':'war_campaign','status':'진행 중','enemy':'일본','airfields':[],'fixed_enemy_bonus_review':[],'completed_stages':[],'stages':[war_stage()]})
        self.assertEqual(mechanical_basis(self.s,ours,war),{})
        self.assertEqual(mechanical_basis(self.s,enemy,war),{})
        before=digest(self.s)
        reviews=[{'keyword':'항공작전·운항 역량','apply':True,'reason':'공군지원'}]
        result=compare_war(self.s,war,ours,enemy,reviews,[],5,5)
        self.assertEqual(result['player_final'],8);self.assertEqual(result['opponent_final'],5)
        self.assertEqual(result['grade'],'성공');self.assertEqual(digest(self.s),before)
    def test_general_basis_unchanged(self):
        basis={'national_fields':['육군','공군'],'political_faction':'친미파','cooperating_country':'영국'}
        normal=mechanical_basis(self.s,basis)
        self.assertEqual(normal['친미파'],4);self.assertEqual(normal['영국 태도'],2)
    def test_war_complete_not_rerolled_as_combat(self):
        with self.assertRaises(ValueError):compare_war(self.s,{'event_kind':'war','stage':'project_completion','interaction_type':'nonopposed'},{},{},[],[],5,5)
    def test_actual_opponent_negotiation_and_avoidance_always_opposed(self):
        for action in ['강경','협상','회피']:
            e={'actual_opponent':{'name':'상대'},'action':action}
            self.assertEqual(interaction_type(self.s,e),'actual_opposition')
            with self.assertRaises(ValueError):interaction_type(self.s,{**e,'interaction_type':'nonopposed'})
            validate_interaction(self.s,{**e,'interaction_type':'actual_opposition','choices':[{'action':action,'interaction_type':'actual_opposition','opposition':'실제대항'}]})
    def test_actual_opponent_choice_cannot_be_nonopposed(self):
        e={'interaction_type':'actual_opposition','actual_opponent':{'name':'상대'},'choices':[{'action':'회피','opposition':'비대항'}]}
        with self.assertRaises(ValueError):validate_interaction(self.s,e)
        e['choices']=[{'action':'협상','interaction_type':'nonopposed'}]
        with self.assertRaises(ValueError):validate_interaction(self.s,e)

if __name__=='__main__':unittest.main()
