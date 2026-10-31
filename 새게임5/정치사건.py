"""국무·정치조정의 신규 분기와 쟁점 기록. 서술 생성·판정은 하지 않는다."""
import copy
import json
import random
from pathlib import Path

RULE = json.loads(Path(__file__).with_name('정치사건규칙.json').read_text())


def is_political(slot):
    return slot.get('political_category') == 'political' and slot.get('political_event_version') == RULE['version']


def context(state):
    factions = state['factions']
    ranked = sorted((float(v) for v in factions.values()), reverse=True)
    gap = ranked[0] - ranked[1]
    return {'factions': {name: {'score': value, 'band': next(label for low, label in reversed(RULE['influence_bands']) if float(value) >= low)} for name, value in factions.items()},
            'gap': gap, 'balance': next(label for low, label in reversed(RULE['gap_bands']) if gap >= low),
            'open_issues': [copy.deepcopy(x) for x in state.get('political_issues', {}).values() if x['status'] != '해소'],
            'action_examples': copy.deepcopy(RULE['actions'])}


def draw(state, slot):
    if slot.get('political_event_version') != RULE['version'] or slot.get('primary_field_id') != RULE['field_id']:
        return
    rng = random.Random(f'{state["seed"]}:political-category-v1:{state["quarter_index"]}:{slot["id"]}')
    slot['political_category'] = 'administrative' if rng.randrange(100) < RULE['weights']['administrative'] else 'political'
    if is_political(slot):
        slot['political_context'] = context(state)


def hydrate(event, slot, e):
    e.require(is_political(slot) and slot['generation_stage'] == 'awaiting_political_action', '정치 사건 상황 고정 후 자유행동 공개 필요')
    out = copy.deepcopy(event)
    fixed = {'type': slot['drawn_type'], 'field_ids': slot['field_ids'], 'reporter_id': slot['reporter_id'],
             'situation': slot['situation'], 'situation_hash': slot['situation_hash'],
             'speech': slot['situation']['problem'], 'stakeholder_review': slot['situation']['stakeholders'],
             'political_event_version': RULE['version']}
    for key, value in fixed.items():
        e.require(key not in out or out[key] == value, '정치 사건 고정 입력 변경 금지: ' + key)
        out[key] = copy.deepcopy(value)
    return out


def register_issue(state, draft, e):
    issue = copy.deepcopy(draft.get('political_issue'))
    required = ('id', 'title', 'basis', 'participants', 'demands', 'conflict', 'current_action', 'resolution_condition', 'visibility', 'execution_basis', 'status')
    e.require(isinstance(issue, dict) and all(k in issue for k in required), '정치 쟁점의 근거·참여자·요구·충돌·행동·해소조건·공개범위·실행기반 필요')
    e.require(all(e.text(issue[k]) for k in required if k not in ('participants', 'execution_basis')), '정치 쟁점 문자열 누락')
    e.require(isinstance(issue['participants'], list) and issue['participants'] and all(e.text(x) for x in issue['participants']), '구체 참여자 필요·파벌 전체/일부 구분')
    e.require(isinstance(issue['execution_basis'], list) and all(e.text(x) for x in issue['execution_basis']), '실행 기반 목록 필요')
    e.require(issue['status'] in RULE['issue_statuses'] and issue['status'] != '해소', '공개할 쟁점 상태 필요')
    issues = state.setdefault('political_issues', {})
    prior = issues.get(issue['id'])
    e.require(prior is None or prior['status'] != '해소', '해소된 쟁점 재사용 금지·새 쟁점으로 작성')
    issue['history'] = copy.deepcopy(prior.get('history', [])) if prior else []
    issue['history'].append({'quarter': state['quarter_index'], 'event_id': draft['id'], 'status': issue['status'], 'action': issue['current_action']})
    issues[issue['id']] = issue
    draft['political_issue_id'] = issue['id']
    # 비공개 참여자와 모의는 내부 쟁점에만 보관하고 공개 초안에서 분리한다.
    draft.pop('political_issue', None)


def update_issue(state, payload, e):
    def action(s):
        issue = s.get('political_issues', {}).get(payload['id'])
        e.require(issue is not None and e.text(payload.get('reason')), '기존 정치 쟁점과 상태 변경 근거 필요')
        e.require(payload.get('status') in RULE['issue_statuses'] and e.text(payload.get('current_action')), '정치 쟁점 상태·현재 행동 필요')
        e.require(issue['status'] != '해소', '해소 쟁점 재개는 새 사건에서 새 쟁점으로 작성')
        issue.update(status=payload['status'], current_action=payload['current_action'])
        issue['history'].append({'quarter': s['quarter_index'], **copy.deepcopy(payload)})
    return e.atomic(state, 'update-political-issue:' + payload['id'], action)
