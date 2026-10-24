import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from game_fixture import baseline_state
from 정책선택지검수 import validate

class PolicyChoiceDistinctness(unittest.TestCase):
    def setUp(self):
        self.s=baseline_state();self.s['period']['turn']=257
        self.s['rules']['policy_choice_distinctness']={'effective_from_turn':257}
        self.e={'interaction_type':'policy_competition','choices':[{'bonus_basis':{'national_fields':fields},'effect_plan':{'targets':[{'domain':'national','target':reward}]}} for fields,reward in [(['교육','민심'],'민심'),(['외교','교육'],'외교'),(['기술','교육'],'기술')]]}

    def test_distinct_pairs_and_rewards_allowed(self):validate(self.s,self.e)

    def test_reversed_pair_and_different_faction_rejected(self):
        self.e['choices'][1]['bonus_basis']['national_fields']=list(reversed(self.e['choices'][0]['bonus_basis']['national_fields']))
        with self.assertRaisesRegex(ValueError,'조합 중복'):validate(self.s,self.e)

    def test_same_primary_reward_rejected(self):
        self.e['choices'][1]['effect_plan']['targets'][0]['target']=self.e['choices'][0]['effect_plan']['targets'][0]['target']
        with self.assertRaisesRegex(ValueError,'보상 분야 중복'):validate(self.s,self.e)

    def test_non_policy_and_historical_events_exempt(self):
        self.e['choices'][1]=copy.deepcopy(self.e['choices'][0])
        self.e['interaction_type']='actual_opposition';validate(self.s,self.e)
        self.e['interaction_type']='policy_competition';self.s['period']['turn']=256;validate(self.s,self.e)
