import copy
from decimal import Decimal
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'tests'))
import test_standard_runtime as fixture

def module(name):
    spec=importlib.util.spec_from_file_location('withdrawal_'+name,ROOT/(name+'.py'))
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return fixture.install_v1(value)

class WithdrawalRuntimeTests(unittest.TestCase):
    def setUp(self):self.e=module('표준운영');self.d=self.e.dependency('외교사건')
    def prepared(self,candidate='sever_relations'):
        s=self.e.begin_quarter(self.e.fresh_state('withdrawal-runtime'))
        s['attitudes']['일본']=15
        s['diplomacy_registry']=self.d.initial_registry(s);s['diplomacy_registry']['enabled']=True
        p=s['diplomacy_registry']['countries']['일본'];p.update(representative_present=True,trade_active=True,cooperations=[{'id':'target','status':'active'},{'id':'keep','status':'active'}])
        row=copy.deepcopy(next(c for c in self.d.RULE['candidates'] if c['id']==candidate))
        selected={'country':'일본','candidate_id':candidate,'name':row['name'],'attitude':15,'band':'hostile','rule':row,'profile':copy.deepcopy(p),'reward_profile':copy.deepcopy(self.d.RULE['withdrawal_reward_profile'])}
        slot={'id':'withdrawal-slot','kind':'central','node_id':next(iter(s['countries']['조선']['nodes'])),'field_ids':[20,1,3],'diplomacy_selection':selected,'diplomacy_selection_hash':self.d.signature(selected)}
        s['schedule']=[slot];event=fixture.event_payload(s,slot)
        event['diplomacy_selection']=copy.deepcopy(selected)
        event['opponent'].pop('faction');event['opponent']['country']='일본';event['opponent']['basis']['country']='일본'
        for choice,action in zip(event['choices'],['강경','협상','회피']):choice['foreign_action']=action
        if candidate=='withdraw_cooperation':event['withdrawal_cooperation_id']='target'
        return s,event
    def test_all_grades_relationship_growth_experience_and_attitude_once(self):
        effects={}
        for grade in ['성공','대성공','초성공','실패','대실패','초실패']:
            with self.subTest(grade=grade):
                s,event=self.prepared();s=self.e.publish_event(s,event);before=copy.deepcopy(s)
                rows=s['events'][event['id']]['choices'][0]['disclosure']['rows']
                shown=next(r for r in rows if r['grade']==grade)
                self.assertIn('통보 집행 저지' if grade in self.e.SUCCESS else '사전 공개한 통보대로 실행',shown['direct'])
                with patch.object(self.e,'grade',return_value=grade):out=self.e.resolve_event(s,event['id'],1)
                self.assertEqual(out['diplomacy_registry']['countries']['일본']['relation'],'traditional' if grade in self.e.SUCCESS else 'severed')
                self.assertTrue(out['diplomacy_registry']['countries']['일본']['trade_active'])
                self.assertTrue(out['diplomacy_registry']['countries']['일본']['representative_present'])
                self.assertEqual(out['cash'],before['cash']);self.assertEqual(out['factions'],before['factions'])
                growth=[x for x in out['effects'] if x['source_id']==event['choices'][0]['policy_id']]
                self.assertEqual(len(growth),0 if grade in ('성공','실패') else 1)
                if growth:effects[grade]=(Decimal(growth[0]['annual_pp']),growth[0]['end']-growth[0]['start'])
                components=[x for x in out['modifiers'] if x.get('source')==event['id']]
                self.assertEqual(len(components),1 if grade.startswith('초') else 0)
                if components:self.assertEqual(components[0]['modifier'],1 if grade=='초성공' else -1)
                amount=3 if grade.startswith('초') else 2 if grade.startswith('대') else 1
                self.assertEqual(out['attitudes']['일본'],15-amount)
                self.assertEqual(len([x for x in out['results'][-1]['changes'] if x.get('label')=='일본 태도']),1)
                self.assertFalse(out['diplomacy_registry']['active'])
                rendered=module('표준출력').result_block(out['results'][-1],out)
                self.assertIn('기존 관계 유지' if grade in self.e.SUCCESS else '외교 관계 전통 관계 → 단절',rendered)
                with self.assertRaises(ValueError):self.e.resolve_event(out,event['id'],1)
        self.assertEqual(effects['대성공'],effects['초성공'])
        self.assertEqual(effects['대실패'],effects['초실패'])
        self.assertEqual(effects['대성공'][0],-effects['대실패'][0])
        self.assertEqual(effects['대성공'][1],effects['대실패'][1])
    def test_published_reward_snapshot_survives_later_rule_edits(self):
        s,event=self.prepared();s=self.e.publish_event(s,event)
        with patch.dict(self.d.RULE['withdrawal_reward_profile']['grades']['대성공'],growth_success_units=99):
            with patch.object(self.e,'grade',return_value='대성공'):out=self.e.resolve_event(s,event['id'],1)
        effect=next(x for x in out['effects'] if x['source_id']==event['choices'][0]['policy_id'])
        expected=Decimal(self.e.GROWTH.RULE['fields']['교육']['성공'])*Decimal('0.75')
        self.assertEqual(Decimal(effect['annual_pp']),expected)
    def test_new_cooperation_principle_has_explicit_successful_completion_route(self):
        rule=self.d.RULE['cooperation_lifecycle']
        self.assertEqual(rule['formation_basis'],'actual_executed_choice_after_resolution')
        self.assertEqual(rule['project_start'],'promise_only')
        self.assertEqual(set(rule['project_success_grades']),set(self.e.SUCCESS))
        self.assertTrue(all(c['resolution_status']=='confirmed' for c in self.d.RULE['candidates'] if c['id'] in rule['candidate_ids']))
    def test_each_notice_changes_only_explicit_target(self):
        for candidate,field,expected in [('representative_recall','representative_present',False),('trade_stop','trade_active',False),('withdraw_cooperation','cooperations',None)]:
            with self.subTest(candidate=candidate):
                s,event=self.prepared(candidate);s=self.e.publish_event(s,event)
                with patch.object(self.e,'grade',return_value='실패'):out=self.e.resolve_event(s,event['id'],1)
                p=out['diplomacy_registry']['countries']['일본']
                self.assertEqual(p['relation'],'traditional')
                self.assertIn('→',module('표준출력').result_block(out['results'][-1],out))
                if field=='cooperations':self.assertEqual(p[field],[{'id':'target','status':'ended'},{'id':'keep','status':'active'}])
                else:self.assertIs(p[field],expected)
    def test_unknown_or_missing_target_rejected_before_roll(self):
        for candidate in ['representative_recall','withdraw_cooperation']:
            s,event=self.prepared(candidate);before=copy.deepcopy(s)
            if candidate=='representative_recall':s['diplomacy_registry']['countries']['일본']['representative_present']=None
            else:event.pop('withdrawal_cooperation_id')
            with patch.object(self.e,'roll') as roll:
                with self.assertRaises(ValueError):self.e.publish_event(s,event)
                roll.assert_not_called()
            self.assertFalse(s['events'])
    def test_stale_relation_rejects_atomic_resolution(self):
        s,event=self.prepared();s=self.e.publish_event(s,event)
        s['diplomacy_registry']['countries']['일본']['relation']='severed';before=copy.deepcopy(s)
        with patch.object(self.e,'grade',return_value='대실패'):
            with self.assertRaisesRegex(ValueError,'현재 외교 관계'):self.e.resolve_event(s,event['id'],1)
        self.assertEqual(s,before)
    def test_duplicate_rewards_or_forged_profiles_rejected(self):
        s,event=self.prepared();event['choices'][0]['effects_by_grade']['대성공']=[{'kind':'attitude','country':'일본','delta':1,'reason':'중복 보상'}]
        with self.assertRaisesRegex(ValueError,'중복'):self.e.publish_event(s,event)
        s,event=self.prepared();s['schedule'][0].pop('diplomacy_selection')
        with self.assertRaisesRegex(ValueError,'주입'):self.e.publish_event(s,event)
    def test_withdrawal_candidates_activate_while_unfinished_candidates_stay_excluded(self):
        s,event=self.prepared();s['diplomacy_registry']['enabled']=False;before=copy.deepcopy(s)
        out=self.d.activate(s,{'player_text':'구현 완료 후보만 활성화'},self.e.SimpleNamespace(**self.e.__dict__))
        self.assertEqual(s,before)
        self.assertTrue(out['diplomacy_registry']['enabled'])
        record=out['diplomacy_registry']['history'][-1]
        withdrawals={c['id'] for c in self.d.RULE['candidates'] if c['kind']=='withdrawal'}
        self.assertTrue(withdrawals)
        self.assertLessEqual(withdrawals,set(record['ready_candidates']))
        pending={c['id'] for c in self.d.RULE['candidates'] if self.d.runtime_reasons(c)}
        self.assertTrue(pending)
        self.assertEqual(set(record['excluded_candidates']),pending)
        eligible={c['id'] for c in self.d.candidates(out,'일본')['eligible']}
        self.assertIn('sever_relations',eligible)
        self.assertFalse(eligible & pending)
        for key in ('cash','attitudes','results','draws','projects','schedule'):
            self.assertEqual(out[key],before[key])

if __name__=='__main__':unittest.main()
