"""운영용 성장 보정·보상배율·표시 계산. 실제 연간 정산은 표준운영.py에서 처리한다."""
import json
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

RULE = json.loads(Path(__file__).with_name('성장규칙.json').read_text())
CENTRAL_RULE = json.loads(Path(__file__).with_name('중앙성장규칙.json').read_text())


def number(value):
    if isinstance(value, bool):
        raise ValueError('유한 숫자 필요')
    try:
        value = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError('유한 숫자 필요') from exc
    if not value.is_finite():
        raise ValueError('유한 숫자 필요')
    return value


def make_effect(source_id, node_id, field, grade, completion_quarter, *,
                reward_kind="유료즉시", die_result=None, extra_burden="1"):
    """분기번호는 연속정수. 같은 사업 갱신은 호출자가 기존 효과를 교체해야 한다."""
    central=field in CENTRAL_RULE['scores']
    if not source_id or (not central and not node_id) or (central and node_id is not None) or type(completion_quarter) is not int:
        raise ValueError('사업/거점ID 및 정수 분기 필요')
    pp = number(CENTRAL_RULE['grade_annual_pp'][grade] if central else RULE['fields'][field][grade])
    multiplier = reward_multiplier(grade, reward_kind, die_result, extra_burden)
    pp = str(pp*multiplier)
    return dict(source_id=source_id, node_id=node_id, field=field,
                scope='central' if central else 'node', annual_pp=pp, start=completion_quarter+1,
                end=completion_quarter+1+(CENTRAL_RULE['effect_duration_quarters'] if central else RULE['effect_duration_quarters']))



def format_score(value, *, change=False):
    """표시 전용: 내부값은 변경하지 않고 소수 둘째 자리 사사오입."""
    from decimal import ROUND_HALF_UP
    value = number(value)
    if change and 0 < abs(value) < Decimal('0.005'):
        return ('+' if value > 0 else '−') + '0.01 미만'
    with localcontext() as ctx:
        ctx.prec = max(40, value.adjusted()+4)
        rounded = value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    if rounded == 0:
        rounded = abs(rounded)
    text = f'{abs(rounded):,.2f}'
    if rounded < 0:
        return '−'+text
    return ('+' if change and rounded > 0 else '')+text


def reward_multiplier(grade, reward_kind, die_result=None, extra_burden="1"):
    """성공 후 보상만 추첨. 판정 성공확률은 변경하지 않는다."""
    if grade not in next(iter(RULE['fields'].values())):
        raise ValueError('등급 오류')
    if grade in ('실패', '대실패', '초실패'):
        # 무료운영은 성공 보상과 실패 감소 모두 동일한 기본 배율.
        # 유료·장기의 보상 주사위와 추가희생은 실패에 적용하지 않는다.
        return number(RULE['reward_multipliers']['무료즉시']['base']) if reward_kind=='무료즉시' else Decimal(1)
    reward = RULE['reward_multipliers'][reward_kind]
    burden = number(extra_burden)
    if burden not in map(Decimal, RULE['reward_policy']['extra_burden_multipliers']):
        raise ValueError('사전 공개한 추가희생 배율 필요')
    sides = reward['die']
    if sides:
        if type(die_result) is not int or not 1 <= die_result <= sides:
            raise ValueError('유효한 보상 주사위값 필요')
        roll = die_result
    else:
        if die_result is not None:
            raise ValueError('즉시사업은 보상 주사위 없음')
        roll = 0
    return (Decimal(reward['base']) + roll*Decimal(reward['step']))*burden


def foreign_base_rate(country, field):
    rule = json.loads(Path(__file__).with_name('외국성장률.json').read_text())
    for item in rule['countries']:
        if item['country'] == country:
            return number(item['fields'][field]['annual_rate'])
    raise ValueError('등장 시 별도 추정할 국가·기준률 없음')


def foreign_central_base_rate(country, field):
    data=json.loads(Path(__file__).with_name('외국중앙성장률.json').read_text())
    for c in data['countries']:
        if c['country']==country and field in c['fields']:
            return number(c['fields'][field]['annual_rate'])
    raise ValueError('해당 외국 중앙점수 기준률 미정·자동 생성 금지')
