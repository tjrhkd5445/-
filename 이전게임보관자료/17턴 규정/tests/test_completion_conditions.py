"""장기사업은 확인표 없이 착수와 만기 판정으로 처리한다."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_standard_runtime import e, r, open_planned, event_payload

class CompletionConditions(unittest.TestCase):
    def project(self,kind='objective',legacy=False,agreed=False):
        s=open_planned(e.fresh_state('simple-completion'));s['cash']=50
        event=event_payload(s,s['schedule'][0],project=True,cost=2)
        spec=event['choices'][0]['project_spec'];spec['project_type']=kind
        spec.pop('completion_condition',None)
        if legacy:
            spec.update(completion_condition='과거 조건',scope_confirmation_required=True,
                        completion_checklist={'version':1,'items':[{'id':'old','condition':'과거 확인','evidence_expected':'기록'}]})
        if agreed:
            event.update(type='project_start',agreed_project=True,start_dc=11,difficulty='보통')
            event.pop('opponent');event['choices']=event['choices'][:1]
        s=e.publish_event(s,event)
        with patch.object(e,'roll',return_value=20 if agreed else 10):s=e.resolve_event(s,event['id'],1)
        ident=next(iter(s['projects']));s['projects'][ident]['due']=s['quarter_index']
        return s,ident,event

    def test_no_checklist_is_initialized_on_either_start_route(self):
        for agreed in (False,True):
            s,ident,_=self.project(legacy=True,agreed=agreed)
            self.assertNotIn('completion_observations',s['projects'][ident])
            self.assertNotIn('completion_checklist',s['projects'][ident])

    def test_both_types_complete_without_condition_input(self):
        for kind in ('construction','objective'):
            s,ident,_=self.project(kind)
            with patch.object(e,'roll',return_value=1):out=e.complete_project(s,ident)
            self.assertEqual(out['projects'][ident]['status'],'completed')
            self.assertNotIn('condition_met',out['results'][-1])
            self.assertNotIn('completion_conditions',out['results'][-1])
            self.assertIn('완료판정',r.result_block(out['results'][-1],out))

    def test_legacy_unknown_and_unmet_checks_do_not_block_or_change_roll(self):
        for kind in ('construction','objective'):
            for status in ('unverified','unmet'):
                s,ident,_=self.project(kind,legacy=True)
                s['projects'][ident]['completion_observations']={'old':{'status':status}}
                before=copy.deepcopy(s)
                with patch.object(e,'roll',return_value=1):
                    out=e.complete_project(s,ident,condition_met=False,reason='과거 호출')
                self.assertEqual(out['projects'][ident]['status'],'completed')
                self.assertEqual(s,before)

    def test_failure_keeps_type_specific_behavior(self):
        for kind in ('construction','objective'):
            s,ident,_=self.project(kind);s['projects'][ident]['completion_dc']=10
            with patch.object(e,'roll',return_value=9):out=e.complete_project(s,ident)
            self.assertEqual(out['projects'][ident]['status'],'delayed' if kind=='construction' else 'failed')
            if kind=='construction':self.assertEqual(out['projects'][ident]['auto_complete_quarter'],s['quarter_index']+1)

    def test_both_types_hide_legacy_conditions_in_public_output(self):
        for kind in ('construction','objective'):
            s,ident,event=self.project(kind,legacy=True)
            body=r.event_block(s,s['events'][event['id']])
            self.assertNotIn('완료조건',body)
            self.assertNotIn('완료 확인',body)
            self.assertNotIn('과거 조건',body)

    def test_early_and_repeat_completion_still_rejected(self):
        s,ident,_=self.project();s['projects'][ident]['due']+=1
        with self.assertRaises(ValueError):e.complete_project(s,ident)
        s['projects'][ident]['due']-=1
        with patch.object(e,'roll',return_value=1):out=e.complete_project(s,ident)
        with self.assertRaises(ValueError):e.complete_project(out,ident)

    def test_cli_complete_needs_no_input_file(self):
        s,ident,_=self.project()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';path.write_text(json.dumps(s,default=str))
            result=subprocess.run([sys.executable,str(e.ROOT/'표준운영.py'),'--state',str(path),'complete','--project',ident,'--defer-output'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertNotEqual(json.loads(path.read_text())['projects'][ident]['status'],'active')
