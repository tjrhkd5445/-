"""사건 종류·처리 단계별 판정 유형. 주사위는 호출자가 전달하며 여기서 추첨하지 않는다."""

def is_completion(event):
    return event.get('stage')=='project_completion' or event.get('effect_plan',{}).get('stage')=='project_completion'

def is_war(event):return event.get('event_kind')=='war'

def has_actual_opponent(event):
    return bool(event.get('actual_opponent') or event.get('actual_opponent_id') or event.get('has_actual_opponent') is True or event.get('interaction_type')=='actual_opposition')

def interaction_type(state,event,type_die=None):
    requested=event.get('interaction_type')
    if is_completion(event):
        if requested and requested!='nonopposed':raise ValueError('장기 완료는 비대항판정만 가능')
        return 'nonopposed'
    if event.get('event_kind')=='war_plan':raise ValueError('전쟁계획 정책경쟁 사건은 취소됨')
    if is_war(event):
        if requested and requested!='actual_opposition':raise ValueError('전쟁 사건은 적 상대 실제대항만 가능')
        return 'actual_opposition'
    if has_actual_opponent(event):
        if requested and requested!='actual_opposition':raise ValueError('실제 상대가 있는 사건은 협상·회피도 실제대항')
        return 'actual_opposition'
    if event.get('event_kind')=='history' and requested=='nonopposed':raise ValueError('역사 사건은 정책경쟁 또는 실제대항 적용')
    if requested:
        if requested not in ['policy_competition','actual_opposition','nonopposed']:raise ValueError('판정 유형 미등록')
        return requested
    if type(type_die) is not int or type_die not in (1,2):raise ValueError('정책경쟁/실제대항 선택용 D2 결과 필요')
    return 'policy_competition' if type_die==1 else 'actual_opposition'

def validate_interaction(state,event):
    """생성된 새 사건만 검수한다. 과거 원장에는 새 규칙을 소급하지 않는다."""
    kind=event.get('interaction_type')
    if event.get('event_kind')=='war_plan':raise ValueError('전쟁계획 정책경쟁 사건은 취소됨')
    if is_completion(event) or is_war(event) or has_actual_opponent(event):
        expected=interaction_type(state,{k:v for k,v in event.items() if k!='interaction_type'}) if is_completion(event) or is_war(event) else 'actual_opposition'
        if kind!=expected:raise ValueError('사건/단계 판정 유형 불일치: '+expected)
    elif event.get('event_kind')=='history':
        if kind not in ['policy_competition','actual_opposition']:raise ValueError('역사 사건의 판정 유형 필요')
    if not is_completion(event) and has_actual_opponent(event):
        for choice in event.get('choices',[]):
            if choice.get('interaction_type') not in (None,'actual_opposition') or choice.get('nonopposed') is True or '비대항' in str(choice.get('opposition','')):
                raise ValueError('실제 상대 사건의 협상·회피 선택지도 실제대항 표시 필요')
