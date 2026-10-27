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
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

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
        for value in ('공개 상대','자료 인계 거부','국정 +8','착수 저지','공개 상대와 D10 대항'):
            self.assertIn(value,text)

if __name__=='__main__':unittest.main()
