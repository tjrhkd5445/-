import copy
import unittest
import test_generation_stages as fixture
from test_generation_stages import e, api, w

class BatchStages(unittest.TestCase):
    def setUp(self):
        self.helper=fixture.GenerationStages()
        self.state=self.helper.planned()
        self.module=e.dependency('단계일괄처리')
    def run_batch(self,s,command,items):
        return self.module.run(s,{'command':command,'expected_revision':s['revision'],'items':items},api)
    def freezes(self,s):
        situation={'problem':'담당자들이 업무 개선을 요청하였사옵니다.','context_basis':'기존 업무','fact_status':'시험 상황','stakes':'업무 지연','stakeholders':[{'actor':'현장 담당자','interest':'운영','demand':'책임 구분','action':'협의 요청'}]}
        return [{'slot_id':x['id'],'reporter_id':next(iter(s['people'])),'situation':copy.deepcopy(situation)} for x in s['schedule']]
    def ready(self):
        s=self.run_batch(self.state,'freeze-situation',self.freezes(self.state))
        return self.run_batch(s,'draw-response-fields',[{'slot_id':x['id']} for x in s['schedule']])
    def test_freeze_and_draw_match_sequential_exactly(self):
        before=copy.deepcopy(self.state);items=self.freezes(self.state)
        sequential=self.state
        for item in items:sequential=w.freeze(sequential,item,api)
        batch=self.run_batch(self.state,'freeze-situation',items)
        self.assertEqual(batch,sequential);self.assertEqual(self.state,before)
        items=[{'slot_id':x['id']} for x in batch['schedule']]
        for item in items:sequential=w.draw_responses(sequential,item,api)
        self.assertEqual(self.run_batch(batch,'draw-response-fields',items),sequential)
    def test_publish_matches_sequential(self):
        s=self.ready();items=[]
        for slot in s['schedule']:
            view=copy.deepcopy(s);view['schedule']=[slot]+[x for x in s['schedule'] if x['id']!=slot['id']]
            items.append(self.helper.payload(view))
        sequential=s
        for item in items:sequential=e.publish_event(sequential,item)
        self.assertEqual(self.run_batch(s,'publish',items),sequential)
        bad=copy.deepcopy(items);bad[-1]['speech']='고정 원문 변경'
        before=copy.deepcopy(s)
        with self.assertRaisesRegex(ValueError,'전체 저장 안 함'):self.run_batch(s,'publish',bad)
        self.assertEqual(s,before)
    def test_failure_is_atomic_and_stage_order_enforced(self):
        before=copy.deepcopy(self.state)
        with self.assertRaisesRegex(ValueError,'항목 1'):self.run_batch(self.state,'draw-response-fields',[{'slot_id':self.state['schedule'][0]['id']}])
        items=self.freezes(self.state);items[-1]['situation']['problem']=''
        with self.assertRaises(ValueError):self.run_batch(self.state,'freeze-situation',items)
        self.assertEqual(self.state,before)
    def test_duplicates_revision_empty_and_unsupported_rejected(self):
        item=self.freezes(self.state)[0]
        for command,items,revision in [('freeze-situation',[item,item],self.state['revision']),('resolve',[item],self.state['revision']),('freeze-situation',[],self.state['revision']),('freeze-situation',[item],-1)]:
            with self.assertRaises(ValueError):self.module.run(self.state,{'command':command,'items':items,'expected_revision':revision},api)
    def test_replay_does_not_redraw(self):
        s=self.ready();before=copy.deepcopy(s)
        with self.assertRaises(ValueError):self.run_batch(s,'draw-response-fields',[{'slot_id':s['schedule'][0]['id']}])
        self.assertEqual(s,before)

    def test_cli_failure_leaves_file_unchanged(self):
        import json, subprocess, sys, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            state_path=Path(tmp)/'state.json';input_path=Path(tmp)/'batch.json'
            state_path.write_text(json.dumps(self.state,default=str));before=state_path.read_bytes()
            items=self.freezes(self.state);items[-1]['situation']['problem']=''
            input_path.write_text(json.dumps({'command':'freeze-situation','expected_revision':self.state['revision'],'items':items}))
            proc=subprocess.run([sys.executable,str(e.ROOT/'표준운영.py'),'--state',str(state_path),'batch-stage','--input',str(input_path)],capture_output=True,text=True)
            self.assertNotEqual(proc.returncode,0);self.assertIn('전체 저장 안 함',proc.stderr)
            self.assertEqual(state_path.read_bytes(),before)
