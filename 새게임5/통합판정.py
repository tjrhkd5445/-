"""신규 공개분의 1턴 기준 통합 판정. 기공개 relative-v1 계산은 변경하지 않는다."""
import copy
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RULE = json.loads((ROOT/'통합판정규칙.json').read_text())
GRADES = ('초실패', '대실패', '실패', '성공', '대성공', '초성공')
COEF = RULE['coefficients']


def finite(value):
    if isinstance(value, bool):
        raise ValueError('통합판정 수치는 유한한 숫자여야 함')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('통합판정 수치는 유한한 숫자여야 함')
    return value


def level(spec):
    if not isinstance(spec, dict) or not isinstance(spec.get('reason'), str) or not spec['reason'].strip():
        raise ValueError('통합 요구 수준의 난이도·배정 근거 필요')
    name = spec.get('difficulty')
    if name not in RULE['difficulty'] or set(spec) != {'difficulty', 'reason'}:
        raise ValueError('통합 요구 수준은 7단계 difficulty와 reason만 사용·중간 단계/중복 배율 금지')
    return RULE['difficulty'][name]


def completion_level(spec):
    return level({'difficulty': spec.get('completion_level'), 'reason': spec.get('completion_reason')})


def support(value):
    value = finite(value)
    magnitude = abs(value)
    knee = RULE['support_knee']
    return math.copysign(min(magnitude, knee)+max(0, magnitude-knee)/2, value)


def sigmoid(z):
    z = finite(z)
    if z >= 0:
        return 1/(1+math.exp(-z))
    x = math.exp(z)
    return x/(1+x)


def noise(kind):
    if kind == 'opposed':
        counts = Counter(a-b for a in range(1, 11) for b in range(1, 11))
    elif kind == 'completion':
        counts = Counter(range(1, 21))
    elif kind == 'nonopposed':
        counts = Counter(range(1, 11))
    else:
        raise ValueError('통합판정 분포 종류 오류')
    total = sum(counts.values())
    return counts, total


def cdf(x, kind):
    counts, total = noise(kind)
    return sum(weight*max(0, min(1, x-(value-.5))) for value, weight in counts.items())/total


def quantile(p, kind):
    counts, total = noise(kind)
    remaining = max(0, min(1, p))*total
    for value, weight in sorted(counts.items()):
        if remaining <= weight:
            return value-.5+remaining/weight
        remaining -= weight
    return max(counts)+.5


def distribution(z, kind):
    p = sigmoid(z)
    shift = -.5-quantile(1-p, kind)
    edges = (-9.5, -4.5, -.5, 4.5, 9.5) if kind == 'completion' else (-7.5, -3.5, -.5, 3.5, 7.5)
    cumulative = [0]+[cdf(x-shift, kind) for x in edges]+[1]
    return dict(zip(GRADES, (max(0, b-a) for a, b in zip(cumulative, cumulative[1:])))), shift


def sample(preview, die):
    sides = RULE['draw_sides']
    if type(die) is not int or not 1 <= die <= sides:
        raise ValueError('통합판정 추첨값 범위 오류')
    probabilities, shift = distribution(preview['advantage'], preview['distribution_kind'])
    u = min(math.nextafter(1., 0.), (die-.5)/sides)
    cumulative = 0.
    outcome = GRADES[-1]
    for grade, probability in probabilities.items():
        cumulative += probability
        if u < cumulative:
            outcome = grade
            break
    result = copy.deepcopy(preview)
    result.update(version=RULE['version'], draw=die, sides=sides,
                  z=quantile(u, preview['distribution_kind'])+shift,
                  grade=outcome, probabilities=probabilities)
    return result


def initial_country(country):
    domestic = json.loads((ROOT/'1836거점추정.json').read_text())
    foreign = json.loads((ROOT/'1836열강거점추정.json').read_text())
    central = json.loads((ROOT/'1836외교군종추정.json').read_text())
    nodes = domestic['nodes'] if country == '조선' else next((c['nodes'] for c in foreign['countries'] if c['country'] == country), None)
    scores = next((dict(c['scores']) for c in central['countries'] if c['country'] == country), None)
    if nodes is None or scores is None:
        raise ValueError('새 국가의 승인된 초기 기준 정본 필요: '+country)
    if country == '조선':
        scores['왕권'] = json.loads((ROOT/'시작설정.json').read_text())['initial_political_structure']['royal_authority']
    return nodes, scores


