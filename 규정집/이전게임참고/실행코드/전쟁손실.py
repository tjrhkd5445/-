"""전술별 6등급 손실률. 분모와 회복·진군 규칙은 별도 유지한다."""
GRADES=('초실패','대실패','실패','성공','대성공','초성공')
REVERSE=dict(zip(GRADES,reversed(GRADES)))


def active(state):
    rule=state.get('rules',{}).get('war_tactical_casualties')
    return bool(rule and state['period']['turn']>=rule['effective_from_turn'])


def movement_grade(grade):
    return {'초실패':'대실패','초성공':'대성공'}.get(grade,grade)


def rates(state,project,attacker_grade,tactic):
    if not active(state):
        return list(state['rules']['war_manpower']['battle_rates'][attacker_grade])
    if not tactic or tactic.get('key') not in state['rules']['war_tactical_casualties']['profiles']:
        raise ValueError('전술별 손실률에는 신중/균형/돌파 지정 필요')
    player_attacks=project.get('attacker_side','player')=='player'
    player_grade=attacker_grade if player_attacks else REVERSE[attacker_grade]
    pair=state['rules']['war_tactical_casualties']['profiles'][tactic['key']][player_grade]
    return list(pair if player_attacks else reversed(pair))


def description(state):
    if not active(state):
        return '전투손실은 양측 중 적은 교전 병력 기준. 공격/방어: 대실패12/1%, 실패7/3%, 성공3/7%, 대성공1/12%. 전술·험지 손실률 가감 없음.'
    rule=state['rules']['war_tactical_casualties']
    profiles=[]
    for key,name in [('cautious','신중'),('balanced','균형'),('bold','돌파')]:
        profiles.append(name+': '+ ' · '.join(f'{g} {rule["profiles"][key][g][0]}/{rule["profiles"][key][g][1]}%' for g in GRADES))
    return '전투손실은 양측 중 적은 실제 교전 병력 기준·소수 버림. 아군/적군 손실률 — '+' / '.join(profiles)
