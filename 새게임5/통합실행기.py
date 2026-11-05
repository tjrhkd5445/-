"""모델의 작성/의미 판단 사이에서 기존 운영 명령을 순서대로 묶는다."""
import argparse
import copy
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('workflow_engine', ROOT / '표준운영.py')
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)

STAGES = {
    'prepare': {'begin', 'plan', 'draw-core-opportunity', 'draw-diplomatic-event'},
    'concept': {'review-event-concept', 'freeze-situation', 'draw-response-fields'},
    'publish': {'publish', 'prepare-free-action', 'prepare-policy', 'prepare-opposition', 'request-modifier'},
    'resolve': {'resolve'},
    'close': {'close', 'defer-free-action'},
}


class WorkflowInputError(ValueError):
    """저장 전에 발견한 입력 오류. CLI에서 위치·보완 방법을 JSON으로 반환한다."""
    def __init__(self, errors):
        self.errors = errors
        super().__init__('입력·설계 사전검사 실패·전체 저장 안 함: ' + '; '.join(
            row['path'] + ': ' + row['message'] for row in errors))


def require_inputs(errors):
    if errors:
        raise WorkflowInputError(errors)


def design_errors(check, path):
    if check['valid']:
        return []
    return [dict(path=path + '.' + row.get('path', 'design'),
                 message='설계 검수 실패: ' + row['message'],
                 next_action='표시한 항목을 보완한다. 의미·비용·난이도 판단은 자동 채우지 않는다.')
            for row in check.get('errors', [])] or [dict(path=path,message='설계 검수 실패',next_action='설계 입력을 확인한다.')]


def attach_drafts(out, state, ids, e):
    e.require(isinstance(ids, list), 'draft_slots는 슬롯ID 목록 필요')
    drafts, deferred, errors = e.dependency('실행안내').drafts_for(state, ids, api(e))
    require_inputs(errors)
    if drafts:
        out['drafts'] = drafts
    if deferred:
        out['deferred_drafts'] = deferred
    return out


def api(e):
    return SimpleNamespace(**vars(e))


def compact_contexts(response, request=None, e=engine):
    """Transport only: keep one full shared context, or acknowledge a known exact version."""
    request = request or {}
    if request.get('full_generation_context') is True:
        return response
    out = copy.deepcopy(response)
    module = e.dependency('사건반복검수')
    contexts = []
    if 'generation_context' in out:
        contexts.append(out['generation_context'])
    for draft in out.get('drafts', []):
        context = draft.get('context', {})
        if 'generation_context' in context:
            contexts.append(context.pop('generation_context'))
            context['generation_context_ref'] = module.context_ref(contexts[-1])
    if not contexts:
        return out
    view = contexts[0]
    ref = module.context_ref(view)
    e.require(all(module.context_ref(c)==ref for c in contexts), '응답 내 공통 생성자료 버전 불일치')
    out['generation_context_ref'] = ref
    if request.get('known_generation_context_ref') == ref:
        out.pop('generation_context', None)
    else:
        # Missing/stale acknowledgement means resend, never silently omit needed context.
        out['generation_context'] = view
    return out


