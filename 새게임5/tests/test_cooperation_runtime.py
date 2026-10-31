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
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT.parent/'tests'))
import test_standard_runtime as fixture

def module(name):
    spec=importlib.util.spec_from_file_location('cooperation_'+name,ROOT/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return legacy_fixture.install_v1(m)

class CooperationRuntimeTests(unittest.TestCase):
    def setUp(self):self.e=module('표준운영')
    def prepared(self,project=False):
        s=self.e.begin_quarter(self.e.fresh_state('cooperation'));slot={'id':'coop','kind':'central','node_id':None,'field_ids':[20,1,3]};s['schedule']=[slot]
        event=fixture.event_payload(s,slot,project=project);event['type']='policy_competition';event.pop('opponent')
        spec={'country':'일본','collection':'cooperations','operation':'create','record':{'id':'training','name':'검수 실무 교류','type':'education','terms':'기존 담당자 사이의 교습·견습을 운영한다. 병력·장비·현금 지급 없음.','end_quarter':None},'facts':{}}
        event['choices'][0]['cooperation_spec']=spec
        return s,event
    def test_actual_adopted_choice_forms_agreement_without_selection_bonus(self):
        s,event=self.prepared();s=self.e.publish_event(s,event);attitudes=copy.deepcopy(s['attitudes'])
        with patch.object(self.e,'grade',return_value='실패'):out=self.e.resolve_event(s,event['id'],2)
        self.assertEqual(out['results'][-1]['adopted'],1)
        self.assertEqual(out['diplomacy_registry']['countries']['일본']['cooperations'][0]['id'],'training')
        self.assertEqual(out['attitudes'],attitudes)
        self.assertIn('외교 협력 성립',self.e.dependency('표준출력').result_block(out['results'][-1],out))
    def test_unexecuted_cooperation_proposal_does_not_form_agreement(self):
        s,event=self.prepared();s=self.e.publish_event(s,event)
        with patch.object(self.e,'grade',return_value='성공'):out=self.e.resolve_event(s,event['id'],2)
        self.assertNotIn('diplomacy_registry',out)
    def test_project_start_is_promise_only_and_successful_completion_forms_once(self):
        for grade in ('성공','대성공','초성공','실패','대실패','초실패'):
            with self.subTest(grade=grade):
                s,event=self.prepared(project=True);s=self.e.publish_event(s,event)
                with patch.object(self.e,'grade',return_value='성공'):s=self.e.resolve_event(s,event['id'],1)
                pid=event['id']+':project';data=s['diplomacy_registry']
                self.assertIsNone(data['countries']['일본']['cooperations']);self.assertEqual(data['promises'][pid]['status'],'promised')
                s['quarter_index']=s['projects'][pid]['due']
                with patch.object(self.e,'grade',return_value=grade):out=self.e.complete_project(s,pid,condition_met=True,reason='가상 완료 검수')
                self.assertEqual(out['diplomacy_registry']['promises'][pid]['status'],'formed' if grade in self.e.SUCCESS else 'promised')
                records=out['diplomacy_registry']['countries']['일본']['cooperations']
                self.assertEqual(len(records or []),1 if grade in self.e.SUCCESS else 0)
                with self.assertRaises(ValueError):self.e.complete_project(out,pid,condition_met=True,reason='중복 금지')
                if grade not in self.e.SUCCESS:
                    out['quarter_index']=out['projects'][pid]['auto_complete_quarter']
                    with patch.object(self.e,'roll',side_effect=AssertionError('자동 완료 재판정 금지')):
                        self.e.finish_delayed_projects(out)
                    self.assertEqual(out['diplomacy_registry']['promises'][pid]['status'],'formed')
                    self.assertEqual(len(out['diplomacy_registry']['countries']['일본']['cooperations']),1)
                    self.e.finish_delayed_projects(out)
                    self.assertEqual(len(out['diplomacy_registry']['countries']['일본']['cooperations']),1)
    def test_delayed_automatic_construction_completion_does_not_form_failed_agreement(self):
        s,event=self.prepared(project=True);event['choices'][0]['project_spec']['project_type']='construction';s=self.e.publish_event(s,event)
        with patch.object(self.e,'grade',return_value='성공'):s=self.e.resolve_event(s,event['id'],1)
        pid=event['id']+':project';s['quarter_index']=s['projects'][pid]['due']
        with patch.object(self.e,'grade',return_value='실패'):s=self.e.complete_project(s,pid,condition_met=True,reason='지연')
        s['quarter_index']=s['projects'][pid]['auto_complete_quarter'];self.e.finish_delayed_projects(s)
        self.assertEqual(s['projects'][pid]['status'],'completed')
        self.assertIsNone(s['diplomacy_registry']['countries']['일본']['cooperations'])
        self.assertEqual(s['diplomacy_registry']['promises'][pid]['status'],'failed')
    def initial(self,kind='special'):
        s,event=self.prepared();s['schedule'][0]['kind']=kind
        for c in event['choices']:
            c.pop('cooperation_spec',None);c['growth_targets']=[]
            c['effect_review']={'primary':'dedicated','direct_result':'최초 외교 관계 확정','reason':'특별사건 교섭 결과','nonduplication':'최초1회','dedicated_basis':'최초 태도 확정 전용 경로'}
        effect={'kind':'register_attitude','country':'미국','value':55,'profile_facts':{'appeared':True,'contact':True,'relation':'unregistered'},'reason':'특별사건의 공개 교섭 결과'}
        for c in event['choices']:
            value=copy.deepcopy(effect);value['value']=55+(c['number']-1)*5
            c['effects_by_grade']['성공']=[value]
        return s,event
    def test_initial_attitude_is_special_only_and_opens_general_candidates_after_resolution(self):
        s,event=self.initial();s=self.e.publish_event(s,event)
        self.assertNotIn('미국',s['attitudes'])
        with patch.object(self.e,'grade',return_value='성공'):out=self.e.resolve_event(s,event['id'],1)
        self.assertEqual(out['attitudes']['미국'],55)
        ids={x['id'] for x in self.e.dependency('외교사건').candidates(out,'미국')['eligible']}
        self.assertIn('first_contact',ids)
        self.assertIn('최초 대조선태도 55 확정',self.e.dependency('표준출력').result_block(out['results'][-1],out))
        s,event=self.initial('central')
        with self.assertRaisesRegex(ValueError,'특별사건'):self.e.publish_event(s,event)
    def test_initial_special_can_register_explicit_first_agreement_without_inventing_scores(self):
        s,event=self.initial();effect=event['choices'][0]['effects_by_grade']['성공'][0]
        effect['profile_facts']['relation']='established'
        effect['agreement']={'country':'미국','collection':'treaties','operation':'create','record':{'id':'initial-treaty','name':'최초 약정','type':'formal_relations','terms':'공개한 연락·회답 경로만 합의한다.','end_quarter':None},'facts':{}}
        s=self.e.publish_event(s,event);countries=copy.deepcopy(s['countries'])
        with patch.object(self.e,'grade',return_value='성공'):out=self.e.resolve_event(s,event['id'],1)
        self.assertNotIn('미국',out['countries'])
        self.assertEqual(out['countries']['조선']['nodes'],countries['조선']['nodes'])
        for country in countries:
            if country!='조선':self.assertEqual(out['countries'][country],countries[country])
        self.assertEqual(out['diplomacy_registry']['countries']['미국']['treaties'][0]['id'],'initial-treaty')
        self.assertFalse(out['diplomacy_registry']['countries']['미국']['treaties_complete'])
    def test_unknown_attitude_or_unpublished_terms_rejected_before_roll(self):
        s,event=self.prepared();event['choices'][0]['cooperation_spec']['country']='미국'
        with patch.object(self.e,'roll') as roll:
            with self.assertRaisesRegex(ValueError,'미등록'):self.e.publish_event(s,event)
            roll.assert_not_called()
        s,event=self.prepared();event['choices'][0]['cooperation_spec']['record'].pop('terms')
        with self.assertRaisesRegex(ValueError,'조건'):self.e.publish_event(s,event)

if __name__=='__main__':unittest.main()
