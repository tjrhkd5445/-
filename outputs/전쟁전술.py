"""승인 전술: 공통 전력 보정과 별도로 선택별 위험·진격을 적용한다."""
def select(state,event,choice=None):
    rule=state['rules'].get('war_tactics',{})
    if state['period']['turn']<rule.get('effective_turn',10**9):return None
    if choice is None:raise ValueError('전술 판정에는 선택안 필요')
    key=choice.get('war_tactic')
    if key not in rule['profiles']:raise ValueError('전쟁 선택지별 전술 사전 지정 필요')
    profile=dict(rule['profiles'][key],key=key)
    movement=state['rules'].get('war_two_stage_movement',{})
    if movement and state['period']['turn']>=movement['effective_from_turn']:
        import copy
        profile['outcomes']=copy.deepcopy(movement['profiles'][key])
    return profile

def outcome(tactic,grade):
    from 전쟁손실 import movement_grade
    if tactic is not None and grade in tactic['outcomes']:
        return tuple(tactic['outcomes'][grade])
    grade=movement_grade(grade)
    if tactic is None:
        return {'대실패':(-1,2),'실패':(0,1),'성공':(1,0),'대성공':(2,0)}[grade]
    return tuple(tactic['outcomes'][grade])

def assign(state,event):
    rule=state['rules'].get('war_tactics',{})
    if event.get('event_kind')!='war' or state['period']['turn']<rule.get('presentation_from_turn',10**9):return
    if event.get('completion_check') or event.get('event_type')=='completion':return
    for choice,key in zip(event['choices'],rule['future_choice_order']):
        choice.setdefault('war_tactic',key)