def compact_response(response, stage, request, e=engine, *, state=None):
    """Reduce internal transport only; authoritative inputs, state and user report are untouched."""
    out = compact_contexts(response, request, e)
    if request.get('full_response') is True:
        return out
    out = copy.deepcopy(out)
    plan = out.get('plan')
    if plan is not None:
        touched = {item['slot_id'] for item in request.get('items', []) if 'slot_id' in item}
        events = set()
        for step in request.get('steps', []):
            body = step.get('input') or {}
            body = body.get('payload', body) if isinstance(body, dict) else {}
            if body.get('slot_id'):
                touched.add(body['slot_id'])
            if body.get('id'):
                events.add(body['id'])
            if step.get('event'):
                events.add(step['event'])
        if state is not None:
            events.update(row['id'] for row in state.get('events', {}).values() if row.get('slot_id') in touched)
        out['plan'] = {key: plan[key] for key in ('revision','phase','cash','royal_used','year','quarter') if key in plan}
        if stage in ('prepare', 'context') and not request.get('selections'):
            out['plan'] = plan
        elif stage == 'concept':
            out['plan']['schedule'] = [row for row in plan.get('schedule', []) if row['id'] in touched]
        elif stage in ('publish', 'resolve'):
            out['plan']['events'] = [row for row in plan.get('events', []) if row['id'] in events]
        if 'schedule' in out['plan']:
            for slot in out['plan']['schedule']:
                for key in ('opportunity_review','opportunity_weights','growth_target_selection','response_allocation_audit'):
                    slot.pop(key, None)
                for opportunity in slot.get('choice_opportunities', []):
                    for key in ('eligible_fields','reviews','weights'):
                        opportunity.pop(key, None)
    guidance = {}
    for draft in out.get('drafts', []):
        context = draft.get('context', {})
        notes = {key: context.pop(key) for key in list(context)
                 if key.endswith('notice') or key == 'design_review'}
        if notes:
            ref = e.digest(notes)
            guidance[ref] = notes
            context['guidance_ref'] = ref
        if 'missing' in draft:
            draft['missing_count'] = len(draft.pop('missing'))
    if guidance:
        out['draft_guidance'] = guidance
    # Per-result cash_before/cash_after and all judgment evidence remain inside result.
    if 'results' in out:
        out['results'] = [{'result': row['result']} for row in out['results']]
    if 'selections' in out:
        out['selections'] = [{key: value for key, value in row.items()
                              if key not in ('revision','phase','cash','royal_used','year','quarter')}
                             for row in out['selections']]
    return out


def shared_item(item, e=engine):
    """Expand one authored source into review/design fields without new policy judgments."""
    item = copy.deepcopy(item)
    if 'source' not in item:
        return item
    source = item['source']
    e.require(isinstance(source, dict), '공통 초안 source 객체 필요')
    for key in ('title', 'actor', 'problem', 'cause', 'resolution', 'report'):
        e.require(isinstance(source.get(key), str) and bool(source[key].strip()), '공통 초안 필수 항목: ' + key)
    rows = source.get('choices')
    e.require(isinstance(rows, list) and len(rows) == 3, '일반 사건 공통 초안의 선택지 3개 필요')

    def put(target, key, value):
        e.require(target.get(key) in (None, '') or target[key] == value, '공통 초안과 중복 입력 불일치: ' + key)
        target[key] = copy.deepcopy(value)

    concept = item.setdefault('review', {}).setdefault('concept', {})
    for key, origin in (('actor', 'actor'), ('issue', 'problem'), ('obstruction', 'cause'), ('resolution', 'resolution')):
        put(concept, key, source[origin])
    put(item.setdefault('situation', {}), 'problem', source['report'])
    design = item.setdefault('design', {})
    design.setdefault('title', source['title'])
    choices = design.setdefault('choices', [{'number': n} for n in (1, 2, 3)])
    e.require(len(choices) == 3 and [c.get('number') for c in choices] == [1, 2, 3], '공통 초안 선택지 순서 불일치')
    links = item['review'].setdefault('field_linkage_reviews', [{} for _ in rows])
    e.require(len(links) == 3, '공통 초안 분야 연결 3개 필요')
    for number, (row, choice, link) in enumerate(zip(rows, choices, links), 1):
        e.require(isinstance(row, dict), '공통 초안 선택지 객체 필요')
        for key in ('title', 'action', 'burden', 'result'):
            e.require(isinstance(row.get(key), str) and bool(row[key].strip()), '공통 초안 선택지 필수 항목: ' + key)
        response = choice.setdefault('response', {})
        for key, origin in (('action', 'action'), ('burden', 'burden'), ('observable_result', 'result')):
            put(response, key, row[origin])
        effect = choice.setdefault('effect_review', {})
        put(effect, 'direct_result', row['result'])
        effect.setdefault('reason', row.get('route', row['result']))
        choice.setdefault('burden_reason', row['burden'])
        choice.setdefault('title', row['title'])
        choice.setdefault('expected_effect', row['result'])
        for key, value in (('number', number), ('field_action', row['action']),
                           ('problem_resolution', row.get('route', row['result'])), ('direct_effect', row['result'])):
            put(link, key, value)
    return item


