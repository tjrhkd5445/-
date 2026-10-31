"""relative-v1: 순수 계산, 공개 스냅샷, 기존 효과 처리에 전달할 단일 추첨.

완료조건 확인은 사용하지 않는다. 구규칙의 해시/면수/결과는 변경하지 않는다.
"""
import copy
import json
import math
from pathlib import Path

RULE = json.loads(Path(__file__).with_name('상대판정규칙.json').read_text())
GRADES = ('초실패', '대실패', '실패', '성공', '대성공', '초성공')


def integrated():
    import importlib.util
    spec = importlib.util.spec_from_file_location('integrated_judgment', Path(__file__).with_name('통합판정.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def publication_rule():
    return integrated().RULE


def is_integrated(record):
    return record.get('relative_rule', {}).get('version') == 'integrated-v2'


def publication(state, record, slot, e):
    if not active(state):
        e.require('relative_rule' not in record, '전환 전 상대판정 강제 금지')
        return
    return integrated().publication(state, record, slot, e)


def finite(value):
    if isinstance(value, bool):
        raise ValueError('상대판정 수치는 유한한 숫자여야 함')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('상대판정 수치는 유한한 숫자여야 함')
    return value


def active(state):
    # 설치 이후의 신규 공개는 새 게임 1턴도 통합 규칙을 사용한다.
    return True


def legacy_active(state):
    return state['quarter_index'] >= RULE['activation_quarter']


def requirement(spec):
    if not isinstance(spec, dict) or not isinstance(spec.get('reason'), str) or not spec['reason'].strip():
        raise ValueError('요구 수준 산정 근거 필요')
    try:
        return (RULE['task_levels'][str(spec['level'])]
                * RULE['scale_factors'][spec['scale']]
                * RULE['complexity_factors'][spec['complexity']])
    except (KeyError, TypeError):
        raise ValueError('요구 수준 단계/규모/복잡성 오류') from None


def completion_requirement(spec):
    if not isinstance(spec.get('completion_reason'), str) or not spec['completion_reason'].strip():
        raise ValueError('완료 요구 수준 산정 근거 필요')
    try:
        return RULE['completion_levels'][spec['completion_level']]
    except (KeyError, TypeError):
        raise ValueError('완료 요구 수준 분류 오류') from None


def support(value):
    value = finite(value)
    magnitude = abs(value)
    knee = RULE['support_knee']
    return math.copysign(min(magnitude, knee) + max(0, magnitude-knee)/2, value)


def log_power(base, expert=0, political=0, royal=0, budget=0):
    base = finite(base)
    if base <= 0:
        raise ValueError('기반 수행력은 양수여야 함')
    return (math.log2(base) + finite(expert)/RULE['expert_divisor']
            + (support(political)+finite(royal)+finite(budget))/RULE['support_divisor'])


def sigmoid(value):
    if value >= 0:
        return 1/(1+math.exp(-value))
    x = math.exp(value)
    return x/(1+x)


def probabilities(log_ratio):
    shift = RULE['log_ratio_scale']*finite(log_ratio)
    cumulative = [0] + [sigmoid(edge-shift) for edge in RULE['grade_edges']] + [1]
    return dict(zip(GRADES, (b-a for a, b in zip(cumulative, cumulative[1:]))))


def sample(log_ratio, die):
    sides = RULE['draw_sides']
    if type(die) is not int or not 1 <= die <= sides:
        raise ValueError('상대판정 추첨값 범위 오류')
    # 반 눈금 이동으로 양 끝의 log(0)을 피한다. 큰 눈이 좋은 결과다.
    noise = math.log(die-0.5)-math.log(sides-die+0.5)
    z = RULE['log_ratio_scale']*finite(log_ratio)+noise
    outcome = GRADES[sum(z >= edge for edge in RULE['grade_edges'])]
    return {'version': RULE['version'], 'draw': die, 'sides': sides,
            'log_ratio': log_ratio, 'z': z, 'grade': outcome,
            'probabilities': probabilities(log_ratio)}


def national(state, basis, node_id, e):
    values = {}
    country = state['countries'][basis['country']]
    for field in basis['fields']:
        value = (country['nodes'][node_id]['scores'][field]
                 if node_id is not None and field in e.LOCAL
                 else e.score(state, basis['country'], field))
        values[field] = finite(value)
    if len(values) != 2:
        raise ValueError('국정 기반은 공개된 서로 다른 두 분야 필요')
    base = math.exp(sum(math.log(max(v, RULE['national_floor'])) for v in values.values())/2)
    return base, values


def power(state, basis, bonus, node_id, e, *, royal=0, budget=0, capacity_only=False):
    expert = sum(finite(v) for k, v in bonus['parts'].items() if k.endswith(' 역량'))
    political = sum(finite(v) for k, v in bonus['parts'].items()
                    if not k.endswith(' 역량') and k not in {basis['country']+' '+f for f in basis['fields']})
    base, values = (100, {}) if capacity_only else national(state, basis, node_id, e)
    value = log_power(base, expert, 0 if capacity_only else political, royal, budget)
    return {'base': base, 'national_scores': values, 'expert': expert,
            'political': 0 if capacity_only else political, 'royal': royal, 'budget': budget,
            'log_power': value}


def legacy_publication(state, record, slot, e):
    if not legacy_active(state):
        e.require('relative_rule' not in record, '전환 전 상대판정 강제 금지')
        return
    record['relative_rule'] = copy.deepcopy(RULE)
    record['relative_node_id'] = slot.get('node_id')
    workload = e.dependency('시대작업량')
    record['workload_rule'] = workload.snapshot()
    for choice in record['choices']:
        workload.attach(state, choice, record['relative_node_id'], e)
        choice['requirement_value'] = requirement(choice.get('requirement'))
        choice['requirement_value'] = workload.task_requirement(choice, choice['requirement_value'])
        if choice['mode'] == 'project':
            choice['project_spec']['completion_requirement'] = completion_requirement(choice['project_spec'])
        bonus = record['bonuses'][str(choice['number'])]
        choice['relative_power'] = power(state, choice['basis'], bonus, record['relative_node_id'], e,
                                        capacity_only=False)
    if record['type'] == 'actual_opposition':
        opponent = record['opponent']
        workload.attach(state, opponent, None if opponent.get('country') else record['relative_node_id'], e)
        opponent['requirement_value'] = requirement(opponent.get('requirement'))
        opponent['requirement_value'] = workload.task_requirement(opponent, opponent['requirement_value'])
        # 공개한 독립 전문 역량만 한 번씩 반영. 공통 국정/자원은 basis에서 한 번 계산.
        fields = opponent.get('capacity_field_ids')
        e.require(isinstance(fields, list) and len(fields)==len(set(fields)), '상대 전문 역량 목록 명시·중복 금지')
        b = e.basis(state, opponent['basis'], record['field_ids'], faction_id=opponent.get('faction'), include_capacity=False)
        for fid in fields:
            row = e.dependency('인물분야').capacity(state, opponent['basis']['country'], fid)
            b['parts'][row['name']+' 역량'] = row['total']
        b['total'] = sum(b['parts'].values())
        record['opponent_bonus'] = b
        opponent['relative_power'] = power(state, opponent['basis'], b, None if opponent.get('country') else record['relative_node_id'], e)
    elif record['type'] == 'policy_competition':
        main = record['choices'][0]
        record['relative_baseline_power'] = power(state, main['basis'], record['baseline_bonus'], record['relative_node_id'], e)
    for choice in record['choices']:
        choice['relative_forecast'] = forecast(record, choice)


def forecast(event, choice, ours=None):
    if is_integrated(event):
        return integrated().forecast(event, choice, ours)
    ours = ours or choice['relative_power']
    log_ratio = ours['log_power']-math.log2(choice['requirement_value'])
    opponent = None
    if event['type'] == 'policy_competition' and choice['number'] != 1:
        opponent = event['relative_baseline_power']
        log_ratio -= opponent['log_power']-math.log2(event['choices'][0]['requirement_value'])
    elif event['type'] == 'actual_opposition':
        opponent = event['opponent']['relative_power']
        log_ratio -= opponent['log_power']-math.log2(event['opponent']['requirement_value'])
    return {'log_ratio': log_ratio, 'ours': ours, 'opponent': opponent,
            'requirement': choice['requirement_value'], 'probabilities': probabilities(log_ratio)}


def resolve(state, event, choice, e, *, royal=0, budget=0):
    if is_integrated(event):
        return integrated().resolve(state, event, choice, e, royal=royal, budget=budget)
    e.require(event['relative_rule']==RULE, '공개 상대판정 버전 변경·재검수 필요')
    bonus = e.basis(state, choice['basis'], event['field_ids'], person_id=choice['proposer_id'], experience_field_ids=[choice['component_spec']['field_id']])
    ours = power(state, choice['basis'], bonus, event['relative_node_id'], e, royal=royal, budget=budget)
    preview = forecast(event, choice, ours)
    review = e.dependency('역할극난이도').adjustment(state,event,choice['number'],e)
    if review is not None:
        e.require(review.get('relative_version')==RULE['version'], '구형 DC 조정과 상대판정 혼용 금지')
        preview['log_ratio'] -= review['delta']/RULE['expert_divisor']
        preview['requirement'] = review['final_requirement']
        preview['roleplay_review'] = copy.deepcopy(review)
        preview['probabilities'] = probabilities(preview['log_ratio'])
    result = sample(preview['log_ratio'], e.roll(state, event['id']+':relative', RULE['draw_sides']))
    result.update(preview)
    return result, bonus


def complete(state, project, e):
    if is_integrated(project):
        return integrated().complete(state, project, e)
    e.require(project['relative_rule']==RULE, '완료 상대판정 버전 변경·재검수 필요')
    expert = sum(finite(v) for v in project['completion_bonus']['parts'].values())
    lp = log_power(RULE['completion_base'], expert)
    target = project['choice']['project_spec']['completion_requirement']
    result = sample(lp-math.log2(target), e.roll(state, project['id']+':relative-completion', RULE['draw_sides']))
    result.update(ours={'base': 100, 'expert': expert, 'log_power': lp}, requirement=target)
    return result


def summary(forecast):
    probabilities_ = forecast['probabilities']
    success = sum(probabilities_[g] for g in GRADES[3:])*100
    if forecast.get('version') == 'integrated-v2':
        return '판정 우세도 **'+f'{forecast["advantage"]:.2f}'+'** · 성공 이상 **'+f'{success:.2f}'+'%**'
    # 로그로 계산해 극단적인 성장에서도 내부 계산은 overflow 없이 유지.
    ratio = 2**forecast['log_ratio'] if abs(forecast['log_ratio']) < 1000 else None
    ratio_text = f'{ratio:.2f}배' if ratio is not None else f"2^{forecast['log_ratio']:.2f}배"
    return ('수행 비율 **'+ratio_text+'** · 성공 이상 **'+f'{success:.2f}'+'%**<br>'
            + ' · '.join(g+' '+f'{probabilities_[g]*100:.2f}'+'%' for g in GRADES))
