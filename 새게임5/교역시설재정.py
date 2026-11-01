"""관세와 시설 이용량 수익의 분기 발생·연간 정산. 과거 지급은 변경하지 않는다."""
import copy
import json
from decimal import Decimal as D
from pathlib import Path

RULE=json.loads(Path(__file__).with_name('교역시설재정규칙.json').read_text())
INITIAL_COUNTRIES=json.loads(Path(__file__).with_name('외교설정.json').read_text())['countries']


def require(ok,message):
    if not ok:raise ValueError(message)


def number(value):
    require(not isinstance(value,bool),'재정 확장 수치는 숫자 필요')
    value=D(str(value));require(value.is_finite() and value>=0,'재정 확장 수치는 유한한 0 이상 필요')
    return value


def score(state,basis):
    country=state['countries'][basis['country']]
    ids=basis['node_ids'];fields=basis['fields']
    require(bool(ids) and len(ids)==len(set(ids)) and set(ids)<=set(country['nodes']),'시설 이용량 거점 누락·중복·미등록')
    require(bool(fields) and len(fields)==len(set(fields)),'시설 이용량 분야 누락·중복')
    return sum((number(country['nodes'][i]['scores'][f]) for i in ids for f in fields),D(0))/len(fields)


def facility_baseline(state,facility,basis=None):
    if facility.get('usage_model') or number(facility['net_yield_rate'])==0:return
    if basis is None:
        name=facility['name'];fields=None
        for kind,values in RULE['facility_fields'].items():
            if kind in name:fields=values;break
        require(fields is not None,'수익시설의 usage_basis(국가·거점·분야)를 명시해야 함: '+name)
        ids=list(state['countries']['조선']['nodes']) if '전국' in name else [i for i,n in state['countries']['조선']['nodes'].items() if n['name'] in name]
        require(bool(ids),'시설 소재지 또는 usage_basis 필요: '+name)
        basis={'country':'조선','node_ids':ids,'fields':fields}
    baseline=score(state,basis)
    # 점수 0 시설도 이후 계산을 정의할 수 있도록 최소 기준 1 사용.
    facility['usage_model']={'version':1,'start_quarter':state['quarter_index'],
        'basis':copy.deepcopy(basis),'baseline_score':str(max(D(1),baseline))}


def usage_multiplier(state,facility):
    model=facility.get('usage_model')
    if not model:return D(1)
    reference=number(model['baseline_score']);require(reference>0,'시설 이용량 기준은 양수 필요')
    return (score(state,model['basis'])/reference).sqrt()


def activate(state,payload=None):
    require('trade_facility_finance' not in state,'관세·시설 이용량 재정은 이미 활성화됨')
    payload=payload or {};require(payload.get('player_text','').strip(),'관세·시설 재정 활성화 사용자 요청 필요')
    state['trade_facility_finance']={'version':1,'start_quarter':state['quarter_index'],
        'rules':copy.deepcopy(RULE),'authorization':payload['player_text'],'accrual':{}}
    for ident,facility in state.get('public_facilities',{}).items():
        facility_baseline(state,facility,payload.get('facility_bases',{}).get(ident))


def eligible_partners(state,q):
    rows=[]
    registry=state.get('diplomacy_registry') or {'countries':INITIAL_COUNTRIES}
    for country,profile in registry['countries'].items():
        if profile.get('relation')=='severed' or profile.get('trade_active') is False:continue
        treaties=[t for t in profile.get('treaties') or [] if t.get('status')=='active' and '통상' in t.get('type','')
                  and t.get('start_quarter',q)<=q and (t.get('end_quarter') is None or q<t['end_quarter'])]
        # 미수교 전통 교역도 명시적으로 활성화된 경우 포함. 미확인 접촉/수교만으로는 포함하지 않는다.
        if profile.get('trade_active') is not True and not (profile.get('relation')=='established' and treaties):continue
        if country not in state.get('attitudes',{}):continue
        attitude=number(state['attitudes'][country]);require(attitude<=100,'관세 태도 범위 오류')
        rows.append({'country':country,'attitude':attitude,'weight':attitude/100})
    return rows