def assembled(state, command, payload, e=engine):
    """Fill mechanical fields only; actions, burdens and semantic judgments stay explicit."""
    if not isinstance(payload, dict):
        return payload
    if 'draft_version' in payload:
        wrapper = copy.deepcopy(payload)
        wrapper['payload'] = assembled(state, command, wrapper['payload'], e)
        return wrapper
    payload = copy.deepcopy(payload)
    sid = payload.get('slot_id')
    slot = next((s for s in state['schedule'] if s['id'] == sid), None)
    if slot is None:
        return payload
    if command == 'review-event-concept':
        context = e.dependency('사건반복검수').context(state)
        for key in ('reference_hash', 'comparison_hash'):
            payload.setdefault(key, context[key])
        for number, row in enumerate(payload.get('field_linkage_reviews', []), 1):
            row.setdefault('number', number)
            if number <= len(slot['field_ids']):
                row.setdefault('field_id', slot['field_ids'][number - 1])
    elif command == 'freeze-situation':
        payload.setdefault('reporter_id', slot.get('reporter_id'))
    elif command == 'publish' and slot.get('person_field_version') == 2:
        template = e.dependency('사건입력틀').build(state, sid, api(e))
        e.require(template['command'] == 'publish', '공개 입력 조립 단계 오류')
        def merge(base, supplied):
            if isinstance(base, dict) and isinstance(supplied, dict):
                return {**copy.deepcopy(base), **{k: merge(base.get(k), v) for k, v in supplied.items()}}
            if isinstance(base, list) and base and isinstance(supplied, list) and len(base) == len(supplied):
                return [merge(a, b) for a, b in zip(base, supplied)]
            return copy.deepcopy(supplied)
        if 'shared_draft' in payload:
            e.require(payload.pop('shared_draft') is True, 'shared_draft는 true 필요')
            shared = slot.get('shared_draft')
            e.require(isinstance(shared, dict), '검수된 공통 초안 없음')
            payload = shared_item({'source': shared['source'], 'design': merge(shared['design'], payload)}, e)['design']
            payload['slot_id'] = sid
            for choice, row in zip(payload['choices'], shared['source']['choices']):
                if not choice.get('speech'):
                    choice['speech'] = row.get('speech') or row['action'] + ' ' + row['burden']
        payload = merge(template['payload'], payload)
        links = slot.get('concept_review', {}).get('field_linkage_reviews', [])
        for c in payload.get('choices', []):
            # Empty presentation is accepted at the design gate; final publication still validates it.
            for key in ('title', 'speech', 'expected_effect'):
                if c.get(key) is None:
                    c[key] = ''
            if 'field_linkage_review' in c and 1 <= c['number'] <= len(links):
                link = c['field_linkage_review']
                for key, value in links[c['number'] - 1].items():
                    if link.get(key) is None:
                        link[key] = copy.deepcopy(value)
                link['action_text'] = c.get('response', {}).get('action') if link.get('action_text') is None else link['action_text']
                link['speech_text'] = c['speech'] if link.get('speech_text') is None else link['speech_text']
            for owner in (c, c.get('project_spec', {})):
                review = owner.get('difficulty_review')
                if isinstance(review, dict):
                    if review.get('situation_hash') is None:
                        review['situation_hash'] = slot.get('situation_hash')
                    if review.get('action_text') is None:
                        review['action_text'] = c.get('response', {}).get('action')
                    if owner is c:
                        if review.get('requirement') is None or review.get('requirement') == {'difficulty': None, 'reason': None}:
                            review['requirement'] = c.get('requirement')
    if command in ('publish', 'prepare-free-action'):
        opponent = payload.get('opponent')
        if isinstance(opponent, dict):
            actor_ref = opponent.pop('actor_ref', None)
            name = actor_ref or opponent.get('name')
            actor = next((row for row in slot.get('situation', {}).get('stakeholders', [])
                          if row['actor'] == name), None)
            if actor:
                e.require(not actor_ref or opponent.get('name') in (None, '', name), '상대 지정과 이름 불일치')
                opponent['name'] = name
                if opponent.get('action') in (None, ''):
                    opponent['action'] = copy.deepcopy(actor['action'])
        owners = list(payload.get('choices', [])) + ([opponent] if isinstance(opponent, dict) else [])
        for owner in owners:
            review = owner.get('difficulty_review')
            if not isinstance(review, dict):
                continue
            requirement = owner.get('requirement')
            if review.get('requirement') in (None, {'difficulty': None, 'reason': None}) or (
                    isinstance(requirement, dict) and review.get('requirement') == requirement.get('difficulty')):
                review['requirement'] = copy.deepcopy(requirement)
            if review.get('situation_hash') is None:
                review['situation_hash'] = slot.get('situation_hash')
            if review.get('action_text') is None:
                review['action_text'] = owner.get('response', {}).get('action', owner.get('action'))
    return payload


