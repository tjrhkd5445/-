"""현재 시설 등록부만 읽어 연간 정산액을 계산한다. 과거 원장·개별 역량 보정은 조회하지 않는다."""
import json
from decimal import Decimal
from pathlib import Path

RULE=json.loads((Path(__file__).resolve().parent/'공공시설수익규칙.json').read_text())


def require(ok,message):
    if not ok:raise ValueError(message)


def amount(value):
    require(not isinstance(value,bool),'시설 금액·비율은 숫자 필요')
    try:result=Decimal(str(value))
    except Exception as exc:raise ValueError('시설 금액·비율은 숫자 필요') from exc
    require(result.is_finite() and result>=0,'시설 금액·비율은 유한한 0 이상 값 필요')
    return result


def quarter(value):
    require(type(value) is int and value>=0,'시설 분기는 0 이상 정수 필요')
    return value


def ratio(value):
    result=amount(value);require(result<=1,'시설 비율은 0~1 필요');return result


def validate_spec(spec):
    require(isinstance(spec,dict),'공공시설 수익 입력은 객체 필요')
    require(all(isinstance(spec.get(k),str) and spec[k].strip() for k in ('facility_id','name')),'시설ID·이름 필요')
    if 'base_construction_cost' in spec:amount(spec['base_construction_cost'])
    require('state_share' in spec,'국가 귀속률 사전 지정 필요')
    ratio(spec.get('net_yield_rate',RULE['default_net_yield_rate']));ratio(spec['state_share'])
    if 'concession_quarters' in spec:
        require(quarter(spec['concession_quarters'])>0,'운영권 기간은 양의 정수 필요')
        ratio(spec['state_share_after'])
    else:require('state_share_after' not in spec,'운영권 전환 시점 필요')


def from_project(project,q,participants=1):
    spec=project['choice']['project_spec'];income=spec.get('public_facility')
    if income is None:return None
    require(project['status']=='completed' and spec['project_type']=='construction','준공 구축형만 수익 개시 가능')
    validate_spec(income);quarter(q)
    require(type(participants) is int and participants>0,'시설 참여거점수 오류')
    state_base=amount(spec['cash']['base'])*participants
    base=amount(income.get('base_construction_cost',state_base))
    require(base>=state_base,'민간분 포함 기본 건설비가 국가 기본 부담보다 작음')
    terms=[{'start':q,'end':None,'state_share':str(ratio(income['state_share']))}]
    if 'concession_quarters' in income:
        transfer=q+income['concession_quarters'];terms[0]['end']=transfer
        terms.append({'start':transfer,'end':None,'state_share':str(ratio(income['state_share_after']))})
    return {'facility_id':income['facility_id'],'name':income['name'],'source_project_id':project['id'],
        'base_construction_cost':str(base),
        'net_yield_rate':str(ratio(income.get('net_yield_rate',RULE['default_net_yield_rate']))),
        'completed_quarter':q,'operating_from':q,'state_share_schedule':terms}


def validate_registry(facilities):
    require(isinstance(facilities,dict),'공공시설 등록부는 시설ID별 객체 필요')
    projects=set()
    for ident,f in facilities.items():
        require(ident==f['facility_id'] and bool(ident),'공공시설ID 불일치')
        require(isinstance(f.get('name'),str) and f['name'].strip(),'시설 이름 필요')
        pid=f['source_project_id'];require(isinstance(pid,str) and pid and pid not in projects,'동일 사업 시설 수입 중복 등록 금지');projects.add(pid)
        amount(f['base_construction_cost']);ratio(f['net_yield_rate'])
        require(quarter(f['operating_from'])>=quarter(f['completed_quarter']),'완공 전 수익 개시 금지')
        terms=f['state_share_schedule'];require(isinstance(terms,list) and bool(terms),'국가 귀속 기간 필요')
        previous=f['operating_from']
        for term in terms:
            start=quarter(term['start']);end=term['end'];ratio(term['state_share'])
            require(previous is not None and start>=previous,'국가 귀속 기간 중복/정렬 오류')
            if end is not None:require(quarter(end)>start,'국가 귀속 종료 분기 오류')
            previous=end
    return True


def settle(facilities,q):
    """q 직전의 4분기를 지급한다. 귀속률 변경은 기간별로 안분하며 겹치지 않는다."""
    quarter(q);require(q%4==1,'공공시설 수입은 매년 2분기에만 정산')
    validate_registry(facilities);rows=[];total=Decimal(0)
    for ident,f in facilities.items():
        annual=amount(f['base_construction_cost'])*ratio(f['net_yield_rate']);paid=Decimal(0);periods=[]
        for term in f['state_share_schedule']:
            start=max(0,q-4,f['operating_from'],term['start']);end=min(q,term['end'] if term['end'] is not None else q)
            if end<=start:continue
            value=annual*ratio(term['state_share'])*(end-start)/4
            periods.append({'start':start,'end':end,'state_share':term['state_share'],'amount':value})
            paid+=value
        if periods:rows.append({'facility_id':ident,'name':f['name'],'amount':paid,'periods':periods})
        total+=paid
    return {'total':total,'facilities':rows,'window_start':max(0,q-4),'window_end':q}
