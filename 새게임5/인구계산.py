"""사용자 승인 거점 인구의 명시 도입과 검증. 미확정 성장·징세·동원은 계산하지 않는다."""
import copy


def initialize(state, domestic):
    if state.get('population_tracking'):
        raise ValueError('인구 도입 완료·기존 인구 덮어쓰기 금지')
    nodes=state['countries']['조선']['nodes']
    estimates={node['id']:node for node in domestic['nodes']}
    if set(nodes)!=set(estimates):
        raise ValueError('현재 거점과 인구 추정 거점 불일치·별도 이관 필요')
    if any('population' in node for node in nodes.values()):
        raise ValueError('기존 인구 덮어쓰기 금지')
    for ident,node in nodes.items():
        value=estimates[ident]['population']
        if type(value) is not int or value<0:
            raise ValueError('인구는 비음수 정수 필요')
        node['population']=value
    if sum(n['population'] for n in nodes.values())!=domestic['population_estimate']['total']:
        raise ValueError('초기 인구 합계 불일치')
    state['population_tracking']={'version':1,'introduced_quarter':state['quarter_index'],
        'estimate':copy.deepcopy(domestic['population_estimate'])}
    validate(state)


def validate(state):
    tracking=state.get('population_tracking')
    nodes=state['countries']['조선']['nodes']
    if tracking:
        if tracking.get('version')!=1 or type(tracking.get('introduced_quarter')) is not int or not 0<=tracking['introduced_quarter']<=state['quarter_index']:
            raise ValueError('인구 이관 버전·도입 분기 오류')
        if any('population' not in node for node in nodes.values()):
            raise ValueError('거점 인구 누락')
    for node in nodes.values():
        if 'population' in node and (type(node['population']) is not int or node['population']<0):
            raise ValueError('인구는 비음수 정수 필요')