def design_key(state, payload, e=engine):
    body = copy.deepcopy(payload.get('payload', payload))
    for key in ('title', 'result_speech', 'command'):
        body.pop(key, None)
    for c in body.get('choices', []):
        for key in ('title', 'speech', 'expected_effect'):
            c.pop(key, None)
        c.get('field_linkage_review', {}).pop('speech_text', None)
        c.get('project_spec', {}).pop('result_speech', None)
    # Invalidate on rule/code changes as well as any state or non-presentation input change.
    sources = [(p.name, p.stat().st_mtime_ns, p.stat().st_size)
               for p in sorted(e.ROOT.iterdir()) if p.suffix in ('.py', '.json') and p.is_file()]
    return e.digest({'state': state, 'body': body, 'sources': sources,
                     'draft_version': payload.get('draft_version')})


def design_cache(key):
    folder = Path(tempfile.gettempdir()) / ('codex-game-design-' + str(os.getuid()))
    return folder / (key + '.json')


def remember_design(key, check):
    path = design_cache(key)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            json.dump({'key': key, 'check': check}, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def checked_design(state, payload, e=engine, *, reuse=False):
    key = design_key(state, payload, e)
    path = design_cache(key)
    if reuse:
        try:
            entry = json.loads(path.read_text())
            if isinstance(entry, dict) and entry.get('key') == key and isinstance(entry.get('check'), dict) and entry['check'].get('valid') is True:
                return {**entry['check'], 'cache_reused': True}
        except (OSError, ValueError, TypeError):
            pass
    check = e.dependency('사건설계검수').check(state, payload, api(e))
    if check['valid']:
        remember_design(key, check)
    return {**check, 'cache_reused': False}


def apply_step(state, step, e):
    command = step['command']
    payload = assembled(state, command, step.get('input'), e)
    runtime = api(e)
    if command in ('review-event-concept', 'freeze-situation', 'prepare-free-action'):
        payload = e.dependency('사건입력틀').unwrap(state, payload, command, runtime)
    if command == 'begin':
        return e.begin_quarter(state)
    if command == 'close':
        return e.close_quarter(state)
    if command == 'plan':
        return e.plan_quarter(state, payload)
    if command == 'review-event-concept':
        return e.dependency('사건반복검수').review(state, payload, runtime)
    if command == 'draw-diplomatic-event':
        return e.dependency('외교사건').draw(state, payload, runtime)
    if command in ('freeze-situation', 'draw-response-fields', 'draw-core-opportunity'):
        method = {'freeze-situation': 'freeze', 'draw-response-fields': 'draw_responses',
                  'draw-core-opportunity': 'draw_opportunity'}[command]
        return getattr(e.dependency('사건생성절차'), method)(state, payload, runtime)
    if command == 'publish':
        # Reuse only an identical-state, identical-design successful check; final checks always run.
        check = checked_design(state, payload, e, reuse=True)
        require_inputs(design_errors(check, 'publish'))
        return e.publish_event(state, payload)
    if command == 'resolve':
        e.require(type(step.get('choice')) is int, '선택 번호 필요')
        e.require(type(step.get('royal', False)) is bool, '왕권 보정은 bool 필요')
        e.require(type(step.get('extra_budget', 0)) is int, '추가예산은 정수 필요')
        return e.resolve_event(state, step['event'], step['choice'],
                               royal=step.get('royal', False), extra_budget=step.get('extra_budget', 0))
    functions = {'prepare-free-action': e.prepare_free_action, 'prepare-policy': e.prepare_policy,
                 'prepare-opposition': e.prepare_opposition, 'defer-free-action': e.defer_free_action,
                 'request-modifier': e.request_modifier}
    return functions[command](state, payload)


def run(state, stage, request, e=engine):
    """Pure in-memory transaction. Receipt and effects are saved together by execute()."""
    e.require(stage in STAGES, '변경 단계 오류')
    e.require(isinstance(request, dict), '요청 객체 필요')
    ident = request.get('id')
    e.require(isinstance(ident, str) and bool(ident.strip()), '재시도 식별자 id 필요')
    fingerprint = e.digest({'stage': stage, 'request': request})
    old = state.get('workflow_receipts', {}).get(ident)
    if old is not None:
        e.require(old['fingerprint'] == fingerprint, '같은 요청ID의 내용 변경 금지')
        return state, {'replayed': True, **old}
    e.require(type(request.get('expected_revision')) is int and
              request['expected_revision'] == state['revision'], '원장 revision 불일치')
    if 'generation_context_ref' in request:
        e.dependency('사건반복검수').validate_context_ref(state, request['generation_context_ref'], e)
    steps = request.get('steps')
    if stage == 'concept' and 'items' in request:
        e.require(not steps and isinstance(request['items'], list) and bool(request['items']), 'concept items/steps 중 하나만 필요')
        steps = []
        for raw in request['items']:
            item = shared_item(raw, e)
            sid = item['slot_id']
            steps.append({'command': 'review-event-concept', 'input': {**item['review'], 'slot_id': sid}})
            steps.append({'command': 'freeze-situation', 'input': {'slot_id': sid, 'situation': item['situation']}})
    e.require(isinstance(steps, list) and bool(steps), '비어 있지 않은 steps 필요')
    for step in steps:
        e.require(isinstance(step, dict) and step.get('command') in STAGES[stage], '단계 밖 명령 금지')
    guide = e.dependency('실행안내')
    errors = guide.concept_issues(state, request) if stage == 'concept' else []
    for index, step in enumerate(steps):
        errors.extend(guide.step_issues(state, step, f'steps[{index}]', api(e)))
        if step['command'] in ('publish', 'prepare-free-action'):
            try:
                body = assembled(state, step['command'], step.get('input'), e)
                errors.extend(guide.publication_issues(state, body.get('payload', body), f'steps[{index}].input', api(e)))
            except (ValueError, KeyError, TypeError) as exc:
                errors.append(guide.issue(f'steps[{index}].input', str(exc), '고정 입력과 입력틀을 확인한다.'))
    require_inputs(errors)
    result = copy.deepcopy(state)
    for index, step in enumerate(steps, 1):
        try:
            result = apply_step(result, step, e)
        except WorkflowInputError:
            raise
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f'{stage} 항목 {index} ({step["command"]}) 실패·전체 저장 안 함: {exc}') from exc
    receipt = {'fingerprint': fingerprint, 'stage': stage, 'quarter': result['quarter_index'],
               'revision': result['revision'] + 1, 'commands': [s['command'] for s in steps]}
    def remember(s):
        s.setdefault('workflow_receipts', {})[ident] = receipt
        if stage == 'concept':
            for raw in request.get('items', []):
                if 'source' in raw:
                    item = shared_item(raw, e)
                    e.require('design' in item, '공통 초안 설계 필요')
                    slot = next(row for row in s['schedule'] if row['id'] == item['slot_id'])
                    slot['shared_draft'] = {'source': copy.deepcopy(item['source']), 'design': copy.deepcopy(item['design'])}
    result = e.atomic(result, 'workflow:' + ident, remember)
    return result, {'replayed': False, **receipt}


