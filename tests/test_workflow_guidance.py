"""턴 시작 안내·잘못된 입력의 복구·단계별 입력틀을 실제 원장 없이 검증한다."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_workflow_runner import w


e=w.engine


class WorkflowGuidanceTests(unittest.TestCase):
    def state(self):
        state=e.dependency('인물분야').activate(e.fresh_state('workflow-guidance'),{'player_text':'격리 검증'},w.api(e))
        return e.begin_quarter(state)

    def planned(self):
        state=self.state()
        return e.plan_quarter(state,[dict(history_id=row['id'],eligible=False,reason='격리 검증에서 역사 편성 제외') for row in e.history_candidates(state)])

    def file(self,folder,state):
        path=Path(folder)/'state.json';path.write_text(json.dumps(state,default=str));return path

    def test_context_gives_current_keys_and_next_commands_without_changing_state(self):
        state=self.planned()
        with tempfile.TemporaryDirectory() as tmp:
            path=self.file(tmp,state);before=path.read_bytes()
            out=w.execute(path,'context',{})
            actions=out['next_actions'];self.assertEqual(len(actions),4)
            for action in actions:
                self.assertEqual(action['command'],'draw-core-opportunity')
                template=out['input_templates'][action['template_ref']]
                self.assertIn('political_coordination',template['input']['reviews'])
                self.assertNotIn('political_influence',template['input']['reviews'])
                self.assertTrue(all(row['eligible'] is None for row in template['input']['reviews'].values()))
            self.assertEqual(out['request_template']['expected_revision'],state['revision'])
            self.assertEqual(path.read_bytes(),before)
            self.assertFalse(path.with_suffix('.json.lock').exists())

    def test_legacy_slot_gets_legacy_effect_keys(self):
        state=self.planned();slot=state['schedule'][0];slot.pop('political_coordination_version')
        template=e.dependency('실행안내').effect_template(slot,w.api(e))
        self.assertIn('political_influence',template['input']['reviews'])
        self.assertNotIn('political_coordination',template['input']['reviews'])

    def test_all_wrong_effect_keys_are_reported_before_drawing(self):
        state=self.planned();steps=[]
        for slot in state['schedule'][:2]:
            reviews=e.dependency('실행안내').effect_template(slot,w.api(e))['input']['reviews']
            reviews['political_influence']=reviews.pop('political_coordination')
            steps.append(dict(command='draw-core-opportunity',input=dict(slot_id=slot['id'],reviews=reviews)))
        request=dict(id='wrong-effects',expected_revision=state['revision'],steps=steps)
        with tempfile.TemporaryDirectory() as tmp:
            path=self.file(tmp,state);before=path.read_bytes()
            check=w.execute(path,'preflight',request)
            self.assertFalse(check['valid']);self.assertEqual(len(check['errors']),2)
            with self.assertRaises(w.WorkflowInputError) as exc:w.execute(path,'prepare',request)
            self.assertEqual(len(exc.exception.errors),2)
            self.assertEqual(exc.exception.errors[0]['missing_keys'],['political_coordination'])
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(e.read_state(path)['draws'],state['draws'])

    def test_history_review_is_shown_and_omission_does_not_call_plan(self):
        state=self.state();candidate=dict(id='history-test',title='검증 후보')
        with tempfile.TemporaryDirectory() as tmp,patch.object(e,'history_candidates',return_value=[candidate]):
            path=self.file(tmp,state);before=path.read_bytes()
            out=w.execute(path,'context',{})
            self.assertEqual(out['next_actions'][0]['command'],'plan')
            self.assertEqual(out['input_templates']['history_review']['input'],[dict(history_id='history-test',eligible=None,reason=None)])
            request=dict(id='missing-history',expected_revision=state['revision'],steps=[dict(command='plan',input=[])])
            with patch.object(e,'plan_quarter',side_effect=AssertionError('plan must not run')):
                with self.assertRaises(w.WorkflowInputError) as exc:w.execute(path,'prepare',request)
            self.assertEqual(exc.exception.errors[0]['history_candidates'],[candidate])
            self.assertEqual(path.read_bytes(),before)

    def test_premature_explicit_drafts_return_next_action_without_rolling_back_begin(self):
        state=e.dependency('인물분야').activate(e.fresh_state('draft-stage'),{'player_text':'격리 검증'},w.api(e))
        state['schedule']=[]
        with tempfile.TemporaryDirectory() as tmp:
            path=self.file(tmp,state)
            out=w.execute(path,'prepare',dict(id='begin-guided',expected_revision=state['revision'],steps=[dict(command='begin')]))
            self.assertEqual(out['next_actions'][0]['command'],'plan')
            current=e.read_state(path);current=e.plan_quarter(current,[dict(history_id=x['id'],eligible=False,reason='격리 검증') for x in e.history_candidates(current)])
            slot=current['schedule'][0];slot['generation_stage']='awaiting_diplomacy'
            before=copy.deepcopy(current)
            packet={};w.attach_drafts(packet,current,[slot['id']],e)
            self.assertNotIn('drafts',packet)
            self.assertEqual(packet['deferred_drafts'][0]['generation_stage'],'awaiting_diplomacy')
            action=e.dependency('실행안내').next_steps(current,w.api(e))['next_actions'][0]
            self.assertEqual(action['command'],'draw-diplomatic-event')
            self.assertEqual(current,before)

    def test_explicit_mixed_stage_drafts_save_once_and_replay_without_redrawing(self):
        state=self.planned();waiting=state['schedule'][0]
        waiting['generation_stage']='awaiting_diplomacy'
        slot=state['schedule'][1]
        body=e.dependency('실행안내').effect_template(slot,w.api(e))['input']
        body['slot_id']=slot['id']
        for row in body['reviews'].values():
            row.update(eligible=True,reason='격리 검증의 실제 후보 유지')
            if 'target' in row:row['target']='공동 업무의 실제 대상'
        request=dict(id='mixed-stages',expected_revision=state['revision'],
                     steps=[dict(command='draw-core-opportunity',input=body)],
                     draft_slots=[row['id'] for row in state['schedule']])
        with tempfile.TemporaryDirectory() as tmp:
            path=self.file(tmp,state)
            out=w.execute(path,'prepare',request)
            self.assertIn(waiting['id'],[row['slot_id'] for row in out['deferred_drafts']])
            saved=e.read_state(path)
            self.assertIsNotNone(saved['schedule'][1]['core_effect'])
            self.assertEqual(out['receipt']['revision'],saved['revision'])
            before=path.read_bytes();allocations=copy.deepcopy(saved['choice_field_allocations'])
            replay=w.execute(path,'prepare',request)
            self.assertTrue(replay['receipt']['replayed'])
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(e.read_state(path)['choice_field_allocations'],allocations)

    def test_opponent_mechanical_links_are_filled_but_judgments_preserved(self):
        state=self.planned();slot=state['schedule'][0]
        registry=e.dependency('인물분야');fields=registry.pool(state,slot['kind'])[:3]
        slot.update(generation_stage='awaiting_responses',drawn_type='actual_opposition',
                    field_ids=fields,primary_field_id=fields[0],reporter_id=registry.FIELDS[fields[0]]['person_id'],
                    core_effect='growth',core_target='행정',concept_review={})
        slot.pop('field_linkage_version',None)
        situation=dict(problem='업무 인계 지연',context_basis='격리 검증',fact_status='가상 상황',stakes='인계 책임',
                       stakeholders=[dict(actor='인계 책임자',interest='책임 범위',demand='책임 구분',action='인계 보류')])
        slot.update(e.dependency('사건유형검수').prepare_situation(situation))
        requirement=dict(difficulty='보통',reason='기존 인계 책임 조정')
        judgment=dict(actual_obstacle='인계 보류',required_change='책임 범위 합의',
                      adjacent_comparison='단순 전달보다 협의가 필요함',self_strength_excluded=True)
        payload=dict(slot_id=slot['id'],opponent=dict(action='인계 보류',requirement=requirement,
                    difficulty_review=dict(judgment,requirement=None,situation_hash=None,action_text=None)))
        before=copy.deepcopy(payload)
        assembled=w.assembled(state,'publish',payload)
        review=assembled['opponent']['difficulty_review']
        self.assertEqual(review['situation_hash'],slot['situation_hash'])
        self.assertEqual(review['action_text'],'인계 보류')
        self.assertEqual(review['requirement'],requirement)
        self.assertEqual({key:review[key] for key in judgment},judgment)
        self.assertEqual(payload,before)

    def test_opponent_missing_reviews_are_collected_and_meaning_is_not_filled(self):
        state=self.planned();items=[]
        for slot in state['schedule'][:2]:
            self.assertEqual(slot['difficulty_review_version'],1)
            items.append(dict(slot_id=slot['id'],design=dict(opponent=dict(requirement=dict(difficulty='보통',reason='실제 저지')))))
        request=dict(expected_revision=state['revision'],items=items)
        with tempfile.TemporaryDirectory() as tmp:
            path=self.file(tmp,state);before=path.read_bytes()
            out=w.execute(path,'preflight',request)
            self.assertFalse(out['valid']);self.assertEqual(len(out['errors']),2)
            self.assertIsNone(out['errors'][0]['template']['actual_obstacle'])
            self.assertIn('items[1].design.opponent',out['errors'][1]['path'])
            self.assertEqual(path.read_bytes(),before)
            self.assertFalse(path.with_suffix('.json.lock').exists())

    def test_cli_validation_returns_json_without_traceback_or_state_changes(self):
        state=self.planned()
        slot=state['schedule'][0]
        with tempfile.TemporaryDirectory() as tmp:
            path=self.file(tmp,state);before=path.read_bytes();request=Path(tmp)/'input.json'
            request.write_text(json.dumps(dict(id='cli-bad-key',expected_revision=state['revision'],steps=[dict(command='draw-core-opportunity',input=dict(slot_id=slot['id'],reviews={}))])))
            proc=subprocess.run([sys.executable,str(e.ROOT/'통합실행기.py'),'prepare','--state',str(path),'--input',str(request)],capture_output=True,text=True)
            self.assertEqual(proc.returncode,1);self.assertEqual(proc.stderr,'')
            out=json.loads(proc.stdout);self.assertEqual(out['error'],'workflow_input')
            self.assertFalse(out['state_changed']);self.assertIn('template',out['errors'][0])
            self.assertEqual(path.read_bytes(),before)


if __name__=='__main__':unittest.main()
