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
    spec=importlib.util.spec_from_file_location('numbered_'+name,ROOT/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return legacy_fixture.install_v1(m)

class NumberedPolicyTests(unittest.TestCase):
    def setUp(self):
        self.e=module('표준운영');self.r=module('표준출력')
        self.s=self.e.begin_quarter(self.e.fresh_state('numbered-policy'))
        slot={'id':'numbered-slot','node_id':next(iter(self.s['countries']['조선']['nodes'])),'field_ids':[20,1,3]}
        self.s['schedule']=[slot]
        self.event=fixture.event_payload(self.s,slot)
        self.event.update(type='policy_competition',difficulty='보통')
        self.event.pop('opponent')
        for c in self.event['choices']:
            c['response']['action']='구체적인 대응 '+str(c['number'])
            c['effect_review']={'primary':'growth','direct_result':'업무 개선','reason':'직접 성과','nonduplication':'기존 효과와 중복 없음'}
    def publish(self):return self.e.publish_event(self.s,self.event)
    def test_nonopposed_has_one_roll_no_faction_transfer_and_dc(self):
        s=self.publish();calls=[]
        def roll(state,key,sides):calls.append(key);return 10
        with patch.object(self.e,'roll',side_effect=roll):out=self.e.resolve_event(s,self.event['id'],1)
        r=out['results'][-1]
        self.assertEqual(len(calls),1);self.assertEqual(r['dc'],17)
        self.assertIsNone(r['opponent']);self.assertEqual(r['opponents'],[])
        inspected=self.e.dependency('운영조회').result_view(out,self.event['id'])
        self.assertIsNone(inspected['result']['opponent_bonuses'])
        self.assertEqual(out['factions'],s['factions'])
        self.assertIn('DC 17',self.r.result_block(r,out))
        self.assertNotIn('상대 보정:',self.r.result_block(r,out))
    def test_opposed_rolls_only_selected_and_baseline_with_source_capacity(self):
        s=self.publish();ev=s['events'][self.event['id']];calls=[]
        def roll(state,key,sides):calls.append(key);return 10 if key.endswith(':choice:3') else 1
        with patch.object(self.e,'roll',side_effect=roll):out=self.e.resolve_event(s,self.event['id'],3)
        r=out['results'][-1]
        self.assertEqual([x for x in calls if ':choice:' in x],[self.event['id']+':choice:3',self.event['id']+':choice:1'])
        self.assertEqual(r['opponent_bonuses'],ev['baseline_bonus'])
        source=ev['baseline_bonus']['source_field_id']
        self.assertIn(self.e.LINKS.FIELDS[source]['name']+' 역량',r['opponent_bonuses']['parts'])
        self.assertNotIn('다른 대안 판정',self.r.result_block(r,out))
    def test_defeat_adopts_only_baseline_and_allows_overdraft(self):
        c=self.event['choices'][0];c.update(cash_cost=6,reward_kind='유료즉시')
        self.s['cash']=0
        s=self.publish()
        with patch.object(self.e,'roll',side_effect=lambda state,key,sides:1 if key.endswith(':choice:2') else sides):
            out=self.e.resolve_event(s,self.event['id'],2)
        r=out['results'][-1]
        self.assertNotIn(r['grade'],self.e.SUCCESS);self.assertEqual(r['adopted'],1)
        self.assertEqual(out['cash'],-6);self.assertEqual(out['authorized_cash_floor'],-6)
        self.assertTrue(out['numbered_policy_overdrafts'])
        self.e.valid_state(out)
    def test_nonopposed_does_not_apply_difficulty_twice(self):
        self.event['difficulty']='어려움';s=self.publish()
        with patch.object(self.e,'roll',return_value=5):out=self.e.resolve_event(s,self.event['id'],1)
        r=out['results'][-1]
        self.assertEqual(r['adjustment'],0);self.assertEqual(r['dc'],19)
        self.assertEqual(r['player_final'],5+r['player_bonus'])
    def test_paid_selection_still_requires_own_funds_before_rolling(self):
        self.s['cash']=0;c=self.event['choices'][1];c.update(cash_cost=1,reward_kind='유료즉시')
        s=self.publish();before=copy.deepcopy(s)
        with patch.object(self.e,'roll',side_effect=AssertionError('must not roll')):
            with self.assertRaisesRegex(ValueError,'현금 부족'):self.e.resolve_event(s,self.event['id'],2)
        self.assertEqual(s,before)
    def test_free_action_one_or_two_choices_and_output(self):
        self.event['free_action']=True;self.event['choices']=self.event['choices'][:1]
        s=self.publish();html=self.r.event_block(s,s['events'][self.event['id']])
        self.assertIn('비대항',html);self.assertIn('즉시·착수 DC',html)
        self.event['choices']=fixture.event_payload(self.s,self.s['schedule'][0])['choices'][:2]
        for c in self.event['choices']:
            c['response']['action']='구체 대응 '+str(c['number'])
            c['effect_review']={'primary':'growth','direct_result':'업무 개선','reason':'직접 성과','nonduplication':'기존 효과와 중복 없음'}
        s=self.publish();self.assertIn('1번과 대항',self.r.event_block(s,s['events'][self.event['id']]))
    def test_baseline_excludes_requested_extra_capacity(self):
        c=self.event['choices'][0];pid=c['policy_id']
        self.s.setdefault('capacity_requests',[]).append({'id':'extra','field_id':7,'country':'조선','policy_id':pid,'player_text':'교육으로 안내'})
        c['basis']['capacity_reviews']=[{'field_id':7,'request_id':'extra','applies':True,'reason':'교육 안내'}]
        s=self.publish();ev=s['events'][self.event['id']]
        self.assertNotIn('교육·인력양성 역량',ev['baseline_bonus']['parts'])
        self.assertIn('교육·인력양성 역량',ev['bonuses']['1']['parts'])
    def test_free_action_preparation_has_no_rolls_or_live_event(self):
        self.event['free_action']=True;self.event['choices']=self.event['choices'][:1]
        before=copy.deepcopy(self.s)
        out=self.e.prepare_policy(self.s,self.event)
        self.assertEqual(out['events'],before['events']);self.assertEqual(out['draws'],before['draws'])
        self.assertEqual(out['cash'],before['cash'])
        html=self.r.render_report(out)
        self.assertIn('역할극 논의 대기',html);self.assertNotIn('내용 공란',html)
    def test_failed_nonopposed_project_does_not_start_or_spend(self):
        original=fixture.event_payload(self.s,self.s['schedule'][0],project=True,cost=2)['choices'][0]
        original['effect_review']=self.event['choices'][0]['effect_review']
        self.event['choices'][0]=original;self.event['difficulty']='극한'
        s=self.publish()
        with patch.object(self.e,'roll',return_value=1):out=self.e.resolve_event(s,self.event['id'],1)
        self.assertIsNone(out['results'][-1]['adopted']);self.assertEqual(out['projects'],{})
        self.assertEqual(out['cash'],s['cash'])
        self.assertNotIn('의 반대',self.r.result_block(out['results'][-1],out))
    def test_published_legacy_event_keeps_three_way_resolution(self):
        s=self.publish();ev=s['events'][self.event['id']];ev.pop('numbered_policy');ev.pop('baseline_bonus')
        for c in ev['choices']:
            c['execution_by_grade']={g:'choice' if g in self.e.SUCCESS else 'winner' for g in self.e.GRADES}
        ev['disclosure_hash']=self.e.digest({k:v for k,v in ev.items() if k not in ('status','disclosure_hash')})
        with patch.object(self.e,'roll',return_value=5):out=self.e.resolve_event(s,self.event['id'],1)
        self.assertEqual(len(out['results'][-1]['opponents']),2)

    def test_free_action_empty_draft_discloses_original_type(self):
        draft=copy.deepcopy(self.event)
        draft.update(free_action=True,choices=[],status='awaiting_player_free_action',quarter=self.s['quarter_index'])
        self.s['event_drafts']=[draft]
        text=self.r.render_report(self.s)
        self.assertIn('실제 상대:** 없음',text)
        self.assertIn('완성된 1번은 비대항 D10',text)
        draft['type']='actual_opposition'
        draft['opponent']={'name':'공개 상대','action':'자료 인계 거부','bonus_text':'국정 +8','failure_effect':'착수 저지'}
        text=self.r.render_report(self.s)
        for value in ('공개 상대','국정 +8','공개 상대와 D10 대항'):
            self.assertIn(value,text)
        for value in ('자료 인계 거부','착수 저지'):
            self.assertNotIn(value,text)

    def prepare_v2(self):
        slot=self.s['schedule'][0]
        slot.update(kind='special',special_request_id='free-request')
        self.s['special_events']=[{'id':'free-request','title':'자유행동 검증','quarter':self.s['quarter_index'],'status':'scheduled','node_id':slot['node_id'],'field_ids':slot['field_ids']}]
        draft=copy.deepcopy(self.event);draft['choices']=[]
        return self.e.prepare_free_action(self.s,draft)

    def test_v2_creation_and_final_single_choice_resolve(self):
        before=copy.deepcopy(self.s);state=self.prepare_v2()
        self.assertEqual(state['events'],before['events'])
        self.assertEqual(state['draws'],before['draws'])
        self.assertEqual(state['cash'],before['cash'])
        event=copy.deepcopy(self.event);event.update(free_action=True,free_action_version=2)
        event['choices']=event['choices'][:1]
        prepared=self.e.prepare_policy(state,event)
        self.assertIn('추가 보정 확정',self.r.render_report(prepared))
        published=self.e.publish_event(prepared,event)
        with patch.object(self.e,'roll',return_value=10):out=self.e.resolve_event(published,event['id'],1)
        self.assertIsNone(out['results'][-1]['opponent'])
        self.assertEqual(out['factions'],published['factions'])

    def test_v2_rejects_type_change_and_second_choice(self):
        state=self.prepare_v2();event=copy.deepcopy(self.event)
        event.update(free_action=True,free_action_version=2)
        event['choices']=event['choices'][:2]
        with self.assertRaisesRegex(ValueError,'단일1번'):self.e.publish_event(state,event)
        event['choices']=event['choices'][:1];event['type']='actual_opposition'
        with self.assertRaisesRegex(ValueError,'유형·상대'):self.e.publish_event(state,event)

    def test_explicit_defer_and_cancel_special_draft(self):
        state=self.prepare_v2();q=state['quarter_index']
        with self.assertRaisesRegex(ValueError,'사용자 지시'):self.e.defer_free_action(state,{'id':self.event['id'],'action':'cancel'})
        out=self.e.defer_free_action(state,{'id':self.event['id'],'action':'defer','target_quarter':q+1,'player_text':'다음 분기로 이월'})
        self.assertEqual(out['event_drafts'][0]['quarter'],q+1)
        self.assertEqual(out['special_events'][0]['status'],'queued')
        out['quarter_index']=q+1
        slots=self.e.SPECIAL.attach_slots(out,[])
        self.assertEqual(out['event_drafts'][0]['status'],'awaiting_player_free_action')
        self.assertEqual(slots[0]['id'],out['event_drafts'][0]['slot_id'])
        cancelled=self.e.defer_free_action(state,{'id':self.event['id'],'action':'cancel','player_text':'이 사건 취소'})
        self.assertEqual(cancelled['event_drafts'],[])
        self.assertEqual(cancelled['special_events'][0]['status'],'cancelled')

    def test_backup_failure_reports_saved_result_without_success_footer(self):
        before=copy.deepcopy(self.s)
        with patch.object(self.r,'verify_views'),patch.object(self.r.BACKUP,'verify',side_effect=self.r.BACKUP.BackupIncomplete('미커밋 변경')):
            body=self.r.deliver_report(self.s,ROOT)
        self.assertIn('원격 백업 미완료',body)
        self.assertNotIn('원격 push 확인:',body)
        self.assertEqual(self.s,before)

    def test_v2_actual_opponent_is_frozen_and_rolls_against_single_choice(self):
        self.prepare_v2()
        event=fixture.event_payload(self.s,self.s['schedule'][0])
        event['opponent'].update(faction=next(iter(self.s['factions'])),faction_basis_reason='검증용 연결',bonus_text='사전 검수한 상대 보정')
        for c in event['choices']:c['effect_review']=self.event['choices'][0]['effect_review']
        draft=copy.deepcopy(event);draft['choices']=[]
        state=self.e.prepare_free_action(self.s,draft)
        event.update(free_action=True,free_action_version=2);event['choices']=event['choices'][:1]
        changed=copy.deepcopy(event);changed['opponent']['name']='교체한 상대'
        with self.assertRaisesRegex(ValueError,'유형·상대'):self.e.publish_event(state,changed)
        published=self.e.publish_event(state,event)
        self.assertEqual(published['events'][event['id']]['opponent_bonus'],state['event_drafts'][0]['free_action_origin']['opponent_bonus'])
        with patch.object(self.e,'roll',return_value=10):out=self.e.resolve_event(published,event['id'],1)
        self.assertEqual(out['results'][-1]['opponent_name'],event['opponent']['name'])

    def test_v2_foreign_opposition_allows_one_declared_negotiation(self):
        self.prepare_v2()
        event=fixture.event_payload(self.s,self.s['schedule'][0])
        event['opponent'].update(country='일본',bonus_text='일본 국정 보정');event['opponent'].pop('faction',None)
        event['opponent']['basis']['country']='일본'
        for c in event['choices']:
            c['effect_review']=self.event['choices'][0]['effect_review']
            c['foreign_action']='협상'
        draft=copy.deepcopy(event);draft['choices']=[]
        state=self.e.prepare_free_action(self.s,draft)
        event.update(free_action=True,free_action_version=2);event['choices']=event['choices'][:1]
        published=self.e.publish_event(state,event)
        with patch.object(self.e,'roll',return_value=10):out=self.e.resolve_event(published,event['id'],1)
        self.assertEqual(len(out['results'][-1]['opponents']),1)

    def test_explicit_disposition_excludes_only_special_slot_from_close_count(self):
        state=self.prepare_v2()
        out=self.e.defer_free_action(state,{'id':self.event['id'],'action':'cancel','player_text':'특별사건 취소'})
        out['schedule'] += [{'id':'ordinary-'+str(i),'kind':'regional' if i<3 else 'central'} for i in range(4)]
        self.assertEqual(self.e.SPECIAL.expected_slots(out),4)

    def test_explicit_project_overdraft_is_scoped_and_failure_spends_nothing(self):
        choice=fixture.event_payload(self.s,self.s['schedule'][0],project=True,cost=4)['choices'][0]
        choice['effect_review']=self.event['choices'][0]['effect_review']
        self.event.update(free_action=True,choices=[choice],difficulty='보통')
        self.s['cash']=0;published=self.publish()
        with patch.object(self.e,'roll',side_effect=AssertionError('must not roll')):
            with self.assertRaises(ValueError):self.e.resolve_event(published,self.event['id'],1)
        authorized=self.e.authorize_project_overdraft(published,{'event_id':self.event['id'],'choice':1,'cost_limit':4,'player_text':'이번 장기사업비 4 적자 허용'})
        with patch.object(self.e,'roll',return_value=10):out=self.e.resolve_event(authorized,self.event['id'],1)
        self.assertLess(out['cash'],0);self.assertEqual(out['cash'],out['authorized_cash_floor'])
        self.assertEqual(len(out['projects']),1)
        with patch.object(self.e,'roll',side_effect=AssertionError('must not roll')):
            with self.assertRaises(ValueError):self.e.resolve_event(authorized,self.event['id'],1,extra_budget=1)
        limited=self.e.authorize_project_overdraft(published,{'event_id':self.event['id'],'choice':1,'cost_limit':1,'player_text':'한도1만'})
        with patch.object(self.e,'roll',side_effect=AssertionError('must not roll')):
            with self.assertRaises(ValueError):self.e.resolve_event(limited,self.event['id'],1)
        with patch.object(self.e,'roll',return_value=1):failed=self.e.resolve_event(authorized,self.event['id'],1)
        self.assertEqual(failed['cash'],0);self.assertEqual(failed['projects'],{})

    def test_untyped_empty_draft_migration_preserves_original(self):
        slot=self.s['schedule'][0];slot['kind']='special'
        prior={'id':self.event['id'],'slot_id':slot['id'],'quarter':self.s['quarter_index'],'choices':[],'status':'awaiting_player_free_action','title':'기존 초안'}
        self.s['event_drafts']=[prior]
        draft=copy.deepcopy(self.event);draft.update(choices=[],replace_untyped_draft=True,migration_player_text='새 규정대로 기존 미확정 초안 판정 요청')
        out=self.e.prepare_free_action(self.s,draft)
        self.assertEqual(out['free_action_migrations'][0]['previous'],prior)
        self.assertEqual(out['event_drafts'][0]['free_action_version'],2)
        self.s['event_drafts'][0]['choices']=[{'number':1}]
        with self.assertRaisesRegex(ValueError,'선택지 없는'):self.e.prepare_free_action(self.s,draft)

if __name__=='__main__':unittest.main()