def view(state, *, drafts=False, generation=False, e=engine):
    query = e.dependency('운영조회')
    out = {'plan': query.plan_view(state)}
    if generation:
        out['generation_context'] = e.dependency('사건반복검수').context(state)
        out.update(e.dependency('실행안내').next_steps(state, api(e)))
    if drafts:
        attach_drafts(out, state, [row['id'] for row in state['schedule']], e)
    return out


def execute(path, stage, request, e=engine):
    path = e.safe_path(path)
    # Only changing stages acquire the existing writer lock. Context/design never write.
    if stage == 'context':
        state = e.read_state(path)
        out = view(state, generation=True, e=e)
        out['history_candidates'] = e.history_candidates(state)
        query = e.dependency('운영조회')
        if request.get('selections'):
            out['selections'] = [query.event_view(state, row['event'], row.get('choice'))
                                 for row in request['selections']]
            fields = request.get('capacity_field_ids', [])
            e.require(isinstance(fields, list) and all(type(fid) is int for fid in fields), 'capacity_field_ids 정수 목록 필요')
            fields = list(set(fields + [choice['field_id'] for selection in out['selections'] for choice in selection['choices']]))
            out['capacities'] = query.capacities_view(state, '조선', fields)
            if request.get('full_response') is True:
                out['capacities'] = query.capacities_view(state, '조선')
        return compact_response(out, stage, request, e)
    if stage == 'preflight':
        state = e.read_state(path)
        guide = e.dependency('실행안내')
        errors = guide.concept_issues(state, request)
        for index, step in enumerate(request.get('steps', [])):
            errors.extend(guide.step_issues(state, step, f'steps[{index}]', api(e)))
            if step['command'] in ('publish', 'prepare-free-action'):
                try:
                    body = assembled(state, step['command'], step.get('input'), e)
                    errors.extend(guide.publication_issues(state, body.get('payload', body), f'steps[{index}].input', api(e)))
                except (ValueError, KeyError, TypeError) as exc:
                    errors.append(guide.issue(f'steps[{index}].input', str(exc), '고정 입력과 입력틀을 확인한다.'))
        if request.get('expected_revision') != state['revision']:
            errors.append(guide.issue('expected_revision', '원장 revision 불일치', '최신 응답의 revision으로 입력을 다시 준비한다.'))
        return dict(valid=not errors, errors=errors, state_changed=False, revision=state['revision'])
    if stage == 'design':
        state = e.read_state(path)
        e.require(request.get('expected_revision') == state['revision'], '원장 revision 불일치')
        items = request.get('items')
        e.require(isinstance(items, list) and bool(items), '설계 items 필요')
        checks = [checked_design(state, assembled(state, 'publish', item, e), e) for item in items]
        return {'valid': all(c['valid'] for c in checks), 'checks': checks, 'state_changed': False}
    with path.with_suffix(path.suffix + '.lock').open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        state = e.read_state(path)
        result, receipt = run(state, stage, request, e)
        designs = []
        errors = []
        if stage == 'concept':
            for index, raw in enumerate(request.get('items', [])):
                item = shared_item(raw, e)
                if 'design' in item:
                    design = assembled(result, 'publish', {**item['design'], 'slot_id': item['slot_id']}, e)
                    check = checked_design(result, design, e, reuse=True)
                    errors.extend(design_errors(check, f'items[{index}].design'))
                    designs.append((design, check))
        require_inputs(errors)
        # Build responses before saving: a bad draft must not hide a committed transition.
        out = view(result, generation=stage in ('prepare', 'concept'), e=e)
        slots = request.get('draft_slots')
        if slots is None:
            ready_stages = e.dependency('실행안내').DRAFT_STAGES
            slots = [row['id'] for row in result['schedule']
                     if stage in ('prepare', 'concept') and row.get('person_field_version') == 2
                     and row.get('generation_stage') in ready_stages]
        attach_drafts(out, result, slots, e)
        if stage == 'prepare':
            out['history_candidates'] = e.history_candidates(result)
        if designs:
            out['design_checks'] = [check for _, check in designs]
        if stage == 'resolve':
            out['results'] = [e.dependency('운영조회').result_view(result, s['event'])
                              for s in request['steps']
                              if any(r['id'] == s['event'] for r in result['results'])]
        out = compact_response({'receipt': receipt, 'output_status': 'deferred', **out}, stage, request, e, state=result)
        if not receipt['replayed']:
            e.save_state(path, result, state['revision'])
        # save_state may compact bookkeeping. Bind successful checks to the saved snapshot too.
        for design, check in designs:
            remember_design(design_key(result, design, e), check)
        return out