def customs_preview(state):
    policy=state.get('trade_facility_finance')
    if not policy:return {'annual_net':D(0),'partners':[]}
    rule=policy['rules'];q=state['quarter_index'];nodes=state['countries']['조선']['nodes'].values()
    sums={f:sum((number(n['scores'][f]) for n in nodes),D(0)) for f in ('상업','교통·통신','농림수산','산업','재정')}
    capacity=min(sums['상업'],sums['교통·통신'],(sums['농림수산']+sums['산업'])/2)/number(rule['trade_score_divisor'])
    collection=min(D(1),sums['재정']/sums['상업']) if sums['상업'] else D(0)
    partners=eligible_partners(state,q);weight=sum((p['weight'] for p in partners),D(0));total=D(0)
    for p in partners:
        rate=number(rule.get('country_tariff_rates',{}).get(p['country'],rule['tariff_rate']))
        require(rate<=1,'관세율 범위 오류')
        volume=capacity*p['weight']/(1+weight);net=volume*rate*collection
        p.update(tariff_rate=rate,goods_trade=volume,annual_net=net);total+=net
    return {'annual_net':total,'goods_capacity':capacity,'collection_ratio':collection,'partners':partners}


def accrue(state):
    policy=state.get('trade_facility_finance')
    if not policy:return
    q=state['quarter_index'];key=str(q)
    require(key not in policy['accrual'],'관세·시설 수입 분기 중복 발생')
    facilities={}
    for ident,f in state.get('public_facilities',{}).items():
        facility_baseline(state,f)
        share=sum((number(t['state_share']) for t in f['state_share_schedule'] if t['start']<=q and (t['end'] is None or q<t['end'])),D(0)) if f['operating_from']<=q else D(0)
        factor=usage_multiplier(state,f)
        value=number(f['base_construction_cost'])*number(f['net_yield_rate'])*share*factor/4
        facilities[ident]={'amount':value,'usage_multiplier':factor,'state_share':share}
    preview=customs_preview(state)
    policy['accrual'][key]={'customs':preview['annual_net']/4,'customs_basis':preview,'facilities':facilities}


def settle(state,q,legacy_facility):
    policy=state.get('trade_facility_finance')
    if not policy:return {'customs_income':D(0),'facility':legacy_facility}
    require(q%4==1,'확장 재정은 2분기에 정산')
    start=max(0,q-4,policy['start_quarter']);rows=[];customs=D(0);total=D(0)
    for quarter in range(start,q):require(str(quarter) in policy['accrual'],'관세·시설 분기 발생 기록 누락')
    for ident,f in state.get('public_facilities',{}).items():
        periods=[];paid=D(0)
        for quarter in range(max(0,q-4,f['operating_from']),q):
            if quarter>=start:
                entry=policy['accrual'][str(quarter)]['facilities'].get(ident)
                require(entry is not None,'시설 분기 수입 기록 누락')
                value=number(entry['amount']);factor=entry['usage_multiplier']
            else:
                share=sum((number(t['state_share']) for t in f['state_share_schedule'] if t['start']<=quarter and (t['end'] is None or quarter<t['end'])),D(0))
                value=number(f['base_construction_cost'])*number(f['net_yield_rate'])*share/4;factor=D(1)
            periods.append({'start':quarter,'end':quarter+1,'amount':value,'usage_multiplier':factor});paid+=value
        if periods:rows.append({'facility_id':ident,'name':f['name'],'amount':paid,'periods':periods})
        total+=paid
    detail=[]
    for quarter in range(start,q):
        entry=policy['accrual'].pop(str(quarter));customs+=number(entry['customs'])
        detail.append({'quarter':quarter,'amount':entry['customs'],'basis':entry['customs_basis']})
    return {'customs_income':customs,'customs_quarters':detail,
        'facility':{'total':total,'facilities':rows,'window_start':max(0,q-4),'window_end':q}}


def validate(state):
    policy=state.get('trade_facility_finance')
    if not policy:return
    require(policy['version']==1 and 0<=policy['start_quarter']<=state['quarter_index'],'확장 재정 활성화 버전·분기 오류')
    rule=policy['rules'];require(number(rule['trade_score_divisor'])>0 and number(rule['tariff_rate'])<=1,'관세 계수 오류')
    require(bool(policy.get('authorization','').strip()),'확장 재정 사용자 승인 누락')
    for rate in rule.get('country_tariff_rates',{}).values():require(number(rate)<=1,'국가별 관세율 범위 오류')
    for f in state.get('public_facilities',{}).values():
        if number(f['net_yield_rate'])==0:continue
        require(f.get('usage_model',{}).get('version')==1,'시설 이용량 기준 누락')
        require(number(f['usage_model']['baseline_score'])>0,'시설 이용량 기준 오류');score(state,f['usage_model']['basis'])
    for q,entry in policy['accrual'].items():
        require(policy['start_quarter']<=int(q)<state['quarter_index'],'분기 발생 기록 시점 오류')
        number(entry['customs'])
        for row in entry['facilities'].values():number(row['amount']);number(row['usage_multiplier'])
