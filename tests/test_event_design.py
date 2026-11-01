import copy
import unittest
import test_event_drafts as drafts


class EventDesignTests(unittest.TestCase):
    def setUp(self):
        f=drafts.EventDrafts();f.setUp();f.s['schedule'][0]['drawn_type']='policy_competition'
        self.e=f.api;self.s=f.g.draw_responses(f.frozen(),{'slot_id':f.sid},f.api)
        self.slot=self.s['schedule'][0];self.d=f.m.build(self.s,f.sid,self.e)
        self.check=self.e.dependency('사건설계검수').check
        event=self.d['payload'];event['type_reason']='기존 업무의 수행 방법 비교'
        for c in event['choices']:
            c.update(mode='immediate',cash_cost=0,reward_kind='무료즉시')
            c['basis']['fields']=['행정','민심']
            c['response']={'action':'기존 담당자의 인계 순서를 조정한다','burden':'협의 시간','observable_result':'인수 순서 합의'}
            c['effect_review'].update(primary='growth',direct_result='해당 업무 기반 개선',reason='반복 가능한 작업 개선',nonduplication='별도 현금 보상 없음')
            if not c['growth_targets']:
                score=self.slot['core_target'];local=score in self.e.dependency('사건생성절차').OPPORTUNITY['local_scores']
                c['growth_targets']=[{'country':'조선','scope':'node' if local else 'central','node_id':self.slot['node_id'] if local else None,'score':score,'reason':'작업 개선의 직접 성과'}]
            for t in c['growth_targets']:t['reason']='작업 개선의 직접 성과'
            if 'requirement' in c:c['requirement']={'difficulty':'보통','reason':'기존 업무 조정'}

    def test_partial_design_passes_without_dialogue_or_tables_and_is_pure(self):
        before=copy.deepcopy(self.s);draft=copy.deepcopy(self.d)
        result=self.check(self.s,self.d,self.e)
        self.assertEqual(result['errors'],[])
        self.assertTrue(result['valid']);self.assertFalse(result['state_changed'])
        self.assertEqual(self.s,before);self.assertEqual(self.d,draft)
        self.assertIsNone(self.d['payload']['choices'][0]['speech'])
        self.assertIn('not_checked',result)
        with self.assertRaises(ValueError):self.e.dependency('사건입력틀').unwrap(self.s,self.d,'publish',self.e)

    def test_multiple_errors_are_reported_together(self):
        c=self.d['payload']['choices'][0]
        c['response']['action']=None;c['cash_cost']=-1
        self.d['payload']['choices'][1]['effect_review']['primary']='unsupported'
        result=self.check(self.s,self.d,self.e);paths={x['path'] for x in result['errors']}
        self.assertFalse(result['valid'])
        self.assertTrue({'choices[0].response','choices[0].cost_project','choices[1].effect_review'}<=paths)

    def test_frozen_draw_changes_are_rejected_without_redraw(self):
        before=copy.deepcopy(self.s)
        self.d['payload']['situation']['problem']='고정 상황 변경'
        result=self.check(self.s,self.d,self.e)
        self.assertTrue(any(x['path']=='frozen_context' for x in result['errors']))
        self.assertEqual(before,self.s)

    def test_facility_mode_failure_is_detected_before_writing(self):
        self.d['payload']['choices'][0]['effect_review']['primary']='facility'
        result=self.check(self.s,self.d,self.e)
        self.assertTrue(any(x['path']=='choices[0].effect_review' and '구축형' in x['message'] for x in result['errors']))

    def test_project_cost_and_duration_and_deficit_are_checked(self):
        c=self.d['payload']['choices'][1]
        c.update(mode='project',cash_cost=3,reward_kind='유료즉시',project_spec={'project_type':'construction','cash':{'min':3,'base':3,'max':3},'duration':{'min':1,'base':0,'max':4}})
        result=self.check(self.s,self.d,self.e)
        self.assertTrue(any(x['path']=='choices[1].cost_project' for x in result['errors']))
        c['project_spec']['duration']['base']=2;self.s['cash']=-1
        result=self.check(self.s,self.d,self.e)
        self.assertTrue(any(x['path']=='choices[1].cost_project' and '음수' in x['message'] for x in result['errors']))

    def test_missing_slot_and_draft_guidance(self):
        self.assertEqual(self.d['context']['design_review']['command'],'check-event-design')
        self.d['payload']['slot_id']='missing'
        self.assertFalse(self.check(self.s,self.d,self.e)['valid'])

    def test_invalid_basis_and_non_growth_mixed_reward_fail_early(self):
        c=self.d['payload']['choices'][1];c['basis']['fields']=['행정','행정']
        c['effect_review'].update(primary='cash',cash_source='기존 미계상 재원',cash_not_already_counted=True)
        result=self.check(self.s,self.d,self.e)
        paths={x['path'] for x in result['errors']}
        self.assertIn('choices[1].basis',paths)
        self.assertIn('choices[1].effect_review',paths)

    def test_cli_returns_all_errors_without_writing_state_or_views(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state.json';draft=root/'draft.json'
            state.write_text(json.dumps(self.s,ensure_ascii=False,default=str))
            draft.write_text(json.dumps(self.d,ensure_ascii=False,default=str));before=state.read_bytes()
            command=[sys.executable,str(self.e.ROOT/'표준운영.py'),'--state',str(state),'check-event-design','--input',str(draft)]
            result=subprocess.run(command,text=True,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr);self.assertTrue(json.loads(result.stdout)['valid'])
            self.d['payload']['choices'][0]['cash_cost']=-1
            self.d['payload']['choices'][1]['response']['action']=None
            draft.write_text(json.dumps(self.d,ensure_ascii=False,default=str))
            result=subprocess.run(command,text=True,capture_output=True)
            self.assertEqual(result.returncode,1,result.stderr);self.assertGreaterEqual(len(json.loads(result.stdout)['errors']),2)
            self.assertEqual(state.read_bytes(),before)
            self.assertFalse((root/'점수표.md').exists());self.assertFalse((root/'출력검수.json').exists())
