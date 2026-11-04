"""대사 작성 전 구상 검수. 의미 판단은 진행자, 범위·순서·동일구조 검사는 코드가 담당한다."""
import copy
import hashlib
import json
from pathlib import Path

REFERENCE=Path(__file__).resolve().parents[1]/'규정집'/'소재행동참고표.md'
FEATURES=('actor','issue','obstruction','resolution')


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def recent(state):
    q=state['quarter_index']
    return [copy.deepcopy(r) for r in state.get('recent_event_concepts',[]) if q-9<=r['quarter']<=q]


def context(state):
    reference=REFERENCE.read_text()
    rows=recent(state)
    return {'reference':reference,'reference_hash':digest(reference),'window_turns':10,
            'recent_concepts':rows,'comparison_hash':digest(rows),
            'difficulty_observation':difficulty_observation(state,rows),
            'notice':'내부 전용: 추첨 후 짧은 구상만 검수하고 통과 뒤 대사·선택지 작성. 의미상 반복은 진행자가 판단한다.'}


def context_ref(view):
    # Include observations/notices too: an acknowledgement must identify the complete view.
    return {**{k:view[k] for k in ('reference_hash','comparison_hash')}, 'context_hash':digest(view)}


def validate_context_ref(state, ref, e):
    e.require(isinstance(ref,dict) and set(ref)=={'reference_hash','comparison_hash','context_hash'},
              '공통 생성자료 참조 형식 오류·원문 재조회 필요')
    e.require(ref==context_ref(context(state)), '공통 생성자료 참조 불일치·최신 원문 재조회 필요')


def structure(concept):
    # 상대 명칭만 바꾸는 우회를 막는다. 의미가 같은 다른 표현은 진행자가 검수한다.
    return tuple(''.join(concept[k].split()).casefold() for k in ('issue','obstruction','resolution'))


def remember_event(state,event):
    """기존/지정 사건은 내용 변경 없이 짧은 비교용 요약만 보관한다."""
    q=event.get('quarter',state['quarter_index'])
    if not state['quarter_index']-9<=q<=state['quarter_index']:return
    rows=recent(state)
    sid=event['slot_id']
    existing=next((r for r in rows if r['slot_id']==sid and r['quarter']==q),None)
    if existing is not None:
        existing['difficulty_summary']=difficulty_summary(event)
        state['recent_event_concepts']=rows
        return
    situation=event.get('situation') or {}
    actors=situation.get('stakeholders') or event.get('stakeholder_review') or []
    actor=actors[0] if actors else {}
    opponent=event.get('opponent') or {}
    choices=event.get('choices') or []
    resolutions=[]
    for choice in choices:
        response=choice.get('response',{})
        resolutions.append((response.get('action') if isinstance(response,dict) else None) or choice.get('title',''))
    concept={'actor':opponent.get('name') or actor.get('actor') or '정책 이해관계자',
             'issue':event.get('title') or situation.get('stakes') or '기존 현안',
             'obstruction':opponent.get('action') or actor.get('action') or situation.get('stakes') or '현안 개선 필요',
             'resolution':' / '.join(filter(None,resolutions)) or '자유행동 논의 대기'}
    # 원문 대사·선택지를 저장하지 않고 최대 180자의 구조 요약만 유지한다.
    concept={k:str(v)[:180] for k,v in concept.items()}
    rows.append({'slot_id':sid,'quarter':q,'field_id':(event.get('field_ids') or [None])[0],
                 'type':event.get('type'),'concept':concept,'difficulty_summary':difficulty_summary(event)})
    state['recent_event_concepts']=rows


def review(state,payload,e):
    def action(s):
        slot=e.dependency('사건생성절차').slot_for(s,payload['slot_id'],e)
        e.require(slot.get('generation_stage')=='awaiting_situation','추첨 완료 뒤 상황 작성 전 구상 검수 필요')
        view=context(s)
        e.require(payload.get('reference_hash')==view['reference_hash'],'생성 시작 때 소재·행동 참고표 전문을 읽어야 함')
        e.require(payload.get('comparison_hash')==view['comparison_hash'],'최근 10턴·이번 턴의 최신 구상으로 재비교 필요')
        concept=payload.get('concept',{})
        e.require(set(concept)==set(FEATURES) and all(isinstance(concept[k],str) and 0<len(concept[k].strip())<=180 for k in FEATURES),'상대·쟁점·저지/장애·해결 방향의 짧은 내부 구상 필요(각180자 이하)')
        repeated=payload.get('repeated_ids')
        e.require(isinstance(repeated,list) and not repeated,'의미상 반복 구상·상황 작성 전에 같은 추첨 조건 안에서 다시 구상')
        reason=payload.get('distinct_reason')
        e.require(isinstance(reason,str) and 0<len(reason.strip())<=500,'기존 구상과의 의미상 차이 검토 필요')
        if linkage_required(slot):validate_linkage(payload.get('field_linkage_reviews'),slot,e)
        if slot.get('difficulty_review_version')==1:
            validate_challenge(payload.get('challenge_review'),e)
        rows=[r for r in view['recent_concepts'] if r['slot_id']!=slot['id'] or r['quarter']!=s['quarter_index']]
        e.require(not any(structure(r['concept'])==structure(concept) for r in rows),'동일 갈등 구조 반복·상황 작성 전에 다시 구상')
        record={'slot_id':slot['id'],'quarter':s['quarter_index'],'field_id':slot['primary_field_id'],
                'type':slot['drawn_type'],'concept':copy.deepcopy(concept)}
        s['recent_event_concepts']=rows+[record]
        slot['concept_review']={'version':1,'concept':copy.deepcopy(concept),'reference_hash':view['reference_hash'],
                                'comparison_hash':view['comparison_hash'],'distinct_reason':reason}
        if linkage_required(slot):slot['concept_review']['field_linkage_reviews']=copy.deepcopy(payload['field_linkage_reviews'])
        if slot.get('difficulty_review_version')==1:slot['concept_review']['challenge_review']=copy.deepcopy(payload['challenge_review'])
    return e.atomic(state,'review-event-concept:'+payload['slot_id'],action)


