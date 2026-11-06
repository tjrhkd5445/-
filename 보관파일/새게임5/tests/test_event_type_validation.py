import sys as _legacy_sys
from pathlib import Path as _LegacyPath
_legacy_sys.path.insert(0,str(_LegacyPath(__file__).resolve().parents[2]/'tests'))
import legacy_relative_fixture as legacy_fixture
import copy
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
def load(name):
    spec=importlib.util.spec_from_file_location('type_test_'+name,ROOT/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return legacy_fixture.install_v1(m)

class EventTypeValidationTests(unittest.TestCase):
    def setUp(self):
        self.validator=load('사건유형검수')
        self.event={'type':'actual_opposition','type_reason':'인계를 보류한 상대와 합의를 이루는 것이 핵심이다.',
            'stakeholder_review':[{'actor':'구임 이서 집단','interest':'누락 책임의 일괄 귀속 방지',
                'demand':'책임 공동 확인','action':'문서 인계를 보류한다.'}],
            'opponent':{'name':'구임 이서 집단','action':'문서 인계를 보류한다.','failure_effect':'인계 지연이 계속된다.'}}

    def test_both_types_are_allowed_without_forced_opposition(self):
        self.assertTrue(self.validator.validate_event(self.event))
        event={'type':'policy_competition','type_reason':'검토한 상황에는 특정 상대의 저지 행동이 없고 개선안의 우선순위가 핵심이다.','stakeholder_review':[]}
        self.assertTrue(self.validator.validate_event(event))

    def test_missing_reason_review_or_actor_details_are_rejected(self):
        for key in ('type_reason','stakeholder_review'):
            event=copy.deepcopy(self.event);event.pop(key)
            with self.assertRaises(ValueError):self.validator.validate_event(event)
        for value in ('',None,'  '):
            event=copy.deepcopy(self.event);event['type_reason']=value
            with self.assertRaises(ValueError):self.validator.validate_event(event)
        for key in ('actor','interest','demand','action'):
            event=copy.deepcopy(self.event);event['stakeholder_review'][0].pop(key)
            with self.assertRaises(ValueError):self.validator.validate_event(event)

    def test_actual_opposition_requires_reviewed_opponent_and_concrete_action(self):
        for field in ('name','action','failure_effect'):
            event=copy.deepcopy(self.event);event['opponent'].pop(field)
            with self.assertRaises(ValueError):self.validator.validate_event(event)
        for review in ([],{},None,[{'actor':'무관한 상대','interest':'권한 유지','demand':'집행 유예','action':'제출 거부'}]):
            event=copy.deepcopy(self.event);event['stakeholder_review']=review
            with self.assertRaises(ValueError):self.validator.validate_event(event)

    def test_publish_and_render_gate_without_retroactive_changes(self):
        sys.path.insert(0,str(ROOT.parent/'tests'))
        import test_standard_runtime as fixture
        engine=load('표준운영');renderer=load('표준출력')
        state=fixture.open_planned(engine.fresh_state('event-type-validation'))
        event=fixture.event_payload(state,state['schedule'][0]);before=copy.deepcopy(state)
        bad=copy.deepcopy(event);bad.pop('type_reason')
        with self.assertRaisesRegex(ValueError,'type_reason'):engine.publish_event(state,bad)
        self.assertEqual(state,before)
        published=engine.publish_event(state,event);record=published['events'][event['id']]
        self.assertEqual(record['type_validation_version'],self.validator.VERSION)
        self.assertEqual(record['stakeholder_review'],event['stakeholder_review'])
        self.assertEqual(record['type_reason'],event['type_reason'])
        broken=copy.deepcopy(record);broken.pop('type_reason')
        with self.assertRaisesRegex(ValueError,'type_reason'):renderer.event_block(published,broken)
        broken.pop('type_validation_version')
        self.assertIn(event['title'],renderer.event_block(published,broken))
        self.assertEqual(published['draws'],state['draws'])

if __name__=='__main__':unittest.main()
