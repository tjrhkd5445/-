"""사건 분야와 성장 대상 연결 검토. 추천은 제한이 아니며 원장을 변경하지 않는다."""
import json
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_name('구형사건분야.json').read_text())
FIELDS = {item['id']: item for item in CATALOG['fields']}
PERSON_CATALOG=json.loads(Path(__file__).with_name('사건분야.json').read_text())
PERSON_FIELDS={item['id']:item for item in PERSON_CATALOG['fields']}
ALL_FIELDS={**FIELDS,**PERSON_FIELDS}
AVIATION_FIELDS={CATALOG['aviation_field_id'],*(f['id'] for f in PERSON_FIELDS.values() if f.get('requires_aviation'))}
POLICY = CATALOG['growth_link_policy']


def validate_growth_targets(event_field_ids, targets, *, aviation_introduced=False):
    """선택지의 성과 대상 검토. 효과 수치/DC/비용 공개 및 정산 검증은 별도 단계."""
    if not event_field_ids or any(type(i) is not int or i not in ALL_FIELDS for i in event_field_ids):
        raise ValueError('유효한 사건 분야 필요')
    if set(event_field_ids)&AVIATION_FIELDS and not aviation_introduced:
        raise ValueError('항공 도입 전 항공 사건 금지')
    recommended = {score for i in event_field_ids
                   for scores in ALL_FIELDS[i]['growth_recommendations'].values() for score in scores}
    result, seen = [], set()
    for target in targets:
        score, scope = target['score'], target['scope']
        if score in POLICY['local_scores']:
            if scope != 'node' or not isinstance(target.get('node_id'), str) or not target['node_id'].strip():
                raise ValueError('거점 성장 대상은 node 범위와 거점ID 필요')
            route = 'local_growth_v2'
        elif score in POLICY['central_scores']:
            if scope != 'central' or target.get('node_id') is not None:
                raise ValueError('중앙점수에 거점 배분/국가 재가산 금지')
            route = 'central_separate_rules'
        else:
            raise ValueError('국정점수가 아닌 자원/태도는 별도 효과로 공개')
        if score == '공군' and not aviation_introduced:
            raise ValueError('다른 사건 분야로 도입 전 공군 성장 우회 금지')
        if not isinstance(target.get('reason'), str) or not target['reason'].strip():
            raise ValueError('성과의 인과근거 공개 필요')
        key = (scope, target.get('node_id'), score)
        if key in seen:
            raise ValueError('같은 대상·분야 중복 지급 금지')
        seen.add(key)
        result.append(dict(target, recommended=score in recommended, growth_route=route))
    return result