def anchor(basis, node_id, reference, e):
    nodes, central = initial_country(basis['country'])
    total_scores, initial_scores = {}, {}
    for field in basis['fields']:
        if field in e.LOCAL:
            total_scores[field] = sum(finite(n['scores'][field]) for n in nodes)
            if node_id is None:
                initial_scores[field] = total_scores[field]
            else:
                node = next((n for n in nodes if n['id'] == node_id), None)
                e.require(node is not None, '새 거점의 승인된 초기 기준 정본 필요')
                initial_scores[field] = finite(node['scores'][field])
        else:
            e.require(field in central, '국정 분야의 초기 기준 정본 필요: '+field)
            total_scores[field] = initial_scores[field] = finite(central[field])
    log_ratio = sum(math.log2(max(v, 1))-math.log2(max(finite(reference['fields'][f]['initial']), 1)) for f, v in initial_scores.items())/2
    return {'quarter': 0, 'country': basis['country'], 'node_id': node_id,
            'fields': list(basis['fields']), 'initial_scores': initial_scores,
            'initial_national_scores': total_scores,
            'national_bonus': sum(e.tier(v) for v in total_scores.values()),
            'log2_relative': log_ratio}


def power(state, basis, bonus, node_id, e, *, royal=0, budget=0, saved_anchor=None, reference=None):
    expert = sum(finite(v) for k, v in bonus['parts'].items() if k.endswith(' 역량'))
    political = sum(finite(v) for k, v in bonus['parts'].items()
                    if not k.endswith(' 역량') and k not in {basis['country']+' '+f for f in basis['fields']})
    country = state['countries'][basis['country']]
    values = {f: finite(country['nodes'][node_id]['scores'][f] if node_id is not None and f in e.LOCAL else e.score(state, basis['country'], f)) for f in basis['fields']}
    e.require(len(values) == 2, '서로 다른 두 국정 분야 필요')
    ref = reference or e.dependency('시대작업량').reference(state, basis, node_id)
    fixed = saved_anchor or anchor(basis, node_id, ref, e)
    e.require(fixed['country'] == basis['country'] and fixed['node_id'] == node_id and fixed['fields'] == list(basis['fields']), '1턴 기준점의 국가·범위·분야 변경 금지')
    relative = sum(math.log2(max(v, 1))-math.log2(max(finite(ref['fields'][f]['value']), 1)) for f, v in values.items())/2
    development = relative-fixed['log2_relative']
    advantage = (COEF['initial_national']*(fixed['national_bonus']-RULE['national_reference'])
                 +COEF['relative_development']*development+COEF['expert']*expert
                 +COEF['support']*(support(political)-RULE['support_reference'])
                 +COEF['royal']*finite(royal)+COEF['budget']*finite(budget))
    return {'base': math.exp(sum(math.log(max(v, 1)) for v in values.values())/2),
            'national_scores': values, 'expert': expert, 'political': political,
            'royal': finite(royal), 'budget': finite(budget), 'advantage': advantage,
            'development_log2': development, 'initial_anchor': fixed}


def capacity_power(bonus, royal=0):
    expert = sum(finite(v) for k, v in bonus['parts'].items() if k.endswith(' 역량'))
    return {'base': 100, 'national_scores': {}, 'expert': expert, 'political': 0,
            'royal': finite(royal), 'budget': 0,
            'advantage': COEF['completion_expert']*expert+COEF['agreed_start_royal']*finite(royal)}


def preview(z, kind, ours, opponent=None, requirement=0):
    probabilities, _ = distribution(z, kind)
    return {'version': RULE['version'], 'advantage': z, 'distribution_kind': kind,
            'ours': ours, 'opponent': opponent, 'requirement': requirement,
            'probabilities': probabilities}


def forecast(event, choice, ours=None):
    ours = ours or choice['relative_power']
    table = level(choice['requirement'])
    if event['type'] == 'project_start':
        return preview(ours['advantage']-table['completion'], 'completion', ours, requirement=table['completion'])
    opponent = None
    if event['type'] == 'actual_opposition':
        opponent = event['opponent']['relative_power']
    elif event['type'] == 'policy_competition' and choice['number'] != 1:
        opponent = event['relative_baseline_power']
    if opponent is not None:
        z = COEF['opposed_contrast']*(ours['advantage']-opponent['advantage'])-COEF['opposed_difficulty']*table['opposed']+COEF['opposed_tie']
        return preview(z, 'opposed', ours, opponent, table['opposed'])
    return preview(ours['advantage']+COEF['nonopposed_intercept']-table['nonopposed'], 'nonopposed', ours, requirement=table['nonopposed'])


