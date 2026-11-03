import copy
import unittest
from types import SimpleNamespace
from test_standard_runtime import e

api=SimpleNamespace(**vars(e));g=e.dependency('사건생성절차');m=e.dependency('공통사건생성');r=e.dependency('인물분야')

class CommonEventV2(unittest.TestCase):
    def state(self):
        return r.activate(e.fresh_state('common-v2'),{'player_text':'43분야'},api)
    def slot(self,typ='policy_competition'):
        return dict(id='test-common',kind='regional',node_id='gyeonggi',person_field_version=2,choice_opportunity_version=2,drawn_type=typ)
    def reviews(self,kind):
        return {k:dict(eligible=k==kind,reason='실제 경로 검토',target='외부 귀환 정착',source_basis='등록된 국외 귀환민',settlement_basis='현재 정착 가능한 거처',eligible_targets=['보건']) for k in g.OPPORTUNITY['event_weights']}
    def test_all_fields_and_single_effect_count(self):
        s=self.state();slot=self.slot();m.draw(s,slot,{'reviews':self.reviews('growth')},api)
        self.assertEqual(slot['core_target'],'보건')
        self.assertEqual(len(set(slot['field_ids'])),3)
        self.assertEqual(slot['choice_opportunities'][0]['eligible_fields'],r.pool(s,'regional'))
        self.assertEqual(sum(s['choice_field_allocations'].values()),3)
        self.assertEqual(s['choice_effect_event_allocations'],{'growth':1})
        self.assertNotIn('choice_effect_allocations',s)
    def test_growth_targets_use_shared_minimum_counts(self):
        s=self.state();rows=self.reviews('growth');rows['growth']['eligible_targets']=['행정','기술','보건']
        for i in range(12):
            slot={**self.slot(),'id':'balanced-'+str(i),'kind':'central' if i%2 else 'regional'}
            m.draw(s,slot,{'reviews':rows},api)
            self.assertEqual(slot['growth_target_selection']['count_before'],i//3)
        self.assertEqual(s['growth_target_allocations'],{'행정':4,'기술':4,'보건':4})
    def test_field_counts_do_not_affect_uniform_draw(self):
        a=self.state();b=copy.deepcopy(a)
        b['choice_field_allocations']={str(fid):1000+fid for fid in r.pool(b,'regional')}
        first=self.slot();second=self.slot()
        m.draw(a,first,{'reviews':self.reviews('growth')},api);m.draw(b,second,{'reviews':self.reviews('growth')},api)
        self.assertEqual(first['field_ids'],second['field_ids'])
        self.assertTrue(all(row['selection_method']=='uniform' for row in second['choice_opportunities']))
    def test_seed_growth_counts_preserves_and_deduplicates_existing_draws(self):
        s=self.state();s['quarter_index']=25
        rows=[dict(id='one',quarter=25,choice_opportunity_version=2,core_effect='growth',core_target='행정'),dict(id='two',quarter=25,choice_opportunity_version=2,core_effect='growth',core_target='행정')]
        s['schedule']=copy.deepcopy(rows);s['events']={'event-one':{**rows[0],'id':'event-one','slot_id':'one'}}
        before=copy.deepcopy((s['schedule'],s['events']))
        self.assertEqual(m.growth_counts(s),{'행정':2})
        self.assertEqual((s['schedule'],s['events']),before)
        self.assertEqual(m.growth_counts(s),{'행정':2})

    def test_type_first_deterministic(self):
        a=g.initial_slot('seed',3,'a','regional',False)
        self.assertIn(a['drawn_type'],('policy_competition','actual_opposition'))
        self.assertEqual(a,g.initial_slot('seed',3,'a','regional',False))
    def test_political_balanced_factions_and_distinct_fields(self):
        s=self.state();slot=self.slot('actual_opposition');m.draw(s,slot,{'reviews':self.reviews('political_influence')},api)
        self.assertEqual(len(set(slot['choice_factions'])),2)
        self.assertNotIn(slot['opponent_faction'],slot['choice_factions'])
        for fid,fac in zip(slot['field_ids'],slot['choice_factions']):self.assertEqual(r.proposer_faction(s,r.FIELDS[fid]['person_id']),fac)
        self.assertEqual(len(set(slot['field_ids'])),3)
    def test_population_effect_validation_settlement_and_duplicate(self):
        s=self.state();nid=next(iter(s['countries']['조선']['nodes']))
        effect=dict(kind='population_inflow',country='조선',node_id=nid,delta=100,inflow_id='external-group-a',source_country='청나라',source_basis='국외 귀환민 100명',settlement_basis='확보된 거처',reason='귀환 정착')
        before=s['countries']['조선']['nodes'][nid]['population'];changes=[]
        e.validate_direct(s,effect);e.change_direct(s,effect,changes,[])
        self.assertEqual(s['countries']['조선']['nodes'][nid]['population'],before+100)
        with self.assertRaises(ValueError):e.change_direct(s,effect,changes,[])
        with self.assertRaises(ValueError):e.validate_direct(s,{**effect,'source_country':'조선'})
    def test_no_secondary_or_changed_growth_target(self):
        s=self.state();slot=self.slot();m.draw(s,slot,{'reviews':self.reviews('growth')},api)
        choices=[dict(number=i+1,effect_review=dict(primary='growth'),growth_targets=[dict(score='보건',scope='node',node_id='gyeonggi')]) for i in range(3)]
        event=dict(type='policy_competition',choices=choices)
        m.validate(event,slot,api)
        bad=copy.deepcopy(event);bad['choices'][1]['effect_review']['secondary']=['cash']
        with self.assertRaises(ValueError):m.validate(bad,slot,api)
        bad=copy.deepcopy(event);bad['choices'][1]['growth_targets'][0]['score']='교육'
        with self.assertRaises(ValueError):m.validate(bad,slot,api)
    def test_publish_and_resolve_common_growth_and_inflow(self):
        from test_standard_runtime import event_payload
        from generation_concept_fixture import approve,final_linkage
        from unittest.mock import patch
        for effect in ('growth','population_inflow'):
            s=e.begin_quarter(self.state());nid=next(iter(s['countries']['조선']['nodes']))
            slot={**g.initial_slot('common-v2',s['quarter_index'],'v2-e2e','regional',False),**self.slot('actual_opposition'),'id':'v2-e2e','node_id':nid,'generation_version':2,'generation_stage':'awaiting_opportunity','concept_review_required':1}
            s['schedule']=[slot]
            s=g.draw_opportunity(s,{'slot_id':slot['id'],'reviews':self.reviews(effect)},api)
            s=approve(s,slot['id'],e,api)
            actor=dict(actor='현장 담당자',interest='기존 권한',demand='책임 분계',action='인계 보류')
            s=g.freeze(s,dict(slot_id=slot['id'],situation=dict(problem='업무 인계를 보류하였사옵니다.',context_basis='격리 시험',fact_status='검증용 설정',stakes='인계 지연',stakeholders=[actor])),api)
            slot=s['schedule'][0];p=event_payload(s,slot)
            for key in ('type','field_ids','reporter_id','situation','situation_hash','speech','stakeholder_review'):p.pop(key)
            p['opponent'].update(name=actor['actor'],action=actor['action'])
            for c,fid in zip(p['choices'],slot['field_ids']):
                c['proposer_id']=r.FIELDS[fid]['person_id'];c['component_spec']['field_id']=fid
                c['effect_review'].update(primary=effect,target=slot['core_target'])
                if effect=='growth':c['growth_targets'][0]['score']='보건'
                else:
                    c['growth_targets']=[]
                    c['population_settlement']=dict(node_ids=[nid],source_country='청나라',source_basis='국외 귀환민',settlement_basis='확보된 거처')
            final_linkage(p,slot,e)
            before=s['countries']['조선']['nodes'][nid]['population'];s=e.publish_event(s,p)
            with patch.object(e,'grade',return_value='성공'):out=e.resolve_event(s,p['id'],1)
            self.assertEqual(out['events'][p['id']]['choice_opportunity_version'],2)
            if effect=='population_inflow':self.assertEqual(out['countries']['조선']['nodes'][nid]['population'],before+before//1000)

    def test_diplomacy_has_both_types_in_all_bands(self):
        d=e.dependency('외교사건');rows=d.RULE['event_candidates_v2']
        for band in d.RULE['bands']:
            for typ in ('policy_competition','actual_opposition'):
                self.assertTrue(any(band['id'] in x['bands'] and typ in x['allowed_types'] for x in rows))
        # 기존 전쟁 후보의 미구현 자동개전 차단은 보존.
        self.assertTrue(d.runtime_reasons(next(x for x in rows if x['id']=='war_outbreak')))

if __name__=='__main__':unittest.main()
