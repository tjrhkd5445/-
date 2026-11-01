"""실제 원장을 열지 않는 정치 자유행동의 편성·공개·판정 회귀 검증."""
import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_standard_runtime as fixture


class PoliticalEventsTests(unittest.TestCase):
    def setUp(self):
        path=Path(__file__).resolve().parents[1]/'새게임5/표준운영.py'
        spec=importlib.util.spec_from_file_location('political_engine',path)
        self.e=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.e)
        self.api=SimpleNamespace(**vars(self.e))
        self.p=self.e.dependency('정치사건');self.w=self.e.dependency('사건생성절차')

    def state(self,kind='policy_competition'):
        e=self.e
        s=e.dependency('인물분야').activate(e.fresh_state('political-tests'),{'player_text':'43분야 검증'},self.api)
        s=e.begin_quarter(s)
        slot={'id':'political-slot','kind':'central','node_id':None,'field_ids':[101],'primary_field_id':101,
              'reporter_id':'person-00-prime-minister-1','generation_version':2,'person_field_version':2,
              'political_event_version':1,'political_category':'political','political_context':self.p.context(s),
              'generation_stage':'awaiting_situation','drawn_type':kind,'core_effect':'growth','core_target':'왕권'}
        s['schedule']=[slot]
        actor={'actor':'인사 추천을 요구한 대신들','interest':'인사 참여권','demand':'추천 기회 보장',
               'action':'담당자 인계를 보류한다.' if kind=='actual_opposition' else '추천 절차 협의를 청한다.'}
        situation={'problem':'전하, 관원을 추천할 절차를 정하여 주시옵소서.','context_basis':'기존 관직과 인계 권한',
                   'fact_status':'검증용 신규 가상 쟁점','stakes':'담당자 인계','stakeholders':[actor]}
        return self.w.freeze(s,{'slot_id':slot['id'],'situation':situation},self.api)

    def draft(self,s):
        slot=s['schedule'][0]
        draft={'id':'political-event','slot_id':slot['id'],'title':'인사 추천 논의','type_reason':'추첨된 유형에 맞춘 신규 쟁점',
               'political_issue':{'id':'issue-1','title':'추천 참여','basis':'공개한 신규 요구','participants':['일부 대신'],
                   'demands':'추천 기회','conflict':'임명 절차','current_action':'추천 절차 협의','resolution_condition':'절차 합의',
                   'visibility':'공개 요구·비공개 접촉 구분','execution_basis':['해당 부처 인계 권한'],'status':'제기'}}
        if slot['drawn_type']=='actual_opposition':
            draft['opponent']={'name':'인사 추천을 요구한 대신들','action':'담당자 인계를 보류한다.','failure_effect':'인계 보류 지속',
                'faction':'안동김씨파','faction_basis_reason':'인계를 주도한 대신들의 소속',
                'basis':{'country':'조선','fields':['행정','왕권']},'capacity_field_ids':[102],
                'bonus_text':'행정·왕권·안동김씨파·내무행정 역량','requirement':{'difficulty':'보통','reason':'인계 권한으로 공동 대응'}}
        return draft

    def completed(self,s,draft):
        slot=s['schedule'][0];d=s['event_drafts'][0]
        event=fixture.event_payload(s,slot)
        event.update(id=d['id'],title=d['title'],type=d['type'],reporter_id=d['reporter_id'],speech=d['speech'],
                     situation=d['situation'],situation_hash=d['situation_hash'],stakeholder_review=d['stakeholder_review'],
                     free_action=True,free_action_version=2,political_event_version=1)
        if d['type']=='actual_opposition':event['opponent']=copy.deepcopy(d['opponent'])
        else:event.pop('opponent',None)
        event['choices']=event['choices'][:1];c=event['choices'][0]
        c['proposer_id']=d['reporter_id'];c['basis']['fields']=['행정','왕권']
        c['requirement']={'difficulty':'보통','reason':'기존 추천 절차와 인계 책임을 조정한다.'}
        c['growth_targets']=[{'country':'조선','node_id':next(iter(s['countries']['조선']['nodes'])),'scope':'node','score':'행정','reason':'추천·인계 실무 개선'}]
        return event

    def test_category_draw_independent_and_old_slots_untouched(self):
        s=self.state();seen=set()
        for seed in range(100):
            s['seed']=str(seed);slot=copy.deepcopy(s['schedule'][0]);self.p.draw(s,slot)
            seen.add(slot['political_category']);self.assertEqual(slot['drawn_type'],'policy_competition')
            self.assertEqual(slot['field_ids'],[101])
        self.assertEqual(seen,{'administrative','political'})
        slot={'primary_field_id':101};before=copy.deepcopy(slot);self.p.draw(s,slot);self.assertEqual(slot,before)
        slot={'primary_field_id':102,'political_event_version':1};self.p.draw(s,slot);self.assertNotIn('political_category',slot)

    def test_no_responses_or_extra_slot_and_new_issue_without_prior(self):
        s=self.state();before=copy.deepcopy(s)
        with self.assertRaises(ValueError):self.w.draw_responses(s,{'slot_id':'political-slot'},self.api)
        out=self.e.prepare_free_action(s,self.draft(s))
        self.assertEqual(len(out['schedule']),1);self.assertEqual(out['draws'],s['draws'])
        self.assertEqual(out.get('response_growth_allocations'),s.get('response_growth_allocations'))
        self.assertEqual(out['event_drafts'][0]['choices'],[]);self.assertIn('issue-1',out['political_issues'])
        self.assertNotIn('political_issue',out['event_drafts'][0]);self.assertEqual(s,before)
        view=self.e.dependency('운영조회').event_view(out,'political-event')
        self.assertEqual(view['choices'],[])
        with self.assertRaises(ValueError):self.e.prepare_free_action(out,self.draft(s))

    def test_both_types_publish_single_and_resolve_with_existing_rules(self):
        for kind in ('policy_competition','actual_opposition'):
            with self.subTest(kind=kind):
                s=self.state(kind);s=self.e.prepare_free_action(s,self.draft(s))
                d=s['event_drafts'][0];event=self.completed(s,d)
                out=self.e.publish_event(s,event);record=out['events'][event['id']]
                self.assertEqual(record['relative_rule']['version'],'integrated-v2')
                self.assertEqual(record['choices'][0]['relative_forecast']['distribution_kind'],'nonopposed' if kind=='policy_competition' else 'opposed')
                self.assertEqual(record['political_issue_id'],'issue-1')
                with patch.object(self.e,'roll',side_effect=lambda s,k,n:n if ':relative' in k else 1):
                    result=self.e.resolve_event(out,event['id'],1)
                self.assertEqual(result['events'][event['id']]['status'],'resolved')
                self.assertEqual(result['political_issues']['issue-1']['status'],'제기')

    def test_opponent_snapshot_and_type_are_fixed(self):
        s=self.state('actual_opposition');s=self.e.prepare_free_action(s,self.draft(s));d=s['event_drafts'][0]
        event=self.completed(s,d);frozen=copy.deepcopy(d['opponent']['relative_power'])
        s['countries']['조선']['central']['왕권']=200
        self.e.refresh_views(s)
        record=self.e.publish_event(s,event)['events'][event['id']]
        self.assertEqual(record['opponent']['relative_power'],frozen)
        event['type']='policy_competition'
        with self.assertRaises(ValueError):self.e.publish_event(s,event)

    def test_issue_resolution_requires_explicit_reason_and_preserves_history(self):
        s=self.state();s=self.e.prepare_free_action(s,self.draft(s))
        with self.assertRaises(ValueError):self.p.update_issue(s,{'id':'issue-1','status':'해소','current_action':'합의'},self.api)
        out=self.p.update_issue(s,{'id':'issue-1','status':'해소','current_action':'추천 절차 합의','reason':'당사자가 요구 충족을 확인'},self.api)
        self.assertEqual(out['political_issues']['issue-1']['status'],'해소')
        self.assertEqual(len(out['political_issues']['issue-1']['history']),2)

    def test_drafting_and_public_report_keep_hidden_issue_out_of_dialogue(self):
        for kind in ('policy_competition','actual_opposition'):
            s=self.state(kind)
            template=self.e.dependency('사건입력틀').build(s,'political-slot',self.api)
            self.assertEqual(template['command'],'prepare-free-action')
            payload=self.draft(s);payload['political_issue']['participants']=['아직 발견되지 않은 비공개 참여자']
            s=self.e.prepare_free_action(s,payload)
            body=self.e.dependency('표준출력').render_report(s)
            self.assertIn('사용자 자유행동 대기',body)
            self.assertNotIn('아직 발견되지 않은 비공개 참여자',body)
            self.assertNotIn('**1.',body)
            if kind=='actual_opposition':
                self.assertNotIn('**대응 행동:**',body)
                self.assertNotIn('**실패 피해:**',body)
                self.assertNotIn('인계 보류 지속',body)
                self.assertIn('**실제 상대:** 인사 추천을 요구한 대신들',body)
                self.assertIn('**상대 보정 기준:**',body)
                opponent=s['event_drafts'][0]['opponent']
                self.assertEqual(opponent['action'],'담당자 인계를 보류한다.')
                self.assertEqual(opponent['failure_effect'],'인계 보류 지속')
            record=self.e.publish_event(s,self.completed(s,s['event_drafts'][0]))['events']['political-event']
            self.assertIn('성공 이상',self.e.dependency('표준출력').event_block(s,record))
            if kind=='actual_opposition':
                self.assertEqual(record['opponent']['failure_effect'],'인계 보류 지속')
                self.assertEqual(record['opponent']['action'],'담당자 인계를 보류한다.')


if __name__=='__main__':unittest.main()
