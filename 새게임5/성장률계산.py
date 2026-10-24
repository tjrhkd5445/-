"""성장2안 읽기 전용 계산. 턴 진행/원장/중복정산 관리는 하지 않는다."""
import json
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

RULE = json.loads(Path(__file__).with_name('성장규칙.json').read_text())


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


def make_effect(source_id, node_id, field, grade, completion_quarter):
    """분기번호는 연속정수. 같은 사업 갱신은 호출자가 기존 효과를 교체해야 한다."""
    if not source_id or not node_id or type(completion_quarter) is not int:
        raise ValueError('사업/거점ID 및 정수 분기 필요')
    pp = RULE['fields'][field][grade]
    return dict(source_id=source_id, node_id=node_id, field=field,
                annual_pp=pp, start=completion_quarter+1,
                end=completion_quarter+1+RULE['effect_duration_quarters'])


def grow_quarter(score, node_id, field, quarter, effects=(), base_rate=None):
    """end 분기는 제외. 같은 사업의 겹친 효과는 오류로 처리(이중 지급 방지)."""
    before = number(score)
    if before < 0 or type(quarter) is not int or field not in RULE['fields']:
        raise ValueError('유효한 점수/분야/분기 필요')
    annual = number(RULE['base_annual_rate'] if base_rate is None else base_rate)
    seen = set()
    for effect in effects:
        if effect['node_id'] != node_id or effect['field'] != field:
            continue
        if type(effect['start']) is not int or type(effect['end']) is not int or effect['start'] >= effect['end']:
            raise ValueError('효과 기간 오류')
        if effect['start'] <= quarter < effect['end']:
            if effect['source_id'] in seen:
                raise ValueError('동일 사업 효과 중복·기존 효과 교체 필요')
            seen.add(effect['source_id'])
            annual += number(effect['annual_pp'])/100
    if annual <= -1:
        raise ValueError('연간 성장률 -100% 이하 처리 미정')
    with localcontext() as ctx:
        ctx.prec = 40
        factor = (1+annual) ** Decimal('0.25')
        after = before*factor
        return dict(before=before, annual_rate=annual, quarterly_rate=factor-1,
                    after=after, actual_change=after-before)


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