def finish(path, request, e=engine):
    """No game transitions here: retries only regenerate output and finish Git backup."""
    path = e.safe_path(path)
    state = e.read_state(path)
    e.require(type(request.get('expected_revision')) is int and
              request['expected_revision'] == state['revision'], '마감 revision 불일치')
    backup = request.get('backup')
    root = e.ROOT.parent.resolve()
    if backup is not None:
        e.require(path.resolve() == (e.ROOT / '실행원장.json').resolve(), '별도 원장의 Git 백업 금지')
        e.require(isinstance(backup, dict) and type(backup.get('push', False)) is bool, 'backup 형식 오류')
        files = backup.get('files')
        e.require(isinstance(files, list) and bool(files), '명시적 백업 파일 목록 필요')
        for name in files:
            e.require(isinstance(name, str) and bool(name) and not Path(name).is_absolute(), '저장소 상대 파일 경로 필요')
            target = (root / name).resolve()
            e.require(target.is_relative_to(root) and target.is_file() and
                      '왕실.md' not in target.parts and '.git' not in target.parts and
                      '왕실.md' not in Path(name).parts, '보호 경로·디렉터리·외부 파일 백업 금지')
        e.require(isinstance(backup.get('message'), str) and bool(backup['message'].strip()), '커밋 메시지 필요')
    with path.with_suffix(path.suffix + '.lock').open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        state = e.read_state(path)
        e.require(state['revision'] == request['expected_revision'], '마감 중 revision 변경')
        renderer = e.dependency('표준출력')
        renderer.write_views(state, path.parent)
        # deliver_report below verifies the generated files once before remote verification.
        if backup is not None:
            def git(*args):
                proc = subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, timeout=60)
                e.require(proc.returncode == 0, 'Git 작업 실패: ' + args[0])
                return proc.stdout
            # Never sweep unrelated staged work into this commit.
            staged = git('diff', '--cached', '--name-only', '-z', '--', '.',
                         ':(exclude)**/왕실.md', ':(exclude)왕실.md').split('\0')
            e.require(all(not name or name in files for name in staged), '다른 작업의 staged 변경 존재')
            git('add', '--', *files)
            if git('diff', '--cached', '--name-only', '-z', '--', *files):
                git('commit', '-m', backup['message'], '--only', '--', *files)
            if backup.get('push'):
                git('push', 'origin', 'HEAD')
        # deliver itself checks views and actual remote HEAD; no separate ls-remote call.
        return {'revision': state['revision'], 'report': renderer.deliver_report(state, path.parent)}


