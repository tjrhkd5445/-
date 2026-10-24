"""성장2안 참고 계산. 실제 성장 정산은 매년1분기(아직 미연결).

grow_quarter는 종전 분기환산의 읽기 전용 도구이며 실제 분기점수 갱신에 사용 금지.
턴 진행/원장/중복정산 관리는 하지 않는다.
"""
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


def make_effect(source_id, node_id, field, grade, completion_quarter, *,
                reward_kind="유료즉시", die_result=None, extra_burden="1"):
    """분기번호는 연속정수. 같은 사업 갱신은 호출자가 기존 효과를 교체해야 한다."""
    if not source_id or not node_id or type(completion_quarter) is not int:
        raise ValueError('사업/거점ID 및 정수 분기 필요')
    pp = number(RULE['fields'][field][grade])
    multiplier = reward_multiplier(grade, reward_kind, die_result, extra_burden)
    pp = str(pp*multiplier)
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


def reward_multiplier(grade, reward_kind, die_result=None, extra_burden="1"):
    """성공 후 보상만 추첨. 판정 성공확률은 변경하지 않는다."""
    if grade not in next(iter(RULE['fields'].values())):
        raise ValueError('등급 오류')
    if grade in ('실패', '대실패', '초실패'):
        return Decimal(1)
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


def opportunity_counts(records):
    """실제 성과판정 기록만 입력. 원장 저장/사건 편성은 호출자 담당."""
    seen, result = set(), {}
    for record in records:
        ident = record['opportunity_id']
        if not ident or ident in seen:
            raise ValueError('성장 기회ID 중복/누락')
        seen.add(ident)
        grade = record['grade']
        if grade not in next(iter(RULE['fields'].values())):
            raise ValueError('결과 등급 오류')
        targets = set()
        for target in record['targets']:
            key = (target['node_id'], target['field'])
            if not key[0] or key[1] not in RULE['fields']:
                raise ValueError('거점/분야 오류')
            targets.add(key)
        for key in targets:
            counts = result.setdefault(key, {'opportunities':0,'successes':0})
            counts['opportunities'] += 1
            counts['successes'] += int(grade in ('성공','대성공','초성공'))
    return result


def opportunity_priorities(node_ids, records):
    """0회인 분야도 포함한 검토 목록. 사건 추첨/역사 슬롯은 변경하지 않는다."""
    counts = opportunity_counts(records)
    return sorted((dict(node_id=node, field=field,
                        **counts.get((node,field), {'opportunities':0,'successes':0}))
                   for node in node_ids for field in RULE['fields']),
                  key=lambda row:(row['opportunities'],row['successes'],row['node_id'],row['field']))
