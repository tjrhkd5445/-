import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from test_standard_runtime import e, reviews
from isolated_game_fixtures import published

spec = importlib.util.spec_from_file_location('workflow_test', e.ROOT / '통합실행기.py')
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)


class WorkflowRunner(unittest.TestCase):
    def request(self, state, steps, ident='test-operation'):
        return {'id': ident, 'expected_revision': state['revision'], 'steps': steps}

    def test_fixed_opponent_reference_and_difficulty_assembly(self):
        state={'schedule':[{'id':'slot','situation_hash':'fixed',
            'situation':{'stakeholders':[{'actor':'주민 대표','action':'응답 거절'}]}}]}
        body={'slot_id':'slot','opponent':{'actor_ref':'주민 대표',
            'requirement':{'difficulty':'보통','reason':'지역 협의 필요'},
            'difficulty_review':{'requirement':'보통'}}}
        before=copy.deepcopy(body)
        result=w.assembled(state,'prepare-free-action',body)
        self.assertEqual(result['opponent']['name'],'주민 대표')
        self.assertEqual(result['opponent']['action'],'응답 거절')
        self.assertEqual(result['opponent']['difficulty_review']['requirement'],body['opponent']['requirement'])
        self.assertEqual(result['opponent']['difficulty_review']['action_text'],'응답 거절')
        self.assertEqual(body,before)
        conflicting=copy.deepcopy(body)
        conflicting['opponent']['name']='다른 사람'
        with self.assertRaisesRegex(ValueError,'상대 지정과 이름 불일치'):
            w.assembled(state,'prepare-free-action',conflicting)

    def test_publication_preflight_collects_errors_without_hiding_changed_action(self):
        state={'schedule':[{'id':'slot','drawn_type':'actual_opposition',
            'situation':{'stakeholders':[{'actor':'주민 대표','action':'응답 거절'}]}}]}
        body={'slot_id':'slot','opponent':{'name':'주민 대표','action':'잘못 바꾼 행동',
            'requirement':{'difficulty':'없는 단계','reason':'협의'}}}
        result=w.assembled(state,'prepare-free-action',body)
        guide=w.engine.dependency('실행안내')
        errors=guide.publication_issues(state,result,'input',w.engine)
        paths={row['path'] for row in errors}
        self.assertTrue({'input.type_reason','input.opponent.action',
            'input.opponent.failure_effect','input.opponent.requirement'} <= paths)
        self.assertEqual(result['opponent']['action'],'잘못 바꾼 행동')

    def test_empty_preflight_does_not_require_a_step(self):
        state={'revision':1,'schedule':[]}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'state.json'
            path.write_text(json.dumps(state))
            with patch.object(w.engine,'read_state',return_value=state):
                result=w.execute(path,'preflight',{'expected_revision':1,'steps':[]})
            self.assertTrue(result['valid'])
            self.assertFalse(result['state_changed'])

    def test_phase_transport_keeps_relevant_plan_and_shares_draft_guidance(self):
        packet = {'plan': {'revision': 9, 'cash': 10, 'schedule': [
            {'id': 'one', 'field_ids': [102], 'opportunity_review': {'large': 'review'},
             'choice_opportunities': [{'field_id': 102, 'eligible_fields': list(range(43))}]},
            {'id': 'two'}], 'events': [{'id': 'old'}, {'id': 'new'}], 'projects': [{'id': 'project'}]},
            'drafts': [{'context': {'bonus_notice': 'shared notice', 'field_id': i},
                        'payload': {'slot_id': str(i), 'title': None}, 'missing': ['payload.title']}
                       for i in (1, 2)]}
        before = copy.deepcopy(packet)
        compact = w.compact_response(packet, 'concept', {'items': [{'slot_id': 'one'}]}, e)
        self.assertEqual([row['id'] for row in compact['plan']['schedule']], ['one'])
        self.assertNotIn('opportunity_review', compact['plan']['schedule'][0])
        self.assertNotIn('eligible_fields', compact['plan']['schedule'][0]['choice_opportunities'][0])
        self.assertEqual(len(compact['draft_guidance']), 1)
        for draft in compact['drafts']:
            self.assertEqual(draft['missing_count'], 1)
            self.assertIsNone(draft['payload']['title'])
            self.assertEqual(compact['draft_guidance'][draft['context']['guidance_ref']]['bonus_notice'], 'shared notice')
        self.assertEqual(w.compact_response(packet, 'concept', {'full_response': True}, e), packet)
        self.assertEqual(packet, before)

    def test_result_transport_preserves_every_judgment_field(self):
        common = dict(revision=8, phase='open', cash=3, royal_used=False, year=1836, quarter=1)
        result = dict(id='event', grade='성공', cash_before=4, cash_after=3,
                      changes=[{'before': 1, 'after': 2}], relative_result={'advantage': 1})
        packet = {'plan': {**common, 'schedule': [{'id': 'unrelated'}], 'events': [{'id': 'event'}]},
                  'results': [{**common, 'result': result}]}
        compact = w.compact_response(packet, 'resolve', {'steps': [{'event': 'event'}]}, e)
        self.assertEqual(compact['results'], [{'result': result}])
        self.assertEqual(compact['plan']['cash'], 3)
        self.assertNotIn('schedule', compact['plan'])

    def test_selection_context_filters_capacities_and_has_full_fallback(self):
        state, event = published(e)
        chosen = event['choices'][0]['component_spec']['field_id']
        extra = next(int(fid) for fid in state['field_capacities']['조선'] if int(fid) != chosen)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state.json'
            path.write_text(json.dumps(state, default=str))
            before = path.read_bytes()
            request = {'selections': [{'event': event['id'], 'choice': 1}], 'capacity_field_ids': [extra]}
            compact = w.execute(path, 'context', request, e)
            self.assertEqual({r['field_id'] for r in compact['capacities']['capacities']}, {chosen, extra})
            self.assertNotIn('revision', compact['selections'][0])
            self.assertEqual(compact['selections'][0]['choices'][0]['number'], 1)
            full = w.execute(path, 'context', {**request, 'full_response': True}, e)
            self.assertGreater(len(full['capacities']['capacities']), 2)
            self.assertIn('revision', full['selections'][0])
            with self.assertRaisesRegex(ValueError, '역량ID'):
                w.execute(path, 'context', {**request, 'capacity_field_ids': [-999]}, e)
            with self.assertRaisesRegex(ValueError, '역량ID'):
                w.execute(path, 'context', {**request, 'capacity_field_ids': [-999], 'full_response': True}, e)
            self.assertEqual(path.read_bytes(), before)

    def test_finish_sends_user_report_once_and_full_mode_restores_summaries(self):
        report = '<!-- exact report -->\n사용자 보고 원문\n'
        payload = {'receipt': {'revision': 3}, 'output_status': 'deferred',
                   'plan': {'revision': 3, 'cash': 9, 'events': [{'id': 'e'}]},
                   'results': [{'result': {'id': 'e'}}], 'drafts': [{'payload': {}}]}
        with patch.object(w, 'execute', side_effect=lambda *args: copy.deepcopy(payload)), \
             patch.object(w, 'finish', return_value={'revision': 3, 'report': report}):
            compact = w.execute_with_finish('unused', 'resolve', {'finish': {}}, e)
            self.assertEqual(compact['finish']['report'], report)
            self.assertNotIn('results', compact)
            self.assertNotIn('drafts', compact)
            self.assertNotIn('events', compact['plan'])
            full = w.execute_with_finish('unused', 'resolve', {'finish': {}, 'full_response': True}, e)
            self.assertEqual(full['results'], payload['results'])
            self.assertEqual(full['finish']['report'], report)

    def test_context_transport_deduplicates_and_reconstructs_exactly(self):
        module = e.dependency('사건반복검수')
        view = module.context(e.fresh_state('context-transport'))
        packet = {'generation_context': view, 'drafts': [
            {'context': {'generation_context': copy.deepcopy(view)}, 'payload': {'slot_id': str(i)}}
            for i in range(4)]}
        before = copy.deepcopy(packet)
        compact = w.compact_contexts(packet, e=e)
        ref = compact['generation_context_ref']
        for draft in compact['drafts']:
            self.assertNotIn('generation_context', draft['context'])
            self.assertEqual(draft['context']['generation_context_ref'], ref)
        restored = copy.deepcopy(compact)
        restored.pop('generation_context_ref')
        for draft in restored['drafts']:
            draft['context'].pop('generation_context_ref')
            draft['context']['generation_context'] = view
        self.assertEqual(restored, packet)
        known = w.compact_contexts(packet, {'known_generation_context_ref': ref}, e)
        self.assertNotIn('generation_context', known)
        changed = copy.deepcopy(packet)
        changed['generation_context']['notice'] += ' updated'
        for draft in changed['drafts']:
            draft['context']['generation_context'] = copy.deepcopy(changed['generation_context'])
        self.assertIn('generation_context', w.compact_contexts(changed, {'known_generation_context_ref': ref}, e))
        self.assertEqual(w.compact_contexts(packet, {'full_generation_context': True}, e), packet)
        self.assertEqual(packet, before)

    def test_reference_validation_rejects_wrong_stale_and_malformed_refs(self):
        state = e.fresh_state('reference-validation')
        module = e.dependency('사건반복검수')
        ref = module.context_ref(module.context(state))
        module.validate_context_ref(state, ref, e)
        for bad in (None, {}, {**ref, 'context_hash': 'wrong'}, {**ref, 'comparison_hash': 'wrong'}):
            with self.assertRaisesRegex(ValueError, '공통 생성자료 참조'):
                module.validate_context_ref(state, bad, e)
        changed = copy.deepcopy(state)
        changed['recent_event_concepts'] = [{'quarter': 0, 'slot_id': 'new', 'concept': {
            'actor': 'new', 'issue': 'new', 'obstruction': 'new', 'resolution': 'new'}}]
        with self.assertRaisesRegex(ValueError, '참조 불일치'):
            module.validate_context_ref(changed, ref, e)

    def test_compact_wrapper_unwrap_matches_full_and_checks_its_reference(self):
        import test_generation_stages as fixture
        state = fixture.GenerationStages().planned()
        slot = state['schedule'][0]
        slot['person_field_version'] = 2
        # The current builder normally uses 43-field slots; isolate its fixed payload check here.
        payload = {'slot_id': slot['id'], 'value': 'filled'}
        drafting = e.dependency('사건입력틀')
        module = e.dependency('사건반복검수')
        full = {'draft_version': drafting.VERSION, 'command': 'review-event-concept',
                'payload': payload, 'context': {'generation_context': module.context(state)}}
        compact = copy.deepcopy(full)
        compact['context'] = {'generation_context_ref': module.context_ref(module.context(state))}
        with patch.object(drafting, 'build', return_value={'command': 'review-event-concept', 'payload': {'slot_id': slot['id'], 'value': None}}):
            self.assertEqual(drafting.unwrap(state, full, 'review-event-concept', e),
                             drafting.unwrap(state, compact, 'review-event-concept', e))
            compact['context']['generation_context_ref']['context_hash'] = 'wrong'
            with self.assertRaisesRegex(ValueError, '참조 불일치'):
                drafting.unwrap(state, compact, 'review-event-concept', e)

    def test_design_reuse_invalidates_on_state_action_or_rule_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'rule.json'
            source.write_text('{}')
            proxy = SimpleNamespace(**vars(e))
            proxy.ROOT = root
            checker = SimpleNamespace(check=Mock(return_value={'valid': True}))
            proxy.dependency = lambda name: checker
            state = {'revision': 1, 'schedule': []}
            design = {'slot_id': 'test', 'choices': [{'response': {'action': 'inspect'}, 'speech': '',
                       'field_linkage_review': {'speech_text': ''}}]}
            with patch.object(w, 'design_cache', side_effect=lambda key: root / (key + '.cache')):
                self.assertFalse(w.checked_design(state, design, proxy)['cache_reused'])
                final = copy.deepcopy(design)
                final['title'] = 'final title'
                final['choices'][0]['speech'] = 'final speech'
                final['choices'][0]['field_linkage_review']['speech_text'] = 'final speech'
                self.assertTrue(w.checked_design(state, final, proxy, reuse=True)['cache_reused'])
                self.assertEqual(checker.check.call_count, 1)
                changed = copy.deepcopy(final)
                changed['choices'][0]['response']['action'] = 'different action'
                self.assertFalse(w.checked_design(state, changed, proxy, reuse=True)['cache_reused'])
                self.assertFalse(w.checked_design({**state, 'revision': 2}, final, proxy, reuse=True)['cache_reused'])
                source.write_text('{"new_rule": true}')
                self.assertFalse(w.checked_design(state, final, proxy, reuse=True)['cache_reused'])
                w.design_cache(w.design_key(state, final, proxy)).write_text('[]')
                self.assertFalse(w.checked_design(state, final, proxy, reuse=True)['cache_reused'])
                # A cached design never bypasses the actual publication gate.
                proxy.publish_event = Mock(return_value='published')
                self.assertEqual(w.apply_step(state, {'command': 'publish', 'input': final}, proxy), 'published')
                proxy.publish_event.assert_called_once()

    def test_compact_concept_review_precedes_freeze_and_failure_is_atomic(self):
        import test_generation_stages as fixture
        state = fixture.GenerationStages().planned()
        slot = state['schedule'][0]
        slot['reporter_id'] = next(iter(state['people']))
        review = {k: copy.deepcopy(v) for k, v in slot['concept_review'].items()
                  if k in ('concept', 'distinct_reason', 'field_linkage_reviews', 'challenge_review')}
        review['repeated_ids'] = []
        situation = dict(problem='공동 작업을 다시 맡길 순서를 정해 주시옵소서.', context_basis='격리 시험',
                         fact_status='검증용 가상 상황', stakes='인계 지연',
                         stakeholders=[dict(actor='담당자', interest='작업 지속', demand='책임 조정', action='협의 요청')])
        request = {'id': 'compact-concept', 'expected_revision': state['revision'],
                   'items': [{'slot_id': slot['id'], 'review': review, 'situation': situation}]}
        result, _ = w.run(state, 'concept', request, e)
        self.assertIn('situation_hash', result['schedule'][0])
        self.assertNotIn('situation_hash', state['schedule'][0])
        bad = copy.deepcopy(request)
        bad['items'][0]['review']['reference_hash'] = 'stale'
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, '항목 1'):
            w.run(state, 'concept', bad, e)
        self.assertEqual(state, before)

    def test_input_assembly_fills_fixed_fields_but_preserves_semantic_input(self):
        proxy = SimpleNamespace(**vars(e))
        slot = {'id': 'test', 'person_field_version': 2, 'reporter_id': 'reporter',
                'situation_hash': 'fixed-hash', 'concept_review': {'field_linkage_reviews': [
                    {'number': 1, 'field_id': 110, 'field_action': 'approved action',
                     'problem_resolution': 'approved route', 'direct_effect': 'approved effect'}]}}
        template = {'command': 'publish', 'payload': {'slot_id': 'test', 'id': 'event',
                    'choices': [{'number': 1, 'policy_id': 'policy', 'speech': None,
                    'field_linkage_review': {'field_action': None, 'action_text': None, 'speech_text': None},
                    'difficulty_review': {'action_text': None, 'situation_hash': None, 'requirement': None}}]}}
        proxy.dependency = lambda name: SimpleNamespace(build=lambda *a: copy.deepcopy(template))
        supplied = {'slot_id': 'test', 'choices': [{'number': 1, 'response': {'action': 'specific action'},
                    'requirement': {'difficulty': '보통', 'reason': 'explicit reason'}, 'speech': 'my speech'}]}
        out = w.assembled({'schedule': [slot]}, 'publish', supplied, proxy)
        choice = out['choices'][0]
        self.assertEqual(choice['policy_id'], 'policy')
        self.assertEqual(choice['field_linkage_review']['field_action'], 'approved action')
        self.assertEqual(choice['field_linkage_review']['speech_text'], 'my speech')
        self.assertEqual(choice['difficulty_review']['situation_hash'], 'fixed-hash')
        self.assertNotIn('self_strength_excluded', choice['difficulty_review'])
        self.assertNotIn('policy_id', supplied['choices'][0])

    def test_three_call_generation_uses_real_gates_and_failed_design_saves_nothing(self):
        self.three_call_generation(shared=False)

    def test_shared_draft_reuses_validated_actions_and_builds_dialogue_at_publication(self):
        self.three_call_generation(shared=True)

    def three_call_generation(self, *, shared):
        runtime = w.engine
        state = runtime.dependency('인물분야').activate(runtime.fresh_state('compact-e2e'),
                    {'player_text': '격리 시험'}, w.api(runtime))
        state = runtime.begin_quarter(state)
        generation = runtime.dependency('사건생성절차')
        node = next(iter(state['countries']['조선']['nodes']))
        state['schedule'] = [dict(generation.initial_slot(state['seed'], 0, 'compact', 'regional', False),
            id='compact', kind='regional', node_id=node, person_field_version=2,
            choice_opportunity_version=2, drawn_type='policy_competition')]
        rows = {k: {'eligible': k in ('growth', 'cash', 'political_coordination'), 'reason': '시험 후보', 'target': '시험 대상'}
                for k in generation.OPPORTUNITY['event_weights']}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state.json'
            path.write_text(json.dumps(state, default=str))
            prepared = w.execute(path, 'prepare', self.request(state,
                [{'command': 'draw-core-opportunity', 'input': {'slot_id': 'compact', 'reviews': rows}}]), runtime)
            self.assertIn('generation_context', prepared)
            self.assertEqual(len(prepared['drafts']), 1)
            current = runtime.read_state(path)
            slot = current['schedule'][0]
            self.assertEqual(slot['core_effect'], 'growth')
            review = dict(concept=dict(actor='작업 담당자', issue='공동 작업의 인계',
                obstruction='작업 인계 책임이 불명확하다.', resolution='인계 책임과 실무 순서를 정한다.'),
                repeated_ids=[], distinct_reason='격리된 공동 작업의 인계 문제',
                field_linkage_reviews=[dict(field_action=f'방법 {i}로 담당 업무 수행',
                    problem_resolution=f'방법 {i}로 인계 공백 축소', direct_effect=f'방법 {i}로 행정 실무 안정')
                    for i in (1, 2, 3)],
                challenge_review={k: '공동 작업 담당자의 인계 협의 부담' for k in
                                  runtime.dependency('사건반복검수').CHALLENGE_KEYS})
            situation = dict(problem='전하, 공동 작업의 인계 책임을 정해 주시옵소서.', context_basis='독립 시험',
                fact_status='가상 상황', stakes='인계 지연', stakeholders=[dict(actor='작업 담당자',
                interest='원활한 작업', demand='인계 책임 명확화', action='협의 요청')])
            design = dict(slot_id='compact', type_reason='실제 저지 상대 없는 정책 비교', choices=[])
            for i in (1, 2, 3):
                action = f'방법 {i}로 공동 작업의 담당자와 인계 순서를 맞춘다.'
                design['choices'].append(dict(number=i, response=dict(action=action, burden='기존 업무 시간 조정',
                    observable_result='작업 인계 공백 축소'), mode='immediate', cash_cost=0,
                    reward_kind='무료즉시', extra_burden='1', burden_reason='추가 희생 없음',
                    basis=dict(fields=[['행정', '재정'], ['교육', '재정'], ['민심', '행정']][i - 1]),
                    effect_review=dict(direct_result='작업 실무 개선', reason='인계 공백 축소', nonduplication='성장만 지급'),
                    growth_targets=[dict(country='조선', scope='node', node_id=node, score=slot['core_target'], reason='작업 실무 개선')],
                    requirement=dict(difficulty='보통', reason='담당자 간 인계 협의'),
                    difficulty_review=dict(actual_obstacle='인계 책임 불명확', required_change=action,
                        adjacent_comparison='단순 전달보다 협의 필요·기관 재편보다는 작음', self_strength_excluded=True),
                    component_spec=dict(success_name='업무 숙련', failure_name='업무 혼선')))
            request = {'id': 'concept-and-design', 'expected_revision': current['revision'],
                'items': [{'slot_id': 'compact', 'review': review, 'situation': situation, 'design': design}]}
            request['generation_context_ref'] = prepared['generation_context_ref']
            if shared:
                concept_source = review.pop('concept')
                review.pop('field_linkage_reviews')
                source = dict(title='공동 작업 인계', actor=concept_source['actor'], problem=concept_source['issue'],
                    cause=concept_source['obstruction'], resolution=concept_source['resolution'],
                    report=situation.pop('problem'), choices=[])
                for i, choice in enumerate(design['choices'], 1):
                    response = choice.pop('response')
                    choice['effect_review'].pop('direct_result')
                    source['choices'].append(dict(title=f'인계 방법 {i}', action=response['action'],
                        burden=response['burden'], result=response['observable_result']))
                request['items'][0]['source'] = source
            before = path.read_bytes()
            bad = copy.deepcopy(request)
            bad['items'][0]['design']['choices'][0]['cash_cost'] = -1
            with self.assertRaisesRegex(ValueError, '설계 검수 실패'):
                w.execute(path, 'concept', bad, runtime)
            self.assertEqual(path.read_bytes(), before)
            concept = w.execute(path, 'concept', request, runtime)
            self.assertTrue(concept['design_checks'][0]['valid'])
            # The successful request remains replayable after its own context updates.
            self.assertTrue(w.execute(path, 'concept', request, runtime)['receipt']['replayed'])
            final = copy.deepcopy(design)
            final.update(title='공동 작업 인계', result_speech={g: '전하, 시행 경과를 아뢰옵니다.' for g in runtime.GRADES})
            for i, choice in enumerate(final['choices'], 1):
                choice.update(title=f'인계 방법 {i}', speech='전하, 담당자와 인계 순서를 맞추겠습니다.', expected_effect='작업 실무 개선')
            if shared:
                saved = runtime.read_state(path)
                self.assertEqual(saved['schedule'][0]['shared_draft']['source'], source)
                final = dict(slot_id='compact', shared_draft=True,
                    result_speech={g: '전하, 시행 경과를 아뢰옵니다.' for g in runtime.GRADES})
                before = path.read_bytes()
                bad = {**final, 'choices': [{'number': i, 'response': {'action': 'unreviewed change'}} for i in (1, 2, 3)]}
                with self.assertRaisesRegex(ValueError, '중복 입력 불일치'):
                    w.execute(path, 'publish', {'id': 'bad-shared', 'expected_revision': concept['plan']['revision'],
                        'steps': [{'command': 'publish', 'input': bad}]}, runtime)
                self.assertEqual(path.read_bytes(), before)
            original = runtime.dependency
            checker = original('사건설계검수')
            with patch.object(runtime, 'dependency', side_effect=lambda name: checker if name == '사건설계검수' else original(name)), \
                 patch.object(checker, 'check', wraps=checker.check) as check:
                published = w.execute(path, 'publish', {'id': 'publish-final',
                    'expected_revision': concept['plan']['revision'],
                    'steps': [{'command': 'publish', 'input': final}]}, runtime)
                self.assertEqual(check.call_count, 0)
            self.assertEqual(published['plan']['events'][0]['status'], 'published')
            if shared:
                event = next(iter(runtime.read_state(path)['events'].values()))
                self.assertEqual(event['speech'], source['report'])
                for choice, row in zip(event['choices'], source['choices']):
                    self.assertEqual(choice['speech'], row['action'] + ' ' + row['burden'])
                    self.assertEqual(choice['response']['action'], row['action'])

    def test_shared_draft_does_not_invent_cost_or_semantic_reviews(self):
        source = dict(title='공동 작업', actor='담당자', problem='작업 지연', cause='인계 누락',
            resolution='책임 연결', report='전하, 작업 인계를 정해 주시옵소서.', choices=[
                dict(title=f'방안 {i}', action=f'조치 {i}', burden=f'부담 {i}', result=f'성과 {i}') for i in (1, 2, 3)])
        item = {'slot_id': 's', 'source': source}
        before = copy.deepcopy(item)
        expanded = w.shared_item(item, e)
        self.assertEqual(item, before)
        self.assertNotIn('challenge_review', expanded['review'])
        for choice in expanded['design']['choices']:
            self.assertNotIn('cash_cost', choice)
            self.assertNotIn('requirement', choice)
            self.assertNotIn('speech', choice)
        inconsistent = {**item, 'situation': {'problem': 'different report'}}
        with self.assertRaisesRegex(ValueError, '중복 입력 불일치'):
            w.shared_item(inconsistent, e)

    def test_finish_has_one_output_check_inside_deliver(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state.json'
            state = e.begin_quarter(e.fresh_state('single-output-check'))
            path.write_text(json.dumps(state, default=str))
            renderer = e.dependency('표준출력')
            original = e.dependency
            with patch.object(e, 'dependency', side_effect=lambda name: renderer if name == '표준출력' else original(name)), \
                 patch.object(renderer, 'verify_views', wraps=renderer.verify_views) as checking, \
                 patch.object(renderer.BACKUP, 'verify', return_value={'branch': 'test', 'commit': 'test'}):
                w.finish(path, {'expected_revision': state['revision']}, e)
                self.assertEqual(checking.call_count, 1)

    def test_prepare_matches_existing_commands_and_replay_is_noop(self):
        state = e.fresh_state('workflow-prepare')
        opened = e.begin_quarter(state)
        payload = reviews(opened)
        expected = e.plan_quarter(opened, payload)
        request = self.request(state, [{'command': 'begin'}, {'command': 'plan', 'input': payload}])
        before = copy.deepcopy(state)
        result, receipt = w.run(state, 'prepare', request, e)
        for key in ('cash', 'draws', 'schedule', 'settlements', 'quarter_index'):
            self.assertEqual(result[key], expected[key])
        self.assertEqual(state, before)
        self.assertFalse(receipt['replayed'])
        replay, receipt = w.run(result, 'prepare', request, e)
        self.assertIs(replay, result)
        self.assertTrue(receipt['replayed'])
        changed = copy.deepcopy(request)
        changed['steps'] = [{'command': 'begin'}]
        with self.assertRaisesRegex(ValueError, '内容|내용'):
            w.run(result, 'prepare', changed, e)

    def test_current_v2_draw_matches_existing_and_replay_preserves_allocations(self):
        runtime = w.engine
        state = runtime.dependency('인물분야').activate(
            runtime.fresh_state('workflow-current-v2'), {'player_text': '격리 검증'}, w.api(runtime))
        state = runtime.begin_quarter(state)
        history = [{'history_id': h['id'], 'eligible': False, 'reason': '격리 시험 선행조건 불성립'}
                   for h in runtime.history_candidates(state)]
        state = runtime.plan_quarter(state, history)
        slot = state['schedule'][0]
        weights = runtime.dependency('사건생성절차').OPPORTUNITY['event_weights']
        rows = {k: {'eligible': k in ('growth', 'cash', 'political_coordination'),
                    'reason': '현행 필수 후보 유지', 'target': '격리 시험의 구체 대상'} for k in weights}
        payload = {'slot_id': slot['id'], 'reviews': rows}
        expected = runtime.dependency('사건생성절차').draw_opportunity(state, payload, w.api(runtime))
        request = self.request(state, [{'command': 'draw-core-opportunity', 'input': payload}])
        result, _ = w.run(state, 'prepare', request, runtime)
        self.assertEqual(result['schedule'], expected['schedule'])
        self.assertEqual(result['choice_field_allocations'], expected['choice_field_allocations'])
        replay, _ = w.run(result, 'prepare', request, runtime)
        self.assertIs(replay, result)

    def test_bad_later_step_rolls_back_and_rejects_stale_or_wrong_stage(self):
        state = e.fresh_state('workflow-failure')
        before = copy.deepcopy(state)
        request = self.request(state, [{'command': 'begin'}, {'command': 'begin'}])
        with self.assertRaisesRegex(ValueError, '항목 2'):
            w.run(state, 'prepare', request, e)
        self.assertEqual(state, before)
        request['expected_revision'] = -1
        with self.assertRaisesRegex(ValueError, 'revision'):
            w.run(state, 'prepare', request, e)
        with self.assertRaisesRegex(ValueError, '단계 밖'):
            w.run(state, 'prepare', self.request(state, [{'command': 'close'}]), e)

    def test_resolve_matches_existing_and_never_repeats_cost_or_roll(self):
        state, event = published(e)
        request = self.request(state, [{'command': 'resolve', 'event': event['id'], 'choice': 1}])
        result, _ = w.run(state, 'resolve', request, e)
        expected = e.resolve_event(state, event['id'], 1)
        for key in ('cash', 'draws', 'results', 'effects', 'factions'):
            self.assertEqual(result[key], expected[key])
        before = copy.deepcopy(result)
        replay, receipt = w.run(result, 'resolve', request, e)
        self.assertTrue(receipt['replayed'])
        self.assertEqual(replay, before)
        # A later invalid choice prevents *all* preceding resolutions being saved.
        bad = self.request(state, request['steps'] + [{'command': 'resolve', 'event': 'missing', 'choice': 1}])
        with self.assertRaises(ValueError):
            w.run(state, 'resolve', bad, e)
        self.assertEqual(state['events'][event['id']]['status'], 'published')

    def test_disk_replay_is_byte_identical_and_failure_does_not_save(self):
        state = e.fresh_state('workflow-disk')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state.json'
            path.write_text(json.dumps(state, default=str))
            request = self.request(state, [{'command': 'begin'}])
            w.execute(path, 'prepare', request, e)
            saved = path.read_bytes()
            w.execute(path, 'prepare', request, e)
            self.assertEqual(path.read_bytes(), saved)

    def test_combined_finish_failure_replays_saved_transition(self):
        state = e.fresh_state('workflow-combined')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state.json'
            path.write_text(json.dumps(state, default=str))
            request = self.request(state, [{'command': 'begin'}])
            request['finish'] = {}
            with patch.object(w, 'finish', side_effect=ValueError('backup failure')):
                with self.assertRaisesRegex(ValueError, 'backup failure'):
                    w.execute_with_finish(path, 'prepare', request, e)
            saved = path.read_bytes()
            with patch.object(w, 'finish', return_value={'report': 'done'}) as finishing:
                out = w.execute_with_finish(path, 'prepare', request, e)
                self.assertTrue(out['receipt']['replayed'])
                self.assertEqual(out['finish']['report'], 'done')
                self.assertEqual(finishing.call_args.args[1]['expected_revision'], out['plan']['revision'])
            self.assertEqual(path.read_bytes(), saved)
            current = e.read_state(path)
            bad = self.request(current, [{'command': 'begin'}], 'bad')
            with self.assertRaises(ValueError):
                w.execute(path, 'prepare', bad, e)
            self.assertEqual(path.read_bytes(), saved)

    def test_context_cli_is_read_only_and_returns_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state.json'
            path.write_text(json.dumps(e.fresh_state('workflow-context'), default=str))
            before = path.read_bytes()
            proc = subprocess.run([sys.executable, str(e.ROOT / '통합실행기.py'), 'context', '--state', str(path)],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertIn('reference', out['generation_context'])
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(path.with_suffix('.json.lock').exists())

    def test_finish_retries_do_not_change_game_and_backup_is_explicit(self):
        state = e.begin_quarter(e.fresh_state('workflow-finish'))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state.json'
            path.write_text(json.dumps(state, default=str))
            before = path.read_bytes()
            renderer = e.dependency('표준출력')
            original = e.dependency
            def dependency(name):
                return renderer if name == '표준출력' else original(name)
            with patch.object(e, 'dependency', side_effect=dependency), \
                 patch.object(renderer, 'deliver_report', return_value='saved report'), \
                 patch.object(w.subprocess, 'run', side_effect=AssertionError('unexpected Git')):
                for _ in range(2):
                    out = w.finish(path, {'expected_revision': state['revision']}, e)
                    self.assertEqual(out['report'], 'saved report')
            self.assertEqual(path.read_bytes(), before)
            with self.assertRaisesRegex(ValueError, '별도 원장'):
                w.finish(path, {'expected_revision': state['revision'], 'backup': {}}, e)

    def test_push_failure_retries_only_backup_without_second_commit(self):
        state = e.begin_quarter(e.fresh_state('workflow-backup-retry'))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / 'game'
            game.mkdir()
            path = game / '실행원장.json'
            path.write_text(json.dumps(state, default=str))
            before = path.read_bytes()
            renderer = SimpleNamespace(write_views=lambda *a: None, verify_views=lambda *a: None,
                                       deliver_report=lambda *a: 'verified report')
            proxy = SimpleNamespace(**vars(e))
            proxy.ROOT = game
            original = e.dependency
            proxy.dependency = lambda name: renderer if name == '표준출력' else original(name)
            calls = []
            def git(command, **kwargs):
                args = command[3:]
                calls.append(args[0])
                if args[0] == 'push' and calls.count('push') == 1:
                    return SimpleNamespace(returncode=1, stdout='')
                changed = args[0] == 'diff' and args[-1] == 'game/실행원장.json' and calls.count('commit') == 0
                return SimpleNamespace(returncode=0, stdout='game/실행원장.json\0' if changed else '')
            request = {'expected_revision': state['revision'], 'backup': {
                'files': ['game/실행원장.json'], 'message': 'test result', 'push': True}}
            with patch.object(w.subprocess, 'run', side_effect=git):
                with self.assertRaisesRegex(ValueError, 'push'):
                    w.finish(path, request, proxy)
                self.assertEqual(w.finish(path, request, proxy)['report'], 'verified report')
            self.assertEqual(calls.count('commit'), 1)
            self.assertEqual(calls.count('push'), 2)
            self.assertEqual(path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