def linkage_required(slot):
    return (slot.get('field_linkage_version')==1 and len(slot.get('field_ids',[]))==3
            and not (slot.get('drawn_type')=='actual_opposition' and slot.get('diplomacy_selection')))


def validate_linkage(rows,slot,e):
    e.require(isinstance(rows,list) and len(rows)==3,'세 분야 연결 검토 3건 필요')
    for number,(row,fid) in enumerate(zip(rows,slot['field_ids']),1):
        e.require(isinstance(row,dict) and row.get('number')==number and row.get('field_id')==fid,'연결 검토 분야·순서 불일치')
        for key in ('field_action','problem_resolution','direct_effect'):
            e.require(isinstance(row.get(key),str) and bool(row[key].strip()),'분야 기여·문제 해결·직접 성과 개별 검토 필요')
    e.require(len({tuple(row[k].strip() for k in ('field_action','problem_resolution','direct_effect')) for row in rows})==3,'세 안의 연결 근거 전체 복사 금지')


def validate_final_linkage(event,slot,e):
    if not linkage_required(slot):return
    concept=slot.get('concept_review',{})
    validate_linkage(concept.get('field_linkage_reviews'),slot,e)
    rows=[]
    for choice in event['choices']:
        row=choice.get('field_linkage_review',{})
        e.require(row.get('concept_review_hash')==digest(concept),'승인 구상 연결 검토 불일치')
        e.require(row.get('action_text')==choice['response']['action'] and row.get('speech_text')==choice['speech'],'최종 행동·대사 변경 후 연결 재검토 필요')
        rows.append(row)
    validate_linkage(rows,slot,e)


CHALLENGE_KEYS=('actual_obstacle','required_change','scope_alternatives','concentration_review')


def validate_challenge(review,e):
    e.require(isinstance(review,dict) and all(isinstance(review.get(k),str) and review[k].strip() for k in CHALLENGE_KEYS),'상황의 실제 장애·변화 규모·대안 범위·최근 난이도 편중 검토 필요')


def difficulty_summary(event):
    return [dict(number=c['number'],difficulty=c['requirement']['difficulty']) for c in event.get('choices',[]) if c.get('requirement',{}).get('difficulty')]


def difficulty_observation(state,rows):
    # 보관 원문은 읽지 않는다. 같은 분기/슬롯은 현재 공개 사건으로 갱신해 중복 집계를 막는다.
    samples={(r['quarter'],r['slot_id']):r.get('difficulty_summary',[]) for r in rows}
    q=state['quarter_index']
    for event in state.get('events',{}).values():
        if q-9<=event.get('quarter',q)<=q:samples[(event.get('quarter',q),event['slot_id'])]=difficulty_summary(event)
    counts={}
    for values in samples.values():
        for row in values:counts[row['difficulty']]=counts.get(row['difficulty'],0)+1
    return dict(choice_counts=counts,known_choices=sum(counts.values()),notice='최근10턴 중 현재 요약·공개 사건에 기록된 선택지만 집계. 미기록은 추정하지 않음. 관찰용이며 추첨·난이도 할당량·강제 분산에 사용 금지.')


def difficulty_review_template(requirement=None):
    return dict(requirement=copy.deepcopy(requirement),actual_obstacle=None,required_change=None,
                adjacent_comparison=None,self_strength_excluded=None,situation_hash=None,action_text=None)


def validate_difficulty(event,slot,e):
    if slot.get('difficulty_review_version')!=1:return
    validate_challenge(slot.get('concept_review',{}).get('challenge_review'),e)
    def check(owner,requirement,action):
        review=owner.get('difficulty_review',{})
        e.require(isinstance(review,dict) and review.get('requirement')==requirement,'난이도 검토 누락 또는 요구 수준 변경 후 재검토 필요')
        e.dependency('통합판정').level(requirement)
        for key in ('actual_obstacle','required_change','adjacent_comparison'):
            e.require(isinstance(review.get(key),str) and review[key].strip(),'실제 장애·변화 규모·인접 난이도 비교 근거 필요')
        e.require(review.get('self_strength_excluded') is True,'자국 역량·국정·왕권보정을 요구 난이도 근거에서 제외해야 함')
        e.require(review.get('situation_hash')==event.get('situation_hash') and review.get('action_text')==action,'상황·행동 변경 후 난이도 재검토 필요')
    for choice in event['choices']:
        action=choice['response']['action'];check(choice,choice.get('requirement'),action)
        if choice.get('mode')=='project':
            spec=choice['project_spec']
            check(spec,dict(difficulty=spec.get('completion_level'),reason=spec.get('completion_reason')),action)
    if event.get('opponent'):
        opponent=event['opponent'];check(opponent,opponent.get('requirement'),opponent['action'])
