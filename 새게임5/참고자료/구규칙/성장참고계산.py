"""구 분기복리·기회집계 참고 계산. 실제 턴 처리에서 호출하지 않는다."""
import importlib.util
from decimal import Decimal, localcontext
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('active_growth_reference',ROOT/'성장률계산.py')
active=importlib.util.module_from_spec(spec);spec.loader.exec_module(active)
RULE=active.RULE
number=active.number
make_effect=active.make_effect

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
