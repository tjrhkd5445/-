import sys as _legacy_sys
from pathlib import Path as _LegacyPath
_legacy_sys.path.insert(0,str(_LegacyPath(__file__).resolve().parents[2]/'tests'))
import legacy_relative_fixture as legacy_fixture
import copy
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'tests'))
import test_standard_runtime as fixture

def module(name):
    spec=importlib.util.spec_from_file_location('personfields_'+name,ROOT/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return legacy_fixture.install_v1(m)

class PersonFieldsTests(unittest.TestCase):
    def setUp(self):self.e=module('표준운영');self.m=self.e.dependency('인물분야');self.api=self.e.SimpleNamespace(**vars(self.e))
    def migrate(self,s=None):return self.m.activate(s or self.e.fresh_state('person43'),{'player_text':'확정43개·보정별 하나에 이관'},self.api)
    def test_every_person_has_exactly_one_field_and_modifier_preserves_value_and_id(self):
        old=self.e.fresh_state('migrate');s=self.migrate(old)
        self.assertEqual(len(self.m.FIELDS),43);self.assertEqual(len(self.m.BY_PERSON),43)
        self.assertEqual(len(s['field_capacities']['조선']),43)
        self.assertEqual({m['id']:m['modifier'] for m in old['modifiers']},{m['id']:m['modifier'] for m in s['modifiers']})
        self.assertEqual(len(s['person_field_migration']['rows']),len(s['modifiers']))
        self.assertNotEqual(next(m['field_id'] for m in s['modifiers'] if m['id'].endswith('-07')),next(m['field_id'] for m in s['modifiers'] if m['id'].endswith('-08')))
        with self.assertRaises(ValueError):self.migrate(s)
        self.assertIn('43개',self.e.dependency('표준출력').render_modifiers(s))
    def test_missing_modifier_assignment_fails_atomically(self):
        s=self.e.fresh_state('unknown');m=copy.deepcopy(s['modifiers'][0]);m['id']='new-unmapped';s['modifiers'].append(m);self.e.refresh_views(s);before=copy.deepcopy(s)
        with self.assertRaisesRegex(ValueError,'이관표'):self.migrate(s)
        self.assertEqual(s,before)
    def test_old_published_bonuses_schedules_and_hash_survive_migration(self):
        s=self.e.begin_quarter(self.e.fresh_state('old-published'));slot={'id':'old','kind':'regional','node_id':next(iter(s['countries']['조선']['nodes'])),'field_ids':[20,1,3]};s['schedule']=[slot]
        event=fixture.event_payload(s,slot);s=self.e.publish_event(s,event);before=copy.deepcopy(s)
        out=self.migrate(s)
        self.assertEqual(out['events'],before['events']);self.assertEqual(out['schedule'],before['schedule']);self.assertEqual(out['draws'],before['draws'])
        with patch.object(self.e,'grade',return_value='초성공'):out=self.e.resolve_event(out,event['id'],1)
        component=next(m for m in out['modifiers'] if m.get('source')==event['id'])
        self.assertIn(component['field_id'],self.m.FIELDS)
        self.assertIn('초성공',self.e.dependency('표준출력').result_block(out['results'][-1],out))
    def test_primary_owner_and_response_scopes_are_fixed_without_repeated_inference(self):
        s=self.e.begin_quarter(self.migrate());s=self.e.plan_quarter(s,[{'history_id':h['id'],'eligible':False,'reason':'격리 검수'} for h in self.e.history_candidates(s)]);g=self.e.dependency('사건생성절차')
        slot=s['schedule'][0];slot.pop('choice_opportunity_version',None);reviews={k:{'eligible':k=='growth','reason':'성장만 검수'} for k in g.OPPORTUNITY['weights']}
        s=g.draw_opportunity(s,{'slot_id':slot['id'],'reviews':reviews},self.api);slot=s['schedule'][0]
        self.assertEqual(slot['reporter_id'],self.m.FIELDS[slot['primary_field_id']]['person_id'])
        payload={'slot_id':slot['id'],'situation':{'problem':'기존 운반과 담당 업무의 개선을 의논합니다.','context_basis':'가상 기존 업무','fact_status':'가상 현안','stakes':'업무 개선','stakeholders':[{'actor':'실무 담당자','interest':'인수 부담','demand':'절차 정리','action':'개선 의견을 제출한다'}]}}
        from generation_concept_fixture import approve
        s=approve(s,slot['id'],self.e,self.api)
        s=g.freeze(s,payload,self.api);s=g.draw_responses(s,{'slot_id':slot['id']},self.api)
        self.assertTrue(all('regional' in self.m.FIELDS[fid]['slots'] for fid in s['schedule'][0]['field_ids']))
        self.assertEqual(len({self.m.FIELDS[fid]['person_id'] for fid in s['schedule'][0]['field_ids']}),3)
        self.assertFalse(self.m.available(s,self.m.FIELDS[142],'central'))
        s['aviation_introduced']=True
        self.assertTrue(self.m.available(s,self.m.FIELDS[142],'central'))
        self.assertEqual(self.e.person(s,self.m.FIELDS[142]['person_id'])['office'],'공군국장')
    def test_central_growth_includes_common_scores_and_preserves_node_scope(self):
        import random
        g=self.e.dependency('사건생성절차');state=self.migrate()
        scores=g.growth_scores(state,'central')
        self.assertEqual(set(scores),set(g.OPPORTUNITY['local_scores'])|{'왕권','외교','육군','해군'})
        self.assertNotIn('왕권',g.growth_scores(state,'regional'))
        state['aviation_introduced']=True
        self.assertIn('공군',g.growth_scores(state,'central'))
        node=next(iter(state['countries']['조선']['nodes']))
        slot={'kind':'central','primary_field_id':101,'core_effect':'growth','core_target':'왕권'}
        self.assertTrue(g.matches_growth_target({'score':'교육','scope':'node','node_id':node},'교육',slot))
        self.assertFalse(g.matches_growth_target({'score':'교육','scope':'central'},'교육',slot))
        self.assertTrue(g.matches_growth_target({'score':'왕권','scope':'central'},'왕권',slot))
        state['response_growth_allocations']={'central':{x:5 for x in scores if x not in g.OPPORTUNITY['local_scores']}}
        before=copy.deepcopy(state['response_growth_allocations'])
        g.allocate_responses(state,slot,self.m,random.Random(13),self.api)
        self.assertTrue(set(slot['response_growth_targets'])<=set(g.OPPORTUNITY['local_scores']))
        self.assertEqual(len(set(slot['response_growth_targets'])),2)
        self.assertTrue(all(state['response_growth_allocations']['central'][x]==before['central'][x] for x in before['central']))

    def test_central_primary_draw_reaches_common_and_central_scores(self):
        g=self.e.dependency('사건생성절차');seen=set()
        base=self.e.begin_quarter(self.migrate())
        slot={'id':'central-candidate-test','kind':'central','node_id':None,
              'person_field_version':2,**g.initial_slot('test',0,'central-candidate-test','central',False)}
        reviews={k:{'eligible':k=='growth','reason':'성장 후보 검증'} for k in g.OPPORTUNITY['event_weights']}
        for seed in range(200):
            state=copy.deepcopy(base);state['seed']=str(seed);state['schedule']=[copy.deepcopy(slot)]
            out=g.draw_opportunity(state,{'slot_id':slot['id'],'reviews':reviews},self.api)
            drawn=out['schedule'][0];seen.add(drawn['core_target'])
            self.assertIn(drawn['primary_field_id'],self.m.pool(out,'central'))
            self.assertEqual(state['schedule'][0],slot)
        self.assertEqual(seen,set(g.growth_scores(base,'central')))

    def policy(self,fields):
        s=self.e.begin_quarter(self.migrate());slot={'id':'new-policy','kind':'central','node_id':None,'field_ids':fields};s['schedule']=[slot]
        event=fixture.event_payload(s,slot);event['type']='policy_competition';event.pop('opponent');event['reporter_id']=self.m.FIELDS[fields[0]]['person_id']
        for c,fid in zip(event['choices'],fields):c['proposer_id']=self.m.FIELDS[fid]['person_id'];c['component_spec']['field_id']=fid
        return s,event
    def test_foreign_proposal_uses_domestic_scores_supporting_faction_and_own_capacity(self):
        s,event=self.policy([103,126,104]);s=self.e.publish_event(s,event);bonus=s['events'][event['id']]['bonuses']['2']
        self.assertIn('안동김씨파',bonus['parts']);self.assertEqual(bonus['source_field_id'],126)
        self.assertIn('청나라교섭 역량',bonus['parts']);self.assertTrue(all(not k.startswith('청나라 ') for k in bonus['parts']))
        for grade in ('성공','실패'):
            with patch.object(self.e,'grade',return_value=grade):out=self.e.resolve_event(s,event['id'],2)
            self.assertEqual(out['factions'],s['factions']);self.assertEqual(out['attitudes'],s['attitudes'])
    def test_foreign_baseline_against_domestic_choice_also_has_no_faction_transfer(self):
        s,event=self.policy([126,103,104]);s=self.e.publish_event(s,event)
        with patch.object(self.e,'grade',return_value='대실패'):out=self.e.resolve_event(s,event['id'],2)
        self.assertEqual(out['factions'],s['factions'])
    def test_central_only_fields_cannot_be_regional_and_attitude_bonus_is_rejected(self):
        s,event=self.policy([103,126,104]);s['schedule'][0]['kind']='regional'
        with self.assertRaisesRegex(ValueError,'범위'):self.e.publish_event(s,event)
        s,event=self.policy([103,126,104]);event['choices'][1]['basis']['attitude_countries']=['청나라']
        with self.assertRaisesRegex(ValueError,'태도'):self.e.publish_event(s,event)
    def test_locked_old_and_new_capacity_cannot_duplicate_same_modifiers(self):
        old=self.e.fresh_state('overlap');s=self.migrate(old)
        req={'id':'req','country':'조선','field_id':106,'policy_id':'p','player_text':'교육 추가'};s['capacity_requests']=[req]
        b={'country':'조선','fields':['행정','교육'],'policy_id':'p','capacity_reviews':[{'field_id':106,'request_id':'req','applies':True,'reason':'추가 교육'}]}
        bonus=self.e.basis(s,b,[7,1,3])
        self.assertEqual(bonus['parts']['교육·인력양성 역량'],old['field_capacities']['조선']['7']['total'])

if __name__=='__main__':unittest.main()
