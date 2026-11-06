import copy
from generation_concept_fixture import approve
import unittest
from types import SimpleNamespace
from test_standard_runtime import e,reviews

class EventDrafts(unittest.TestCase):
    def setUp(self):
        self.api=SimpleNamespace(**vars(e));self.m=e.dependency('사건입력틀');self.g=e.dependency('사건생성절차')
        s=e.dependency('인물분야').activate(e.fresh_state('draft-test'),{'player_text':'43분야 검증'},self.api)
        s=e.plan_quarter(e.begin_quarter(s),reviews(s));self.sid=s['schedule'][0]['id']
        # 종전 공개 입력틀·성장 대상 배정의 호환 경로를 검증한다.
        s['schedule'][0].pop('choice_opportunity_version',None)
        rows={k:{'eligible':k=='growth','reason':'검증용 성장'} for k in self.g.OPPORTUNITY['weights']}
        self.s=self.g.draw_opportunity(s,{'slot_id':self.sid,'reviews':rows},self.api)
        self.s=approve(self.s,self.sid,e,self.api)
    def frozen(self):
        draft=self.m.build(self.s,self.sid,self.api)
        draft['payload']['situation']={'problem':'기존 업무 개선을 의논합니다.','context_basis':'기존 업무','fact_status':'검증용 가상 상황','stakes':'업무 개선','stakeholders':[{'actor':'담당자','interest':'업무 부담','demand':'개선','action':'의견 제출'}]}
        p=self.m.unwrap(self.s,draft,'freeze-situation',self.api)
        return self.g.freeze(self.s,p,self.api)
    def test_actual_opposition_draft_requires_opponent_and_no_baseline_execution(self):
        self.s['quarter_index']=17
        self.s['schedule'][0]['drawn_type']='actual_opposition'
        s=self.frozen();s=self.g.draw_responses(s,{'slot_id':self.sid},self.api)
        before=copy.deepcopy(s);d=self.m.build(s,self.sid,self.api)
        self.assertEqual(s,before)
        self.assertIn('payload.opponent.failure_effect',d['missing'])
        self.assertIn('payload.opponent.requirement.difficulty',d['missing'])
        for choice in d['payload']['choices']:
            self.assertNotIn('winner',choice['execution_by_grade'].values())
        with self.assertRaisesRegex(ValueError,'미작성'):self.m.unwrap(s,d,'publish',self.api)

    def test_situation_is_read_only_and_does_not_reveal_responses(self):
        before=copy.deepcopy(self.s);d=self.m.build(self.s,self.sid,self.api)
        self.assertEqual(self.s,before);self.assertNotIn('choices',d['context']);self.assertNotIn('field_ids',d['context'])
        self.assertTrue(d['missing'])
        with self.assertRaisesRegex(ValueError,'미작성'):self.m.unwrap(self.s,d,'freeze-situation',self.api)
    def test_responses_only_after_draw_and_owner_mapping(self):
        s=self.frozen()
        with self.assertRaises(ValueError):self.m.build(s,self.sid,self.api)
        s=self.g.draw_responses(s,{'slot_id':self.sid},self.api);before=copy.deepcopy(s)
        d=self.m.build(s,self.sid,self.api);self.assertEqual(s,before)
        slot=s['schedule'][0]
        self.assertEqual(d['payload']['speech'],slot['situation']['problem'])
        for c,fid in zip(d['payload']['choices'],slot['field_ids']):
            self.assertEqual(c['proposer_id'],e.dependency('인물분야').FIELDS[fid]['person_id'])
            self.assertEqual(c['component_spec']['field_id'],fid)
        d['payload']['choices'][0]['proposer_id']='changed'
        with self.assertRaisesRegex(ValueError,'자동 입력'):self.m.unwrap(s,d,'publish',self.api)
    def test_raw_inputs_remain_supported(self):
        p={'slot_id':self.sid};self.assertEqual(self.m.unwrap(self.s,p,'freeze-situation',self.api),p)
