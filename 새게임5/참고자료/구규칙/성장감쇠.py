"""폐기된 구 감쇠 규칙의 참고 계산기. 활성2안/턴 처리에 사용 금지."""
import json
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from pathlib import Path


def signed_number(value):
    if isinstance(value, bool):
        raise ValueError('숫자 필요')
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError('숫자 필요') from exc
    if not result.is_finite():
        raise ValueError('유한한 숫자 필요')
    return result


def apply_node_change(score, raw_change, carry=0):
    before, raw, remainder = map(signed_number, (score, raw_change, carry))
    if before < 0 or not -1 < remainder < 1:
        raise ValueError('점수는0이상·잔여의 절댓값은1미만')
    rule = json.loads(Path(__file__).with_name('구성장규칙.json').read_text())
    factor = next(Decimal(b['factor']) for b in reversed(rule['legacy_bands']) if before >= b['min'])
    total = raw * factor + remainder
    delta = total.to_integral_value(rounding=ROUND_DOWN)
    after = max(Decimal(0), before + delta)
    residual = total-delta if after == before+delta else Decimal(0)
    return {'before': before, 'factor': factor, 'after': after,
            'actual_change': after-before, 'carry': residual}
