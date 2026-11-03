import copy
import unittest
from types import SimpleNamespace
from test_standard_runtime import e,reviews


class EventConcepts(unittest.TestCase):
    def setUp(self):
        self.api=SimpleNamespace(**vars(e));self.m=e.dependency('사건반복검수');self.g=e.dependency('사건생성절차')
        self.s=e.plan_quarter(e.begin_quarter(e.fresh_state('concept-review')),reviews(e.fresh_state('concept-review')))
        rows={k:{'eligible':k=='growth','reason':'시험 성장'} for k in self.g.OPPORTUNITY['weights']}
        for slot in list(self.s['schedule']):
            self.s=self.g.draw_opportunity(self.s,{'slot_id':slot['id'],'reviews':rows},self.api)
        self.sid=self.s['schedule'][0]['id']
    def payload(self,state=None,slot_id=None):
        v=self.m.context(state or self.s)
        return {'slot_id':slot_id or self.sid,'reference_hash':v['reference_hash'],'comparison_hash':v['comparison_hash'],
                'concept':{'actor':'고용주','issue':'품삯 계산 범위','obstruction':'품삯 정산 보류','resolution':'양측 작업량과 지급 약정 대조'},
                'repeated_ids':[],'distinct_reason':'교습 시간·납기 협의와 구별되는 품삯 산정 다툼',
                'challenge_review':{k:'구조 검증용 '+k for k in self.m.CHALLENGE_KEYS}}
    def test_context_reads_full_reference_without_mutation(self):
        before=copy.deepcopy(self.s);view=self.m.context(self.s)
        self.assertIn('소재·행동 참고표',view['reference']);self.assertIn('협상·교환·공동 수행',view['reference'])
        self.assertEqual(self.s,before)
    def test_freeze_requires_review_before_prose(self):
        with self.assertRaisesRegex(ValueError,'사전검수'):
            self.g.freeze(self.s,{'slot_id':self.sid},self.api)
        out=self.m.review(self.s,self.payload(),self.api)
        self.assertIn('concept_review',out['schedule'][0]);self.assertNotIn('situation',out['schedule'][0])
        self.assertNotIn('choices',out['schedule'][0]);self.assertNotIn('recent_event_concepts',self.s)
    def test_stale_context_rejected_and_same_turn_compared(self):
        sid=self.s['schedule'][1]['id'];stale=self.payload(slot_id=sid)
        out=self.m.review(self.s,self.payload(),self.api)
        with self.assertRaisesRegex(ValueError,'최신'):self.m.review(out,stale,self.api)
        body=self.payload(out,sid);body['concept']['actor']='다른 고을의 대표'
        with self.assertRaisesRegex(ValueError,'동일 갈등'):self.m.review(out,body,self.api)
        body['concept'].update(issue='계절 일자리 중개 조건',obstruction='조건 전달 불일치',resolution='중개 약정의 당사자 확인')
        out=self.m.review(out,body,self.api);self.assertEqual(len(self.m.recent(out)),2)
    def test_semantic_repeat_and_unread_reference_rejected_atomically(self):
        before=copy.deepcopy(self.s);body=self.payload();body['repeated_ids']=['prior-event']
        with self.assertRaisesRegex(ValueError,'의미상 반복'):self.m.review(self.s,body,self.api)
        body=self.payload();body['reference_hash']='unread'
        with self.assertRaisesRegex(ValueError,'참고표'):self.m.review(self.s,body,self.api)
        self.assertEqual(before,self.s)
    def test_window_retains_ten_turns_and_prunes_on_save(self):
        state=copy.deepcopy(self.s);state['quarter_index']=20
        state['recent_event_concepts']=[{'quarter':q,'slot_id':str(q),'concept':self.payload()['concept']} for q in range(21)]
        self.assertEqual([r['quarter'] for r in self.m.recent(state)],list(range(11,21)))
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:out=e.dependency('기록보관').compact(state,tmp)
        self.assertEqual([r['quarter'] for r in out['recent_event_concepts']],list(range(11,21)))
    def test_draft_starts_with_concept_then_allows_situation(self):
        state=e.dependency('인물분야').activate(self.s,{'player_text':'시험 이관'},self.api)
        slot=state['schedule'][0];slot.update(person_field_version=2,primary_field_id=130,reporter_id='person-26-royal-consort-hong-yejin-30')
        draft=e.dependency('사건입력틀').build(state,self.sid,self.api)
        self.assertEqual(draft['command'],'review-event-concept');self.assertNotIn('situation',draft['payload'])
        state=self.m.review(state,self.payload(state),self.api)
        draft=e.dependency('사건입력틀').build(state,self.sid,self.api)
        self.assertEqual(draft['command'],'freeze-situation')
    def test_field_linkage_missing_wrong_field_and_stale_prose(self):
        from generation_concept_fixture import linkage_rows,final_linkage
        slot=dict(field_linkage_version=1,field_ids=[104,107,140],drawn_type='actual_opposition')
        rows=linkage_rows(slot)
        for invalid in (None,rows[:2],list(reversed(rows))):
            with self.assertRaises(ValueError):self.m.validate_linkage(invalid,slot,self.api)
        copied=[dict(rows[0],number=n,field_id=fid) for n,fid in enumerate(slot['field_ids'],1)]
        with self.assertRaisesRegex(ValueError,'복사'):self.m.validate_linkage(copied,slot,self.api)
        slot['concept_review']=dict(field_linkage_reviews=rows)
        event={'choices':[dict(number=n,component_spec={'field_id':fid},response={'action':f'행동{n}'},speech=f'대사{n}') for n,fid in enumerate(slot['field_ids'],1)]}
        final_linkage(event,slot,e);self.m.validate_final_linkage(event,slot,self.api)
        event['choices'][0]['speech']='바뀐 대사'
        with self.assertRaisesRegex(ValueError,'재검토'):self.m.validate_final_linkage(event,slot,self.api)
        legacy=dict(slot);legacy.pop('field_linkage_version')
        self.m.validate_final_linkage({'choices':[]},legacy,self.api)
        foreign=dict(slot,diplomacy_selection={'country':'영국'})
        self.assertFalse(self.m.linkage_required(foreign))

    def test_difficulty_review_blocks_missing_stale_and_self_strength(self):
        from generation_concept_fixture import final_linkage
        slot=dict(difficulty_review_version=1,concept_review={'challenge_review':{k:'검토 '+k for k in self.m.CHALLENGE_KEYS}})
        req=dict(difficulty='쉬움',reason='기존 단일 창구의 간단한 전달')
        choice=dict(number=1,mode='immediate',requirement=req,response={'action':'본인에게 통지를 전달한다'})
        event=dict(situation_hash='fixed-situation',choices=[choice])
        with self.assertRaisesRegex(ValueError,'검토 누락'):self.m.validate_difficulty(event,slot,self.api)
        final_linkage(event,slot,e);self.m.validate_difficulty(event,slot,self.api)
        for key,value in [('self_strength_excluded',False),('adjacent_comparison',''),('action_text','다른 행동'),('situation_hash','다른 상황'),('requirement',dict(difficulty='보통',reason='변경'))]:
            altered=copy.deepcopy(event);altered['choices'][0]['difficulty_review'][key]=value
            with self.assertRaises(ValueError):self.m.validate_difficulty(altered,slot,self.api)
        self.m.validate_difficulty({'choices':[]},{},self.api)
        with self.assertRaisesRegex(ValueError,'편중'):self.m.validate_challenge({},self.api)

    def test_difficulty_completion_and_opponent_require_separate_reviews(self):
        from generation_concept_fixture import final_linkage
        slot=dict(difficulty_review_version=1,concept_review={'challenge_review':{k:'검토 '+k for k in self.m.CHALLENGE_KEYS}})
        req=dict(difficulty='다소어려움',reason='권한 범위 조정')
        event=dict(difficulty='다소어려움',situation_hash='fixed',choices=[dict(number=1,mode='project',requirement=req,response={'action':'권한을 조정한다'},project_spec=dict(completion_level='어려움',completion_reason='여러 관청의 시행 정착'))],opponent=dict(requirement=req,action='승인을 보류한다'))
        final_linkage(event,slot,e);self.m.validate_difficulty(event,slot,self.api)
        for owner in (event['choices'][0]['project_spec'],event['opponent']):
            review=owner.pop('difficulty_review')
            with self.assertRaisesRegex(ValueError,'검토 누락'):self.m.validate_difficulty(event,slot,self.api)
            owner['difficulty_review']=review

    def test_difficulty_observation_deduplicates_and_retains_known_only(self):
        rows=[dict(quarter=10,slot_id='one',difficulty_summary=[dict(number=1,difficulty='보통')]),dict(quarter=10,slot_id='unknown')]
        state=dict(quarter_index=10,events={'published':dict(quarter=10,slot_id='one',choices=[dict(number=1,requirement=dict(difficulty='쉬움'))])})
        before=copy.deepcopy(state)
        view=self.m.difficulty_observation(state,rows)
        self.assertEqual(view['choice_counts'],{'쉬움':1});self.assertEqual(view['known_choices'],1)
        self.assertEqual(state,before)
