"""사용자가 활성화한 자동 적자·음수 시작 턴 무료 선택 정책. 과거 결과는 변경하지 않는다."""
import copy

def active(state):
    return state.get('cash_spending_policy', {}).get('version') == 1


def blocked(state, e):
    if active(state):return state['quarter_index'] in state['cash_spending_policy'].get('negative_quarters', [])
    return e.num(state['cash']) < 0


def begin_turn(state, e):
    if active(state) and state.get('phase') == 'open' and e.num(state['cash']) < 0:
        quarters=state['cash_spending_policy'].setdefault('negative_quarters', [])
        if state['quarter_index'] not in quarters:quarters.append(state['quarter_index'])


def spending(choice, e):
    spec=choice.get('project_spec', {})
    if e.num(choice.get('cash_cost', 0)) > 0:return True
    if any(e.num(v) > 0 for v in spec.get('cash', {}).values()):return True
    return any(x.get('kind') == 'cash' and e.num(x.get('delta', 0)) < 0
               for table in (choice.get('effects_by_grade', {}), spec.get('completion_effects_by_grade', {}))
               for effects in table.values() for x in effects)


def validate(state, choice, e):
    if not active(state) or not blocked(state, e):return
    choice=copy.deepcopy(choice)
    if choice.get('cost_profile'):e.apply_cost_profile(choice)
    e.require(not spending(choice, e), '현금 음수인 턴: 유료 선택지 금지·작성 단계로 돌아가 실제 무료 조치로 다시 설계·검수 필요')
    spec=choice.get('project_spec', {})
    e.require(spec.get('project_type') != 'construction' and not spec.get('facility_capacity') and not spec.get('public_facility'),
              '현금 음수인 턴: 시설 구축 비용을 0으로 바꾸어 우회할 수 없음·무료 운영안으로 재설계 필요')


def preflight(state, choices, e, *, extra_budget=0):
    if not active(state):return False
    if blocked(state, e):
        e.require(extra_budget == 0, '현금 음수인 턴: 추가예산 지출 금지')
        for choice in choices:validate(state, choice, e)
        return False
    return True


def record(state, before, key, e):
    """포괄 승인으로 실제 발생한 적자만 기록한다. 새 현금·융자를 생성하지 않는다."""
    if not active(state):return
    after=e.num(state['cash'])
    if after < e.num(state.get('authorized_cash_floor', 0)):
        state.setdefault('automatic_cash_overdrafts', []).append({'source':key,'quarter':state['quarter_index'], 'before':e.num(before),'after':after,
            'player_text':state['cash_spending_policy']['player_text']})
        state['authorized_cash_floor']=after
