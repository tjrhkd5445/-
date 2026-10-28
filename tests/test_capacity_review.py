import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from test_standard_runtime import e, open_planned, event_payload

class CapacityReview(unittest.TestCase):
    def setUp(self):
        self.s=open_planned(e.fresh_state('capacity-review'))
        self.event=event_payload(self.s,self.s['schedule'][0])
        self.choice=self.event['choices'][0]
        self.choice['component_spec']['field_id']=self.event['field_ids'][0]
        self.source=self.choice['component_spec']['field_id']
        self.fid=next(fid for fid in e.LINKS.ALL_FIELDS if fid!=self.source and fid<100)
        self.api=SimpleNamespace(**vars(e));self.m=e.dependency('역량요청검토')
        self.payload={'player_text':'협의 역량으로 일정 협의. 교육 역량으로 설명.', 'events':[self.event], 'items':[self.item()]}
    def item(self,**changes):
        row={'event_id':self.event['id'],'choice':1,'field_id':self.fid,'quote':'협의 역량으로 일정 협의.','action':'일정 협의','decision':'apply','reason':'선택안의 일정 조정과 관련'}
        return dict(row,**changes)
    def draft(self,p=None,s=None):return self.m.review(self.s if s is None else s,self.payload if p is None else p,self.api)
    def check(self,d,s=None):return self.m.review(self.s if s is None else s,d,self.api,final=True)
    def test_skeleton_pending_and_does_not_guess(self):
        d=self.draft({'player_text':'황 1 협의로 설명'})
        self.assertFalse(d['ready']);self.assertIsNone(d['items'][0]['field_id']);self.assertEqual(d['items'][0]['decision'],'pending')
        with self.assertRaisesRegex(ValueError,'검토 미완료'):self.check(d)
    def test_export_matches_existing_manual_bonus(self):
        before=copy.deepcopy(self.s);original=copy.deepcopy(self.payload)
        d=self.check(self.draft());x=d['exports'][0]
        auto=e.request_modifier(self.s,x['request']);b=copy.deepcopy(self.choice['basis']);b['policy_id']=self.choice['policy_id'];b['capacity_reviews']=[x['capacity_review']]
        actual=e.basis(auto,b,self.event['field_ids'],experience_field_ids=[self.source])
        manual=e.request_modifier(self.s,{'id':'manual','policy_id':self.choice['policy_id'],'country':'조선','field_id':self.fid,'player_text':self.payload['player_text']})
        b['capacity_reviews'][0]['request_id']='manual'
        self.assertEqual(actual,e.basis(manual,b,self.event['field_ids'],experience_field_ids=[self.source]))
        self.assertEqual(self.s,before);self.assertEqual(self.payload,original)
    def test_duplicate_actions_preserved_one_export(self):
        p=copy.deepcopy(self.payload);p['items'].append(self.item(quote='교육 역량으로 설명.',action='설명'))
        d=self.check(self.draft(p));self.assertEqual(len(d['exports']),1);self.assertEqual(d['rows'][1]['duplicate_of'],1)
        self.assertEqual(len(d['exports'][0]['request']['evidence']),2)
    def test_conflicting_duplicates_block(self):
        p=copy.deepcopy(self.payload);p['items'].append(self.item(decision='exclude'))
        with self.assertRaisesRegex(ValueError,'판단 충돌'):self.check(self.draft(p))
    def test_source_duplicate_not_added_twice(self):
        p=copy.deepcopy(self.payload);p['items'][0]['field_id']=self.source
        d=self.check(self.draft(p));x=d['exports'][0];self.assertTrue(x['source_duplicate'])
        s=e.request_modifier(self.s,x['request']);b=copy.deepcopy(self.choice['basis']);b['policy_id']=self.choice['policy_id']
        baseline=e.basis(s,b,self.event['field_ids'],experience_field_ids=[self.source]);b['capacity_reviews']=[x['capacity_review']]
        self.assertEqual(baseline,e.basis(s,b,self.event['field_ids'],experience_field_ids=[self.source]))
    def test_invalid_quote_target_field_and_missing_reason_block(self):
        for changes in [{'quote':'원문에 없는 문장'},{'event_id':'없음'},{'choice':99},{'field_id':9999},{'reason':None},{'decision':'pending'},{'decision':True}]:
            p=copy.deepcopy(self.payload);p['items'][0].update(changes)
            with self.subTest(changes=changes):
                d=self.draft(p);self.assertFalse(d['ready'])
                with self.assertRaises(ValueError):self.check(d)
    def test_revision_and_version_changes_block(self):
        for key in ('review_version','expected_revision'):
            d=self.draft();d[key]=-1
            with self.assertRaises(ValueError):self.check(d)
    def test_exclusion_reason_connected_to_original(self):
        p=copy.deepcopy(self.payload);p['items'][0].update(decision='exclude',reason='행동과 관련 없음')
        x=self.check(self.draft(p))['exports'][0];self.assertFalse(x['capacity_review']['applies'])
        self.assertEqual(x['request']['player_text'],p['player_text']);self.assertEqual(x['request']['evidence'][0]['reason'],'행동과 관련 없음')
    def test_registered_request_reused_conflicts_rejected(self):
        d=self.draft();x=self.check(d)['exports'][0];s=e.request_modifier(self.s,x['request'])
        d=self.draft(s=s);self.assertTrue(self.check(d,s)['exports'][0]['request_registered'])
        d['items'][0]['reason']='다른 사유'
        with self.assertRaisesRegex(ValueError,'저장된 요청과 충돌'):self.check(d,s)
    def test_published_target_requires_revalidation_and_cannot_bypass_gate(self):
        s=copy.deepcopy(self.s);s['events'][self.event['id']]=dict(copy.deepcopy(self.event),status='published',quarter=s['quarter_index'])
        x=self.check(self.draft(s=s),s)['exports'][0];self.assertTrue(x['requires_revalidation'])
        with self.assertRaisesRegex(ValueError,'별도 재검수'):e.request_modifier(s,x['request'])
        s['events'][self.event['id']]['status']='resolved'
        self.assertFalse(self.draft(s=s)['ready'])
    def test_existing_review_not_overwritten(self):
        p=copy.deepcopy(self.payload);p['events'][0]['choices'][0]['basis']['capacity_reviews']=[{'field_id':self.fid,'request_id':'other','applies':True,'reason':'기존'}]
        with self.assertRaisesRegex(ValueError,'수동 병합'):self.check(self.draft(p))
    def test_cli_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/'state.json';payload=Path(tmp)/'input.json'
            state.write_text(json.dumps(self.s,default=str));payload.write_text(json.dumps(self.payload,default=str));before=state.read_bytes()
            for command in ('draft-capacity-review','check-capacity-review'):
                proc=subprocess.run([sys.executable,str(e.ROOT/'표준운영.py'),'--state',str(state),command,'--input',str(payload)],capture_output=True,text=True)
                self.assertEqual(proc.returncode,0,proc.stderr);view=json.loads(proc.stdout);self.assertFalse(view['state_changed'])
                payload.write_text(json.dumps(view,default=str))
            self.assertEqual(state.read_bytes(),before);self.assertFalse((Path(tmp)/'점수표.md').exists())

    def test_current_43_fields_and_identical_output(self):
        s=e.dependency('인물분야').activate(self.s,{'player_text':'43분야 검증'},self.api)
        p=copy.deepcopy(self.payload)
        p['events'][0]['field_ids']=[101,118,106]
        p['events'][0]['choices'][0]['component_spec']['field_id']=101
        p['items'][0]['field_id']=118
        a=self.draft(p,s);b=self.draft(p,s);self.assertEqual(a,b)
        x=self.check(a,s)['exports'][0]
        registered=e.request_modifier(s,x['request']);basis=copy.deepcopy(self.choice['basis']);basis['policy_id']=self.choice['policy_id'];basis['capacity_reviews']=[x['capacity_review']]
        actual=e.basis(registered,basis,[101,118,106],experience_field_ids=[101])
        self.assertIn(118,actual['applied_capacity_field_ids'])
