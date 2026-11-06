"""고정 외국 발전 추세에 따른 신규 과업 기준. 판정·저장·난수는 수행하지 않는다."""
import copy
import json
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RULE = json.loads((ROOT/'시대작업량규칙.json').read_text())
DOMESTIC = json.loads((ROOT/'1836거점추정.json').read_text())
CENTRAL = next(c['scores'] for c in json.loads((ROOT/'1836외교군종추정.json').read_text())['countries'] if c['country']=='조선')
ROYAL = json.loads((ROOT/'시작설정.json').read_text())['initial_political_structure']['royal_authority']


def active(state):
    return state['quarter_index'] >= RULE['activation_quarter']


def snapshot():
    return copy.deepcopy(RULE)


def reference(state, basis, node_id):
    q = state['quarter_index']
    if 1836+q//4 > 1936:
        raise ValueError('1936년 이후 시대 작업량 기준은 보류 상태입니다')
    if len(set(basis['fields'])) != 2:
        raise ValueError('시대 기준은 서로 다른 국정 두 분야 필요')
    scores = {}
    with localcontext() as ctx:
        ctx.prec = 40
        for field in basis['fields']:
            trend = RULE['royal_trend_field'] if field=='왕권' else field
            if field=='공군':
                raise ValueError('공군 시대 기준은 비행기술 도입 후 별도 확정 필요')
            if trend not in RULE['median_growth_multipliers']:
                raise ValueError('시대 기준이 없는 국정 분야: '+field)
            if field=='왕권':
                initial = Decimal(str(ROYAL))
            elif field in CENTRAL:
                initial = Decimal(str(CENTRAL[field]))
            elif node_id is not None:
                node = next((n for n in DOMESTIC['nodes'] if n['id']==node_id), None)
                if node is None:
                    raise ValueError('1836 조선 지역 기준이 없는 거점: '+node_id)
                initial = Decimal(str(node['scores'][field]))
            else:
                initial = sum(Decimal(str(n['scores'][field])) for n in DOMESTIC['nodes'])
            multiplier = Decimal(RULE['median_growth_multipliers'][trend])
            value = initial * (multiplier.ln()*Decimal(q)/RULE['quarter_count']).exp()
            scores[field] = {'initial':str(initial), 'trend_field':trend,
                             'growth_multiplier':str(multiplier), 'value':str(value)}
        base = (Decimal(scores[basis['fields'][0]]['value'])*Decimal(scores[basis['fields'][1]]['value'])).sqrt()
    return {'version':RULE['version'], 'quarter':q, 'node_id':node_id,
            'duration_rounding':RULE['duration_rounding'],
            'fields':scores, 'base':str(base)}


def attach(state, choice, node_id, e, *, force=False):
    if not active(state) and not force:
        return
    choice['workload_reference'] = reference(state, choice['basis'], node_id)
    if choice.get('mode')=='project':
        freeze_duration(state, choice, node_id, e, phase='preview')


def task_requirement(choice, absolute_requirement):
    with localcontext() as ctx:
        ctx.prec = 40
        return float(Decimal(choice['workload_reference']['base'])*Decimal(str(absolute_requirement))/RULE['task_normalizer'])


def freeze_duration(state, choice, node_id, e, *, phase='start'):
    if choice.get('mode')!='project' or 'workload_reference' not in choice:
        return
    ref = choice['workload_reference']
    if choice.get('army_action'):
        raw=copy.deepcopy(choice['project_spec']['duration'])
        choice['workload_duration']={'version':ref['version'],'phase':phase,'fixed_quarter':state['quarter_index'],'reference':ref['base'],'current_base':ref['base'],'ratio':'1','original':raw,'converted':copy.deepcopy(raw),'fixed_army_training':True}
        return
    # 공개 당시 시대 기준은 고정하고, 착수 직전 국정 기반만 갱신한다.
    values = []
    for field in choice['basis']['fields']:
        value = (state['countries'][choice['basis']['country']]['nodes'][node_id]['scores'][field]
                 if node_id is not None and field in e.LOCAL
                 else e.score(state, choice['basis']['country'], field))
        values.append(max(Decimal(str(value)), Decimal(1)))
    with localcontext() as ctx:
        ctx.prec = 40
        current = (values[0]*values[1]).sqrt()
        ratio = Decimal(ref['base'])/current
        raw = choice['project_spec']['duration']
        # Old published references have no marker and retain their ceiling contract.
        rounding_name = ref.get('duration_rounding', 'ceiling')
        rounding_modes = {'ceiling': ROUND_CEILING, 'half_up': ROUND_HALF_UP}
        if rounding_name not in rounding_modes:
            raise ValueError('지원하지 않는 기간 반올림 방식: '+str(rounding_name))
        converted = {k:max(RULE['minimum_duration'],int((Decimal(str(v))*ratio).to_integral_value(rounding=rounding_modes[rounding_name]))) for k,v in raw.items()}
    choice['workload_duration'] = {'version':ref['version'], 'phase':phase,
        'fixed_quarter':state['quarter_index'], 'reference':ref['base'],
        'current_base':str(current), 'ratio':str(ratio),
        'original':copy.deepcopy(raw), 'converted':converted, 'duration_rounding':rounding_name}
