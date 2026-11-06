"""확정된 이전 총량을 임의 개수 파벌에 분배한다. 난수·파일·원장 변경 없음."""
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from fractions import Fraction

UNIT = Decimal('0.01')


def number(value):
    if isinstance(value, bool):
        raise ValueError('파벌 이전 수치는 bool 불가')
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError('파벌 이전 숫자 필요') from exc
    if not result.is_finite() or result < 0:
        raise ValueError('파벌 이전 수치는 유한한 0 이상 값 필요')
    return result


def weights(donors):
    """문자열 목록은 균등, {파벌: 양수 가중치}는 비례 분담."""
    if isinstance(donors, list):
        if not all(isinstance(d, str) and d for d in donors) or len(set(donors)) != len(donors):
            raise ValueError('분담 파벌은 중복 없는 이름 목록 필요')
        donors = dict.fromkeys(donors, 1)
    if not isinstance(donors, dict) or not donors or not all(isinstance(d, str) and d for d in donors):
        raise ValueError('하나 이상의 분담 파벌 필요')
    result = {d: number(w) for d, w in donors.items()}
    if any(w == 0 for w in result.values()):
        raise ValueError('분담 가중치는 양수 필요')
    return result


def allocate(factions, receiver, donors, total):
    """최대잔여법으로 0.01 단위 배분 후 보유량 한도 적용. 부족분 재분배 없음.

    잔여가 같으면 파벌명 정렬순으로 배분하여 입력 순서에 영향받지 않는다.
    반환된 actual_total만 수혜자에게 가산하면 총합이 보존된다.
    """
    shares = weights(donors)
    if receiver not in factions or receiver in shares or any(d not in factions for d in shares):
        raise ValueError('수혜·분담 파벌은 등록된 서로 다른 파벌 필요')
    available = {d: number(factions[d]) for d in shares}
    number(factions[receiver])
    requested = number(total)
    units = int((requested / UNIT).to_integral_value(rounding=ROUND_DOWN))
    weight_sum = sum((Fraction(w) for w in shares.values()), Fraction(0))
    quotas = {d: units * Fraction(w) / weight_sum for d, w in shares.items()}
    counts = {d: q.numerator // q.denominator for d, q in quotas.items()}
    remainder = units - sum(counts.values())
    for donor in sorted(shares, key=lambda d: (-(quotas[d] - counts[d]), d))[:remainder]:
        counts[donor] += 1
    planned = {d: Decimal(counts[d]) * UNIT for d in shares}
    amounts = {d: min(planned[d], available[d]) for d in shares}
    return {'receiver': receiver, 'requested_total': requested,
            'planned': planned, 'amounts': amounts,
            'actual_total': sum(amounts.values(), Decimal(0))}
