import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from test_standard_runtime import e, r, open_planned, event_payload

CHECKLIST={'version':1,'items':[{'id':'practice','condition':'교습·실습을 실제 수행','evidence_expected':'교육 수행 기록'},{'id':'evaluation','condition':'실제 수행평가 실시','evidence_expected':'평가 결과'}]}

class CompletionConditions(unittest.TestCase):
    def setUp(self):self.api=SimpleNamespace(**vars(e));self.m=e.dependency('완료조건')
    def project(self,agreed=False,structured=True):
        s=open_planned(e.fresh_state('field-only-completion'));s['cash']=50
        event=event_payload(s,s['schedule'][0],project=True,cost=2)
        if structured:event['choices'][0]['project_spec']['completion_checklist']=copy.deepcopy(CHECKLIST)
        if agreed:
            event.update(type='project_start',agreed_project=True,start_dc=11,difficulty='보통')
            event.pop('opponent');event['choices']=event['choices'][:1]
        s=e.publish_event(s,event)
        with patch.object(e,'roll',return_value=10 if not agreed else 20):s=e.resolve_event(s,event['id'],1)
        ident=next(iter(s['projects']));s['projects'][ident]['due']=s['quarter_index']
        return s,ident
    def record(self,s,ident,status='met',items=None):
        return self.m.record(s,{'project_id':ident,'expected_revision':s['revision'],'items':items or [{'id':x['id'],'status':status,'evidence_refs':['확인기록#'+x['id']],'reason':'근거를 확인'} for x in CHECKLIST['items']]},self.api)
    def test_both_start_routes_preserve_fixed_checklist(self):
        for agreed in (False,True):
            s,ident=self.project(agreed);p=s['projects'][ident]
            self.assertEqual(p['completion_checklist'],CHECKLIST);self.assertTrue(all(x['status']=='unverified' for x in p['completion_observations'].values()))
            self.assertEqual(p['choice']['project_spec']['completion_checklist'],CHECKLIST)
    def test_unknown_blocks_before_roll_even_after_time(self):
        s,ident=self.project();s['quarter_index']+=50;before=copy.deepcopy(s)
        with patch.object(e,'roll',side_effect=AssertionError('미확인 주사위 금지')):
            with self.assertRaisesRegex(ValueError,'미확인'):e.complete_project(s,ident,condition_met=True,reason='기간 경과')
        self.assertEqual(s,before)
    def test_construction_ignores_unverified_and_unmet_conditions(self):
        for status in ('unverified','unmet'):
            s,ident=self.project()
            if status=='unmet':s=self.record(s,ident,'unmet')
            s['projects'][ident]['choice']['project_spec']['project_type']='construction'
            s['projects'][ident]['choice']['project_spec']['scope_confirmation_required']=True
            with patch.object(e,'roll',return_value=1):
                out=e.complete_project(s,ident,condition_met=False,reason='조건 확인 생략')
            self.assertEqual(out['projects'][ident]['status'],'completed')
            self.assertTrue(out['results'][-1]['condition_met'])
    def test_construction_failure_keeps_delay(self):
        s,ident=self.project()
        s['projects'][ident]['choice']['project_spec']['project_type']='construction'
        s['projects'][ident]['completion_dc']=10
        with patch.object(e,'roll',return_value=9):out=e.complete_project(s,ident)
        self.assertEqual(out['projects'][ident]['status'],'delayed')
        self.assertEqual(out['projects'][ident]['auto_complete_quarter'],s['quarter_index']+1)

    def test_records_preserve_bonus_terms_and_history(self):
        s,ident=self.project();before=copy.deepcopy(s['projects'][ident]);draws=copy.deepcopy(s['draws'])
        out=self.record(s,ident);p=out['projects'][ident]
        for key in ('completion_bonus','completion_dc','paid','duration','due','completion_checklist','choice'):self.assertEqual(p[key],before[key])
        self.assertEqual(s['draws'],draws);self.assertEqual(len(p['completion_check_history']),2)
        self.assertFalse(self.m.view(s,ident,self.api)['ready']);self.assertTrue(self.m.view(out,ident,self.api)['ready'])
    def test_met_matches_legacy_completion_and_snapshot_saved(self):
        s,ident=self.project();s=self.record(s,ident)
        legacy=copy.deepcopy(s);p=legacy['projects'][ident]
        p['choice']['project_spec'].pop('completion_checklist')
        for key in ('completion_checklist','completion_checklist_hash','completion_observations','completion_check_history'):p.pop(key)
        a=e.complete_project(s,ident,condition_met=True,reason='실시 기록 확인');b=e.complete_project(legacy,ident,condition_met=True,reason='실시 기록 확인')
        for key in ('die','bonus','dc','margin','final','grade','changes','status'):self.assertEqual(a['results'][-1][key],b['results'][-1][key])
        self.assertEqual(a['results'][-1]['completion_conditions']['checklist'],CHECKLIST)
    def test_unmet_uses_existing_failure_path_and_disagreement_blocks(self):
        s,ident=self.project();s=self.record(s,ident,'unmet')
        with self.assertRaisesRegex(ValueError,'불일치'):e.complete_project(s,ident,condition_met=True,reason='기간')
        out=e.complete_project(s,ident,condition_met=False,reason='미실시');self.assertEqual(out['results'][-1]['grade'],'실패')
    def test_malformed_spec_and_evidence_rejected(self):
        for spec in ({'version':9,'items':CHECKLIST['items']},{'version':1,'items':[]},{'version':1,'items':CHECKLIST['items']*2}):
            with self.assertRaises(ValueError):self.m.validate({'completion_checklist':spec},self.api)
        s,ident=self.project();before=copy.deepcopy(s)
        items=[{'id':'practice','status':'met','evidence_refs':[],'reason':'파일이 있다'}]
        with self.assertRaises(ValueError):self.record(s,ident,items=items)
        self.assertEqual(s,before)
    def test_changed_conditions_and_added_rows_rejected(self):
        s,ident=self.project()
        for key in ('completion_checklist',):
            bad=copy.deepcopy(s);bad['projects'][ident][key]['items'][0]['condition']='임의 변경'
            with self.assertRaises(ValueError):self.m.view(bad,ident,self.api)
        with self.assertRaises(ValueError):self.record(s,ident,items=[{'id':'new','status':'met','evidence_refs':['새 파일'],'reason':'조건 추가'}])
    def test_legacy_projects_remain_compatible_no_auto_migration(self):
        s,ident=self.project(structured=False)
        self.assertFalse(self.m.view(s,ident,self.api)['structured'])
        with self.assertRaisesRegex(ValueError,'소급'):self.record(s,ident)
        self.assertIn(e.complete_project(s,ident,condition_met=True,reason='기존 확인')['projects'][ident]['status'],('completed','failed'))
    def test_public_output_includes_checklist(self):
        s=open_planned(e.fresh_state('conditions-output'));event=event_payload(s,s['schedule'][0],project=True,cost=2)
        event['choices'][0]['project_spec']['completion_checklist']=CHECKLIST;s=e.publish_event(s,event)
        output=r.render_report(s);self.assertIn('교습·실습을 실제 수행',output);self.assertIn('교육 수행 기록',output)
    def test_cli_inspection_does_not_change_state(self):
        s,ident=self.project()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'state.json';path.write_text(json.dumps(s,default=str));before=path.read_bytes()
            proc=subprocess.run([sys.executable,str(e.ROOT/'표준운영.py'),'--state',str(path),'inspect-project-conditions','--project',ident],capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stderr);self.assertFalse(json.loads(proc.stdout)['ready']);self.assertEqual(path.read_bytes(),before)

    def test_cli_record_and_atomic_invalid_update(self):
        s,ident=self.project()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'state.json';payload=Path(tmp)/'record.json'
            path.write_text(json.dumps(s,default=str))
            body={'project_id':ident,'expected_revision':s['revision'],'items':[{'id':'practice','status':'met','evidence_refs':['교육일지#1'],'reason':'실습 수행을 확인'}]}
            payload.write_text(json.dumps(body));cmd=[sys.executable,str(e.ROOT/'표준운영.py'),'--state',str(path),'record-project-conditions','--input',str(payload)]
            proc=subprocess.run(cmd,capture_output=True,text=True);self.assertEqual(proc.returncode,0,proc.stderr)
            result=json.loads(path.read_text());self.assertEqual(result['projects'][ident]['completion_observations']['practice']['status'],'met')
            self.assertEqual(result['draws'],json.loads(json.dumps(s,default=str))['draws'])
            before=path.read_bytes();body['expected_revision']=result['revision']
            body['items'].append({'id':'evaluation','status':'met','evidence_refs':[],'reason':'근거 없음'})
            payload.write_text(json.dumps(body));proc=subprocess.run(cmd,capture_output=True,text=True)
            self.assertNotEqual(proc.returncode,0);self.assertEqual(path.read_bytes(),before)