def publication(state, record, slot, e):
    record['relative_rule'] = copy.deepcopy(RULE)
    record['relative_node_id'] = slot.get('node_id')
    workload = e.dependency('시대작업량')
    record['workload_rule'] = workload.snapshot()
    for choice in record['choices']:
        table = level(choice.get('requirement'))
        workload.attach(state, choice, record['relative_node_id'], e, force=True)
        choice['requirement_value'] = table['completion' if record['type'] == 'project_start' else 'nonopposed']
        if choice['mode'] == 'project':
            choice['project_spec']['completion_requirement'] = completion_level(choice['project_spec'])['completion']
        bonus = record['bonuses'][str(choice['number'])]
        choice['relative_power'] = capacity_power(bonus) if record['type'] == 'project_start' else power(state, choice['basis'], bonus, record['relative_node_id'], e, reference=choice['workload_reference'])
    if record['type'] == 'actual_opposition':
        opponent = record['opponent'];level(opponent.get('requirement'))
        node = None if opponent.get('country') else record['relative_node_id']
        workload.attach(state, opponent, node, e, force=True)
        opponent['requirement_value'] = level(opponent['requirement'])['opposed']
        fields = opponent.get('capacity_field_ids')
        e.require(isinstance(fields, list) and len(fields) == len(set(fields)), '상대 전문 역량 목록 명시·중복 금지')
        b = e.basis(state, opponent['basis'], record['field_ids'], faction_id=opponent.get('faction'), include_capacity=False)
        for fid in fields:
            row = e.dependency('인물분야').capacity(state, opponent['basis']['country'], fid)
            b['parts'][row['name']+' 역량'] = row['total']
        b['total'] = sum(b['parts'].values());record['opponent_bonus'] = b
        frozen = record.get('free_action_origin', {}).get('opponent', {}).get('relative_power') if record.get('political_event_version') else None
        if frozen is not None:
            record['opponent_bonus'] = copy.deepcopy(record['free_action_origin']['opponent_bonus'])
        opponent['relative_power'] = copy.deepcopy(frozen) if frozen is not None else power(state, opponent['basis'], b, node, e, reference=opponent['workload_reference'])
    elif record['type'] == 'policy_competition':
        main = record['choices'][0]
        record['relative_baseline_power'] = power(state, main['basis'], record['baseline_bonus'], record['relative_node_id'], e, reference=main['workload_reference'])
    for choice in record['choices']:
        choice['relative_forecast'] = forecast(record, choice)


def checked(record, e):
    e.require(record['relative_rule'] == RULE, '통합판정 공개 규칙 변경·재검수 필요')


def roleplay(preview_, review):
    result = copy.deepcopy(preview_)
    result['advantage'] -= COEF['roleplay']*review['delta']
    result['probabilities'] = distribution(result['advantage'], result['distribution_kind'])[0]
    result['roleplay_review'] = copy.deepcopy(review)
    return result


def resolve(state, event, choice, e, *, royal=0, budget=0):
    checked(event, e)
    bonus = e.basis(state, choice['basis'], event['field_ids'], person_id=choice['proposer_id'], experience_field_ids=[choice['component_spec']['field_id']])
    ours = power(state, choice['basis'], bonus, event['relative_node_id'], e, royal=royal, budget=budget,
                 saved_anchor=choice['relative_power']['initial_anchor'], reference=choice['workload_reference'])
    result = forecast(event, choice, ours)
    review = e.dependency('역할극난이도').adjustment(state, event, choice['number'], e)
    if review is not None:
        e.require(review.get('relative_version') == RULE['version'], '역할극 판정 버전 혼용 금지')
        result = roleplay(result, review)
    return sample(result, e.roll(state, event['id']+':relative', RULE['draw_sides'])), bonus


def start(state, event, choice, bonus, e, royal=0):
    checked(event, e)
    result = forecast(event, choice, capacity_power(bonus, royal))
    return sample(result, e.roll(state, event['id']+':relative-start', RULE['draw_sides']))


def complete(state, project, e):
    checked(project, e)
    expert = sum(finite(v) for v in project['completion_bonus']['parts'].values())
    target = completion_level(project['choice']['project_spec'])['completion']
    e.require(target == project['choice']['project_spec']['completion_requirement'], '완료 난이도 스냅샷 변경')
    ours = {'base': 100, 'national_scores': {}, 'expert': expert, 'political': 0, 'royal': 0, 'budget': 0,
            'advantage': COEF['completion_expert']*expert}
    result = preview(ours['advantage']-target, 'completion', ours, requirement=target)
    return sample(result, e.roll(state, project['id']+':relative-completion', RULE['draw_sides']))
