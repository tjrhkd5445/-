import copy
import unittest
from test_standard_runtime import e
m=e.dependency('효과선정')
class ForeignAttitudeOnlyEffectTests(unittest.TestCase):
    def choice(self,action):
        return {'foreign_action':action,'effects_by_grade':{g:[] for g in e.GRADES},'growth_targets':[],'mode':'immediate','effect_review':{'primary':'dedicated','direct_result':'기존 태도 규칙만 적용','reason':'외국 실제대항','nonduplication':'태도 보상 중복 없음','dedicated_basis':'resolve_event의 외국 강경/협상/회피 태도 자동 처리'}}
    def test_all_stances_validate_without_fabricating_growth_or_direct_rewards(self):
        for action in ('강경','협상','회피'):
            ev=m.prepare({'type':'actual_opposition','opponent':{'country':'청나라'},'choices':[self.choice(action)]});before=copy.deepcopy(ev)
            m.validate_choice(ev['choices'][0],ev)
            self.assertEqual(ev,before);self.assertEqual(ev['choices'][0]['foreign_attitude_version'],2)
    def test_domestic_and_unrecognized_action_cannot_use_foreign_route(self):
        for opponent,action in [({},'협상'),({'country':'청나라'},'일반')]:
            ev=m.prepare({'type':'actual_opposition','opponent':opponent,'choices':[self.choice(action)]})
            with self.assertRaisesRegex(ValueError,'실제 지원 경로'):m.validate_choice(ev['choices'][0],ev)
    def test_hidden_cash_reward_cannot_bypass_effect_review(self):
        c=self.choice('협상');c['effects_by_grade']['성공']=[{'kind':'cash','delta':1}]
        ev=m.prepare({'type':'actual_opposition','opponent':{'country':'청나라'},'choices':[c]})
        with self.assertRaises(ValueError):m.validate_choice(ev['choices'][0],ev)
if __name__=='__main__':unittest.main()
