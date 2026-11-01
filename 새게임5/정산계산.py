"""승인된 새 게임 재정 규칙의 읽기 전용 계산기. 원장·턴·파일을 갱신하지 않는다."""
import json
import importlib.util
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_spec=importlib.util.spec_from_file_location('facility_finance',ROOT/'공공시설수익.py')
FACILITY=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(FACILITY)


def public_facility_settlement(facilities,quarter_index):
    return FACILITY.settle(facilities,quarter_index)


def rules():
    return json.loads((ROOT / '1836조선재정추정.json').read_text())


def number(value, label):
    if isinstance(value, bool):
        raise ValueError(label + ': 숫자 필요')
    try:
        result = Decimal(str(value))
    except Exception as exc:
        raise ValueError(label + ': 숫자 필요') from exc
    if not result.is_finite() or result < 0:
        raise ValueError(label + ': 유한한 0 이상 값 필요')
    return result


def count(value, label):
    result = number(value, label)
    if result != result.to_integral_value():
        raise ValueError(label + ': 정수 인원/척수 필요')
    return result


def annual_tax(nodes, *, capacity_multiplier=1, base_multiplier=1):
    """동일 거점 중복을 거부하고 거점별 징수 병목을 합산한다."""
    coeff = rules()['taxation']['coefficients']
    total = Decimal(0)
    seen = set()
    for node in nodes:
        name = node['name']
        if name in seen:
            raise ValueError('거점 중복: ' + name)
        seen.add(name)
        scores = node['scores']
        base = (number(scores['농림수산'], '농림수산') / coeff['agriculture_divisor']
                + number(scores['산업'], '산업') / coeff['industry_divisor']
                + number(scores['상업'], '상업') / coeff['commerce_divisor'])
        capacity = number(scores['재정'], '재정') / coeff['finance_divisor']
        total += min(base*number(base_multiplier,'세원계수'), capacity*number(capacity_multiplier,'징수역량계수'))
    return total


def military_annual_cost(personnel, ships, *, army_grades=None, war=False):
    """전국 보유 또는 출전 전력의 연간 군사 유지비. 전투력 계수가 아니다."""
    policy = rules()['peace_upkeep']
    weights = policy['ship_cost_weights']
    if set(ships) - set(weights):
        raise ValueError('현재 유지비 미등록 함종')
    if army_grades is not None:
        if sum(army_grades.values())!=count(personnel,'육군 병력'):raise ValueError('등급별 실제 병력 합계 불일치')
        loader=importlib.util.spec_from_file_location('army_finance',ROOT/'육군훈련.py')
        training=importlib.util.module_from_spec(loader);loader.loader.exec_module(training)
        army_cost=training.annual_cost(army_grades,war=war)
    else:army_cost=count(personnel,'육군 병력')/policy['personnel_per_cash']
    return (army_cost
            + sum((count(ships.get(kind, 0), kind) * weight
                   for kind, weight in weights.items()), Decimal(0))
            / policy['ships_per_weighted_cash'])


def annual_upkeep(personnel, ships, administration, *, civil_multiplier=1, army_grades=None):
    policy = rules()['peace_upkeep']
    return military_annual_cost(personnel, ships,army_grades=army_grades) + number(administration, '행정') / policy['administration_per_cash'] * number(civil_multiplier,'일반행정비계수')


def war_quarter(*, cash, payment, personnel, ships, endurance,
                battle_loss=0, final_goal_completed=False, side='attacker', army_grades=None):
    """단일 전쟁의 분기 계산. 현금은 다른 거래/전쟁 배분 후 잔액을 입력한다.

    반복 호출은 미리보기일 뿐 지급이 아니다. 실제 턴 처리기는 전쟁ID/분기별
    중복 차단 및 다중 전선의 고유 전력 합산을 별도로 보장해야 한다.
    """
    if side not in ('attacker', 'defender') or type(final_goal_completed) is not bool:
        raise ValueError('공격/방어측 및 목표 완료 여부 확인 필요')
    policy = rules()['wartime_endurance']
    need = military_annual_cost(personnel, ships,army_grades=army_grades,war=True) / policy['annual_quarters']
    available = number(cash, '가용 현금')
    paid = number(payment, '지급액')
    if paid > need or paid > available:
        raise ValueError('필요 전비 또는 가용 현금 초과 지급 불가')
    shortfall = need - paid
    rate = shortfall / need if need else Decimal(0)
    result = dict(required=need, paid=paid, shortfall=shortfall,
                  shortfall_rate=rate, cash_after=available-paid)
    if side == 'defender':
        if endurance is not None or number(battle_loss, '전투 지속력 손실') != 0:
            raise ValueError('방어자 전용 지속력은 미설정')
        return dict(result, endurance_after=None, quarterly_loss=Decimal(0),
                    result='방어자 전비만 계산·지속력 규칙 없음')
    before = number(endurance, '공격자 지속력')
    after_battle = max(Decimal(0), before-number(battle_loss, '전투 지속력 손실'))
    # 기존 규칙: 전투 손실로 0이 되면 최종 목표 완료보다 패전이 우선.
    loss = Decimal(0)
    if after_battle == 0:
        after, outcome = after_battle, '방어자 승리'
    elif final_goal_completed:
        after, outcome = after_battle, '공격자 승리'
    else:
        loss = Decimal(policy['quarterly_base_loss']) + policy['shortfall_loss_multiplier'] * rate
        after = max(Decimal(0), after_battle-loss)
        outcome = '방어자 승리' if after == 0 else '진행 중'
    return dict(result, endurance_after=after, quarterly_loss=loss, result=outcome)


def preview(*, population_calculation=True):
    settings = json.loads((ROOT / '시작설정.json').read_text())
    nodes = json.loads((ROOT / '1836거점추정.json').read_text())['nodes']
    army = settings['military_initialization']
    if population_calculation:
        spec=importlib.util.spec_from_file_location('finance_population_preview',ROOT/'인구계산.py')
        population=importlib.util.module_from_spec(spec);spec.loader.exec_module(population)
        state={'countries':{'조선':{'nodes':{n['id']:n for n in nodes}}},'quarter_index':0}
        gross=population.annual_tax(state)
    else:gross=annual_tax(nodes)
    upkeep = annual_upkeep(army['personnel'], settings['naval_classification']['initial_ship_counts'],
                           sum(n['scores']['행정'] for n in nodes))
    return {'mode': '읽기 전용·실제 지급 없음', 'tax_formula':'인구 기반 현행' if population_calculation else '구형 min 공식·인구계산 미활성 호환', 'opening_cash': settings['treasury']['initial_cash'],
            'annual_gross_tax': gross, 'annual_upkeep': upkeep, 'annual_net_income': gross-upkeep,
            'war_example': war_quarter(cash=20, payment='0.25', personnel=30000,
                                       ships={'슬루프': 40}, endurance=100)}


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--legacy-tax',action='store_true',help='인구계산 미활성 기존 원장용 구식 초기 추정')
    args=parser.parse_args()
    print(json.dumps(preview(population_calculation=not args.legacy_tax), ensure_ascii=False, indent=2, default=str))
