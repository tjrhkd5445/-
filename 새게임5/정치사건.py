"""정치조정 자유행동의 전환과 쟁점 기록. 서술 생성·판정은 하지 않는다."""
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
    if slot.get('political_coordination_version') == 1:
        if slot.get('core_effect') == 'political_coordination':
            slot['political_category'] = 'political'
            slot['political_context'] = context(state)
        return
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
             'political_event_version': slot['political_event_version']}
    if slot.get('political_coordination_version') == 1:
        fixed.update(political_coordination_version=1, core_effect='political_coordination', core_target=slot['core_target'])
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


def political_opposition(event):
    """정치 자유행동 또는 신규 정치 영향력 실제대항에만 적용."""
    return event.get('type')=='actual_opposition' and (bool(event.get('political_event_version')) or (event.get('choice_opportunity_version')==2 and event.get('core_effect')=='political_influence'))


def validate_alignment(state,event,e):
    if not political_opposition(event):return
    r=event.get('political_alignment_review')
    e.require(isinstance(r,dict) and r.get('version')==1,'정치 실제대항의 양측 이해·파벌 연결 검토 필요')
    a=r.get('initiator',{})
    e.require(all(isinstance(a.get(k),str) and a[k].strip() for k in ('name','interest','position','action')),'정치 실제대항의 추진 주체·이익·입장·행동 필요')
    e.require(a['name']!=event['opponent']['name'],'정치 실제대항 양측 주체 구분 필요')
    e.require(all(isinstance(r.get(k),str) and r[k].strip() for k in ('opponent_interest','conflict','affiliation_basis')),'대항측 이해·충돌 쟁점·소속 근거 필요')
    e.require(r.get('affiliation_faction')==event['opponent'].get('faction') and r.get('affiliation_faction') in state['factions'],'대항자 소속은 기존 상대 지원기반과 일치해야 함')
    target=r.get('transfer_faction')
    if target is None:
        e.require(not event.get('faction_transfer'),'이전 상대 근거 없이 명시 파벌 이전 금지')
    else:
        e.require(target in state['factions'] and all(isinstance(r.get(k),str) and r[k].strip() for k in ('faction_interest','transfer_basis')),'파벌의 실제 이해·승패에 따른 권한/조직통제/지지기반 이동 근거 필요')
        if event.get('faction_transfer'):e.require(event['faction_transfer']['other']==target,'명시 이전 상대는 검토한 파벌과 일치해야 함')
    if event.get('core_effect')=='political_influence':
        e.require(target is not None and target==event['opponent'].get('faction'),'정치 영향력 주효과는 추첨한 실제 상대 파벌로 이전해야 함')
        e.require(all(state['people'][c['proposer_id']]['faction']!=target for c in event.get('choices',[])),'정치 영향력 제안자는 이전 상대와 다른 파벌이어야 함')


def revise_opposition(state,payload,e):
    """명시 요청에 따라 미판정 정치 초안의 설명·연결만 보완한다."""
    def action(s):
        e.require(bool(payload.get('player_text','').strip()),'정치 초안 보완 사용자 지시 필요')
        d=next((d for d in s.get('event_drafts',[]) if d['id']==payload['id']),None)
        e.require(d is not None and d['quarter']==s['quarter_index'] and d['status']=='awaiting_player_free_action' and political_opposition(d),'현재 미판정 정치 실제대항 초안만 보완 가능')
        e.require(not d.get('choices') and d['id'] not in s['events'],'공개·판정·완성안 변경 금지')
        before=copy.deepcopy(d)
        d['political_alignment_review']=copy.deepcopy(payload['political_alignment_review']);validate_alignment(s,d,e)
        text=payload.get('speech',d['speech']);e.require(isinstance(text,str) and text.strip(),'사건 설명 필요')
        e.dependency('대사검수').validate_text(text)
        slot=next(x for x in s['schedule'] if x['id']==d['slot_id'])
        situation=copy.deepcopy(d['situation']);situation['problem']=text
        side=d['political_alignment_review']['initiator']
        actor=dict(actor=side['name'],interest=side['interest'],demand=side['position'],action=side['action'])
        if not any(x['actor']==actor['actor'] for x in situation['stakeholders']):situation['stakeholders'].append(actor)
        prepared=e.dependency('사건유형검수').prepare_situation(situation)
        for row in (slot,d):row.update(copy.deepcopy(prepared))
        d.update(speech=text,stakeholder_review=copy.deepcopy(situation['stakeholders']))
        d['free_action_origin']['political_alignment_review']=copy.deepcopy(d['political_alignment_review'])
        d.pop('player_hold',None);slot.pop('player_hold',None)
        issue=s.get('political_issues',{}).get(d.get('political_issue_id'))
        if issue:
            issue['conflict']=d['political_alignment_review']['conflict']
            issue['history'].append(dict(quarter=s['quarter_index'],action='양측 이해·소속/이전 상대 구분 보완',reason=payload['player_text']))
        s.setdefault('political_alignment_revisions',[]).append(dict(event_id=d['id'],quarter=s['quarter_index'],previous=before,player_text=payload['player_text']))
        e.require(d['opponent']==before['opponent'] and d['free_action_origin']['opponent_bonus']==before['free_action_origin']['opponent_bonus'],'실제 상대·행동·수행력 스냅샷 보존')
    return e.atomic(state,'revise-political-opposition:'+payload['id'],action)
