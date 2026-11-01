import copy
from generation_concept_fixture import approve
import unittest
from types import SimpleNamespace
from test_standard_runtime import e, reviews, event_payload

w=e.dependency('사건생성절차')
api=SimpleNamespace(**vars(e))

class GenerationStages(unittest.TestCase):
    def core(self,s,sid):
        rows={k:{'eligible':k=='growth','reason':'검증용 성장 기회만 가능한 상태'} for k in w.OPPORTUNITY['weights']}
        out=w.draw_opportunity(s,{'slot_id':sid,'reviews':rows},api)
        return approve(out,sid,e,api)
    def planned(self):
        s=e.begin_quarter(e.fresh_state('new-generation-test'))
        s=e.plan_quarter(s,reviews(s))
        for slot in list(s['schedule']):s=self.core(s,slot['id'])
        return s
    def frozen(self):
        s=self.planned();slot=s['schedule'][0]
        actor={'actor':'현장 담당자','interest':'원활한 운영','demand':'책임 구분','action':'운영 조건 협의 요청'}
        situation={'problem':'담당자들이 책임 구분을 요청하였사옵니다.','context_basis':'기존 업무','fact_status':'검증용 가상 상황','stakes':'업무 지연','stakeholders':[actor]}
        reporter=next(iter(s['people']))
        s=w.freeze(s,{'slot_id':slot['id'],'reporter_id':reporter,'situation':situation},api)
        return s,slot['id']
    def ready(self):
        s,sid=self.frozen();return w.draw_responses(s,{'slot_id':sid},api),sid
    def test_weighted_draw_candidates_and_no_redraw(self):
        seen=set()
        for n in range(60):
            s=e.begin_quarter(e.fresh_state(str(n)));s=e.plan_quarter(s,reviews(s));sid=s['schedule'][0]['id']
            self.assertEqual(s['schedule'][0]['generation_stage'],'awaiting_opportunity')
            s=self.core(s,sid);slot=s['schedule'][0];seen.add(slot['drawn_type'])
            self.assertIn(slot['primary_field_id'],w.OPPORTUNITY['growth_links'][slot['core_target']])
            self.assertEqual(slot['opportunity_weights'],{'growth':50})
            with self.assertRaises(ValueError):self.core(s,sid)
        self.assertEqual(seen,{'policy_competition','actual_opposition'})
    def test_existing_slot_keeps_old_policy_and_saved_draw_is_not_changed(self):
        s=e.begin_quarter(e.fresh_state('old-type-slot'));s=e.plan_quarter(s,reviews(s))
        slot=s['schedule'][0];slot.pop('event_type_draw_version')
        out=self.core(s,slot['id'])
        self.assertEqual(out['schedule'][0]['drawn_type'],'policy_competition')
        before=copy.deepcopy(out)
        with self.assertRaises(ValueError):self.core(out,slot['id'])
        self.assertEqual(out,before)

    def test_all_six_weights_and_targets(self):
        seen=set()
        for n in range(150):
            s=e.begin_quarter(e.fresh_state(str(n)));s=e.plan_quarter(s,reviews(s));sid=s['schedule'][0]['id']
            rows={k:{'eligible':True,'reason':'실행 가능 근거','target':'일본' if k=='diplomatic_attitude' else '구체적인 시험 대상','field_ids':w.OPPORTUNITY['effect_links'].get(k,[]),'contact_basis':'기존 연락'} for k in w.OPPORTUNITY['weights']}
            out=w.draw_opportunity(s,{'slot_id':sid,'reviews':rows},api);slot=out['schedule'][0]
            self.assertEqual(slot['opportunity_weights'],w.OPPORTUNITY['weights']);seen.add(slot['core_effect'])
            self.assertEqual(out['cash'],s['cash']);self.assertEqual(out['projects'],s['projects'])
        self.assertEqual(seen,set(w.OPPORTUNITY['weights']))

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
        for c,fid in zip(p['choices'],slot['field_ids']):
            c['component_spec']['field_id']=fid
            c['response']['action']='시험 대응 '+str(c['number'])
            c['effect_review']={'primary':'growth','direct_result':'시험 성과','reason':'직접 개선','nonduplication':'중복 없음'}
        p['choices'][0]['proposer_id']=slot['reporter_id']
        target=p['choices'][0]['growth_targets'][0];target['score']=slot['core_target']
        if slot['kind']=='central':
            if slot['core_target'] in w.OPPORTUNITY['local_scores']:
                target.update(scope='node',node_id=next(iter(s['countries']['조선']['nodes'])))
            else:target.update(scope='central',node_id=None)
        p['opponent'].update(faction='왕권파',faction_basis_reason='시험 기반')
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

    def test_numbered_policy_publishes_through_staged_workflow(self):
        seen=set()
        for n in range(20):
            s=e.begin_quarter(e.fresh_state(str(n)));s=e.plan_quarter(s,reviews(s))
            s=self.core(s,s['schedule'][0]['id']);slot=s['schedule'][0]
            if slot['drawn_type'] in seen:continue
            actor={'actor':'현장 담당자','interest':'담당 업무','demand':'운영 조건 조정','action':'인수 조건 협의 요청'}
            situation={'problem':'담당자들이 운영 조건 조정을 요청하였사옵니다.','context_basis':'기존 인수 업무','fact_status':'검증용 가상 상황','stakes':'인수 지연','stakeholders':[actor]}
            s=w.freeze(s,{'slot_id':slot['id'],'reporter_id':next(iter(s['people'])),'situation':situation},api)
            s=w.draw_responses(s,{'slot_id':slot['id']},api)
            p=self.payload(s);out=e.publish_event(s,p)
            self.assertEqual(out['events'][p['id']]['type'],slot['drawn_type']);seen.add(slot['drawn_type'])
            if len(seen)==2:break
        self.assertEqual(seen,{'policy_competition','actual_opposition'})
