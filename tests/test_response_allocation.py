import copy
import random
import unittest
from types import SimpleNamespace
from test_standard_runtime import e

m=e.dependency('사건생성절차')
api=SimpleNamespace(**vars(e))

class ResponseAllocation(unittest.TestCase):
    def test_balance_and_determinism(self):
        scores=m.OPPORTUNITY['local_scores']
        # 연결 수가 편향되어도 대상 배정 횟수는 같다.
        fields={i:{'growth_recommendations':{'primary':[score]}} for i,score in enumerate(scores,1)}
        fields[99]={'growth_recommendations':{'primary':['민심']}}
        registry=SimpleNamespace(FIELDS=fields,pool=lambda state,kind:list(fields))
        s={};before=copy.deepcopy(s)
        for i in range(100):
            slot={'kind':'regional','primary_field_id':99,'core_effect':'cash'}
            m.allocate_responses(s,slot,registry,random.Random(i),api)
            self.assertEqual(len(set(slot['field_ids'])),3)
            self.assertEqual(len(set(slot['response_growth_targets'])),2)
        counts=s['response_growth_allocations']['regional']
        self.assertEqual(set(counts.values()),{20})
        other=copy.deepcopy(before)
        for i in range(100):
            m.allocate_responses(other,{'kind':'regional','primary_field_id':99,'core_effect':'cash'},registry,random.Random(i),api)
        self.assertEqual(s,other)

    def test_new_slots_only(self):
        slot=m.initial_slot('s',1,'id','regional',False)
        self.assertEqual(slot['response_allocation_version'],1)
        self.assertEqual(slot['choice_opportunity_version'],1)

    def test_template_locks_assigned_target(self):
        from test_event_drafts import EventDrafts
        case=EventDrafts();case.setUp();s=case.frozen()
        s=m.draw_responses(s,{'slot_id':case.sid},api)
        slot=s['schedule'][0]
        draft=case.m.build(s,case.sid,api)
        self.assertEqual([c['growth_targets'][0]['score'] for c in draft['payload']['choices'][1:]],slot['response_growth_targets'])
        before=copy.deepcopy(s)
        with self.assertRaises(ValueError):m.draw_responses(s,{'slot_id':case.sid},api)
        self.assertEqual(s,before)
        bad=copy.deepcopy(draft['payload']);bad['choices'][1]['growth_targets'][0]['score']='不正'
        with self.assertRaises(ValueError):m.hydrate(bad,slot,api)

    def test_legacy_slot_does_not_allocate(self):
        from test_event_drafts import EventDrafts
        case=EventDrafts();case.setUp();s=case.frozen()
        s['schedule'][0].pop('response_allocation_version')
        out=m.draw_responses(s,{'slot_id':case.sid},api)
        self.assertNotIn('response_growth_targets',out['schedule'][0])
        self.assertNotIn('response_growth_allocations',out)

    def test_central_scope_and_aviation_gate(self):
        registry=e.dependency('인물분야')
        s=registry.activate(e.fresh_state('allocation-central'),{'player_text':'검증'},api)
        for i in range(20):
            slot={'kind':'central','primary_field_id':104,'core_effect':'growth','core_target':'외교'}
            m.allocate_responses(s,slot,registry,random.Random(i),api)
            self.assertTrue(set(slot['response_growth_targets']) <= (set(m.OPPORTUNITY['local_scores']) | {'왕권','육군','해군'}))
            self.assertNotIn(142,slot['field_ids'])
        counts=s['response_growth_allocations']['central']
        self.assertEqual(sum(counts.values()),40)
        self.assertEqual(len(counts),13)
        self.assertLessEqual(max(counts.values())-min(counts.values()),1)
        self.assertNotIn('regional',s['response_growth_allocations'])

    def test_publish_target_is_fixed(self):
        from test_event_drafts import EventDrafts
        case=EventDrafts();case.setUp();s=case.frozen()
        s=m.draw_responses(s,{'slot_id':case.sid},api);slot=s['schedule'][0]
        draft=case.m.build(s,case.sid,api)['payload']
        if slot['drawn_type']=='actual_opposition':
            draft['opponent'].update(name=slot['situation']['stakeholders'][0]['actor'],action=slot['situation']['stakeholders'][0]['action'])
        first=draft['choices'][0]
        first['growth_targets']=[{'score':slot['core_target'],'node_id':slot['node_id'],'scope':'node'}]
        out=m.hydrate(draft,slot,api)
        self.assertEqual(out['response_growth_targets'],slot['response_growth_targets'])
        for key,value in [('effect_review',{'primary':'cash'}),('growth_targets',[])]:
            bad=copy.deepcopy(draft);bad['choices'][1][key]=value
            with self.assertRaises(ValueError):m.hydrate(bad,slot,api)
