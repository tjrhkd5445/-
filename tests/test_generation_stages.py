import copy
import unittest
from types import SimpleNamespace
from test_standard_runtime import e, reviews, event_payload

w=e.dependency('사건생성절차')
api=SimpleNamespace(**vars(e))

class GenerationStages(unittest.TestCase):
    def planned(self):
        s=e.begin_quarter(e.fresh_state('new-generation-test'))
        return e.plan_quarter(s,reviews(s))
    def frozen(self):
        s=self.planned();slot=s['schedule'][0]
        actor={'actor':'현장 담당자','interest':'원활한 운영','demand':'책임 구분','action':'운영 조건 협의 요청'}
        situation={'problem':'담당자들이 책임 구분을 요청하였사옵니다.','context_basis':'기존 업무','fact_status':'검증용 가상 상황','stakes':'업무 지연','stakeholders':[actor]}
        reporter=next(iter(s['people']))
        s=w.freeze(s,{'slot_id':slot['id'],'reporter_id':reporter,'situation':situation},api)
        return s,slot['id']
    def ready(self):
        s,sid=self.frozen();return w.draw_responses(s,{'slot_id':sid},api),sid
    def test_pools_and_independent_types(self):
        kinds=set()
        for n in range(60):
            for kind in ('regional','central'):
                slot=w.initial_slot(str(n),0,'test',kind,False)
                self.assertEqual(len(slot['field_ids']),1)
                self.assertIn(slot['primary_field_id'],w.GENERAL if kind=='regional' else w.CENTRAL)
                self.assertNotEqual(slot['primary_field_id'],31);kinds.add(slot['drawn_type'])
                self.assertEqual(slot,w.initial_slot(str(n),0,'test',kind,False))
        self.assertEqual(kinds,{'policy_competition','actual_opposition'})
    def test_order_no_redraw_and_no_game_effects(self):
        s=self.planned();sid=s['schedule'][0]['id'];before=copy.deepcopy(s)
        with self.assertRaises(ValueError):w.draw_responses(s,{'slot_id':sid},api)
        self.assertEqual(s,before)
        s,sid=self.ready();slot=s['schedule'][0]
        self.assertEqual(len(set(slot['field_ids'])),3)
        self.assertTrue(set(slot['field_ids'][1:])<=set(w.GENERAL))
        self.assertEqual(s['cash'],before['cash']);self.assertEqual(s['draws'],before['draws'])
        with self.assertRaises(ValueError):w.draw_responses(s,{'slot_id':sid},api)
        with self.assertRaises(ValueError):w.freeze(s,{'slot_id':sid},api)
    def payload(self,s):
        slot=s['schedule'][0];p=event_payload(s,slot)
        for k in ('type','field_ids','reporter_id','situation','situation_hash','speech','stakeholder_review'):p.pop(k)
        for c,fid in zip(p['choices'],slot['field_ids']):c['component_spec']['field_id']=fid
        p['choices'][0]['proposer_id']=slot['reporter_id']
        p['opponent']['name']=slot['situation']['stakeholders'][0]['actor'];p['opponent'].pop('action')
        if slot['drawn_type']=='policy_competition':
            for c in p['choices']:
                for g in e.GRADES[:3]:c['execution_by_grade'][g]='winner'
        return p
    def test_publish_reuses_text_and_rejects_mutation(self):
        s,sid=self.ready();p=self.payload(s);slot=s['schedule'][0]
        out=e.publish_event(s,p);record=out['events'][p['id']]
        self.assertEqual(record['speech'],slot['situation']['problem'])
        self.assertEqual(record['stakeholder_review'],slot['situation']['stakeholders'])
        for key,value in [('speech','별도 보고'),('type','invalid'),('field_ids',[1,2,3])]:
            bad=copy.deepcopy(p);bad[key]=value
            with self.assertRaises(ValueError):e.publish_event(s,bad)
    def test_block_preserves_draws_and_prevents_publish(self):
        s,sid=self.ready();p=self.payload(s);before=copy.deepcopy(s['schedule'][0])
        s=w.block(s,{'slot_id':sid,'reason':'관련 조치 없음','alternatives':'플레이어가 재추첨/상황수정/자유행동 결정'},api)
        for key in ('field_ids','drawn_type','situation_hash','situation'):self.assertEqual(s['schedule'][0][key],before[key])
        with self.assertRaises(ValueError):e.publish_event(s,p)
        with self.assertRaises(ValueError):w.draw_responses(s,{'slot_id':sid},api)
    def test_requested_slot_keeps_explicit_fields(self):
        s=e.begin_quarter(e.fresh_state('requested'))
        s['player_event_requests']=[{'id':'explicit','target_quarter':0,'central_field_ids':[1,2,3]}]
        s=e.plan_quarter(s,reviews(s));slot=next(x for x in s['schedule'] if x['kind']=='central')
        self.assertEqual(slot['field_ids'],[1,2,3]);self.assertNotIn('generation_version',slot)

    def test_both_types_publish_through_staged_workflow(self):
        seen=set()
        for n in range(20):
            s=e.begin_quarter(e.fresh_state(str(n)));s=e.plan_quarter(s,reviews(s))
            slot=s['schedule'][0]
            if slot['drawn_type'] in seen:continue
            actor={'actor':'현장 담당자','interest':'담당 업무','demand':'운영 조건 조정','action':'인수 조건 협의 요청'}
            situation={'problem':'담당자들이 운영 조건 조정을 요청하였사옵니다.','context_basis':'기존 인수 업무','fact_status':'검증용 가상 상황','stakes':'인수 지연','stakeholders':[actor]}
            s=w.freeze(s,{'slot_id':slot['id'],'reporter_id':next(iter(s['people'])),'situation':situation},api)
            s=w.draw_responses(s,{'slot_id':slot['id']},api)
            p=self.payload(s);out=e.publish_event(s,p)
            self.assertEqual(out['events'][p['id']]['type'],slot['drawn_type']);seen.add(slot['drawn_type'])
            if len(seen)==2:break
        self.assertEqual(seen,{'policy_competition','actual_opposition'})
