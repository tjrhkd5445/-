"""사용자 승인 거점 인구의 명시 도입과 검증. 자연증가·징세·동원 한도와 기간별 정책을 계산한다."""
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


from decimal import Decimal, ROUND_FLOOR
import json
from pathlib import Path

def number(value):
    if isinstance(value,bool):raise ValueError('인구 계수 숫자 필요')
    value=Decimal(str(value))
    if not value.is_finite() or value<0:raise ValueError('인구 계수는 유한 비음수 필요')
    return value

def activate(state):
    if state.get('population_calculation'):raise ValueError('인구 계산 이미 활성화')
    if not state.get('population_tracking'):raise ValueError('인구 도입 먼저 필요')
    state['population_calculation']={'version':1,'start_quarter':state['quarter_index'],'policies':[], 'accrual':{},'settled_years':[], 'service_by_node':{},'reservations':{}}

def add_policy(state, policy):
    config=state['population_calculation']
    policy=copy.deepcopy(policy)
    required={'id','name','basis','start_quarter','end_quarter','node_ids','parameters'}
    if set(policy)!=required:raise ValueError('정책 공개 필드 불일치')
    if not all(isinstance(policy[k],str) and policy[k].strip() for k in ('id','name','basis')):raise ValueError('정책 ID·명칭·확정 근거 필요')
    if any(p['id']==policy['id'] for p in config['policies']):raise ValueError('정책 ID 중복')
    start=policy['start_quarter'];end=policy['end_quarter']
    if type(start) is not int or start<state['quarter_index'] or (end is not None and (type(end) is not int or end<=start)):raise ValueError('정책 기간 오류·소급 금지')
    nodes=state['countries']['조선']['nodes']
    if not isinstance(policy['node_ids'],list) or len(set(policy['node_ids']))!=len(policy['node_ids']) or set(policy['node_ids'])-set(nodes):raise ValueError('정책 거점 오류')
    defaults=json.loads(Path(__file__).with_name('인구규칙.json').read_text())['parameters']
    if not policy['parameters'] or set(policy['parameters'])-set(defaults):raise ValueError('정책 계수 오류')
    for k,v in policy['parameters'].items():
        n=number(v)
        if k in ('collection_base','collection_cap','service_ratio') and n>1:raise ValueError('비율은 0~1 필요')
    for old in config['policies']:
        overlap=start<(old['end_quarter'] if old['end_quarter'] is not None else float('inf')) and old['start_quarter']<(end if end is not None else float('inf'))
        scope=not old['node_ids'] or not policy['node_ids'] or bool(set(old['node_ids'])&set(policy['node_ids']))
        if overlap and scope and set(old['parameters'])&set(policy['parameters']):raise ValueError('같은 기간·거점·계수의 정책 충돌')
    config['policies'].append(policy)

def parameters(state,node_id,quarter=None):
    q=state['quarter_index'] if quarter is None else quarter
    result=json.loads(Path(__file__).with_name('인구규칙.json').read_text())['parameters']
    for p in state.get('population_calculation',{}).get('policies',[]):
        if p['start_quarter']<=q and (p['end_quarter'] is None or q<p['end_quarter']) and (not p['node_ids'] or node_id in p['node_ids']):result.update(p['parameters'])
    return {k:number(v) for k,v in result.items()}

def growth_rate(state,node):
    p=parameters(state,node['id']);s=node['scores']
    return min(p['growth_cap'],p['growth_base']+p['growth_agriculture']*number(s['농림수산'])+p['growth_health']*number(s['보건']))

def accrue(state):
    config=state.get('population_calculation')
    if not config:return
    q=state['quarter_index'];year=1836+q//4
    entries=config['accrual'].setdefault(str(year),{})
    for ident,node in state['countries']['조선']['nodes'].items():
        entry=entries.setdefault(ident,{'quarters':[], 'delta':'0'})
        if q in entry['quarters']:raise ValueError('인구 분기 중복 누적')
        entry['delta']=str(number(entry['delta'])+number(node['population'])*growth_rate(state,node)/400)
        entry['quarters'].append(q)

def settle(state,year):
    config=state.get('population_calculation')
    if not config:return
    if year in config['settled_years']:raise ValueError('인구 연간 중복 정산')
    entries=config['accrual'].pop(str(year),{})
    for ident,e in entries.items():state['countries']['조선']['nodes'][ident]['population']+=int(number(e['delta']).to_integral_value(rounding=ROUND_FLOOR))
    config['settled_years'].append(year)

def annual_tax(state,*,capacity_multiplier=1,base_multiplier=1):
    total=Decimal(0)
    for ident,n in state['countries']['조선']['nodes'].items():
        p=parameters(state,ident);s=n['scores']
        collection=min(p['collection_cap'],(p['collection_base']+p['collection_administration']*number(s['행정'])+p['collection_finance']*number(s['재정']))*number(capacity_multiplier))
        base=p['tax_agriculture']*number(s['농림수산'])+p['tax_industry']*number(s['산업'])+p['tax_commerce']*number(s['상업'])
        total+=number(n['population'])/1000000*base*collection*number(base_multiplier)
        if state.get('military_service_pilots'):
            import importlib.util
            loader=importlib.util.spec_from_file_location('service_tax',Path(__file__).with_name('군역시범.py'))
            reform=importlib.util.module_from_spec(loader);loader.loader.exec_module(reform)
            pilot=reform.node_tax(state,ident,collection)
            if pilot:total+=pilot['annual_delta']
    return total

def available(state,node_id):
    config=state['population_calculation'];nodes=state['countries']['조선']['nodes']
    def cap(ident):return int(number(nodes[ident]['population'])*parameters(state,ident)['service_ratio'])
    reservations=config['reservations'].values()
    local=max(0,cap(node_id)-config['service_by_node'].get(node_id,0)-sum(r['quantity'] for r in reservations if r['node_id']==node_id))
    national=max(0,sum(cap(i) for i in nodes)-int(state['army']['personnel'])-sum(r['quantity'] for r in config['reservations'].values()))
    return min(local,national)

def reserve(state,project_id,node_id,quantity):
    config=state['population_calculation']
    if project_id in config['reservations'] or type(quantity) is not int or quantity<=0 or quantity>available(state,node_id):raise ValueError('복무 상한 초과 또는 인구 중복 예약')
    config['reservations'][project_id]={'node_id':node_id,'quantity':quantity}

def receive(state,project_id,quantity):
    config=state['population_calculation'];r=config['reservations'][project_id]
    if quantity>r['quantity']:raise ValueError('예약 인원 초과 인수')
    config['reservations'].pop(project_id)
    ident=r['node_id'];config['service_by_node'][ident]=config['service_by_node'].get(ident,0)+quantity


def end_policy(state, policy_id):
    q=state['quarter_index']
    matches=[p for p in state['population_calculation']['policies'] if p['id']==policy_id]
    if not matches:raise ValueError('정책 ID 없음')
    p=matches[0]
    if p['end_quarter'] is not None and p['end_quarter']<=q:raise ValueError('이미 종료된 정책')
    if p['start_quarter']>=q:raise ValueError('시작 전 정책은 기간 수정 대신 별도 취소 필요')
    p['end_quarter']=q