def execute_with_finish(path, stage, request, e=engine):
    if 'finish' in request:
        e.require(stage in STAGES and isinstance(request['finish'], dict), '변경 단계의 finish 객체 필요')
    out = execute(path, stage, request, e)
    if 'finish' in request:
        revision = out['plan']['revision']
        e.require(revision == out['receipt']['revision'], '이후 작업 진행됨·현재 revision으로 마감 별도 요청 필요')
        out['finish'] = finish(path, {**request['finish'], 'expected_revision': revision}, e)
        if request.get('full_response') is not True:
            # The final report already contains the user-visible events/results. Send it once.
            out = {'receipt': out['receipt'], 'output_status': 'updated',
                   'plan': {key: out['plan'][key] for key in ('revision','phase','cash','royal_used','year','quarter') if key in out['plan']},
                   'finish': out['finish']}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['context', 'drafts', 'preflight', 'design', 'capacity-review', *STAGES, 'finish'])
    parser.add_argument('--state', default=str(ROOT / '실행원장.json'))
    parser.add_argument('--input')
    args = parser.parse_args()
    request = json.loads(engine.safe_path(args.input).read_text()) if args.input else {}
    if args.stage == 'capacity-review':
        state = engine.read_state(args.state)
        out = engine.dependency('역량요청검토').review(state, request, api(engine), final=True)
    elif args.stage == 'drafts':
        state = engine.read_state(args.state)
        ids = request.get('slots')
        engine.require(isinstance(ids, list) and bool(ids), 'slots 목록 필요')
        out = {'revision': state['revision'], **engine.dependency('실행안내').next_steps(state, api(engine))}
        attach_drafts(out, state, ids, engine)
    elif args.stage == 'finish':
        out = finish(args.state, request)
    else:
        out = execute_with_finish(args.state, args.stage, request)
    if args.stage == 'drafts':
        out = compact_response(out, args.stage, request)
    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    return 1 if out.get('valid') is False else 0


def cli():
    try:
        return main()
    except WorkflowInputError as exc:
        print(json.dumps(dict(valid=False, error='workflow_input', state_changed=False,
                              errors=exc.errors), ensure_ascii=False, indent=2, default=str))
        return 1
    except (ValueError, KeyError, TypeError) as exc:
        # A finish error can follow a successful save. Never claim rollback here.
        print(json.dumps(dict(valid=False, error='workflow_validation', message=str(exc),
            next_action='수정 전 현재 단계와 revision을 확인한다. 저장된 변경은 같은 ID로 재요청하고, 마감 오류는 finish만 재시도한다.'),
            ensure_ascii=False, indent=2, default=str))
        return 1


if __name__ == '__main__':
    sys.exit(cli())
