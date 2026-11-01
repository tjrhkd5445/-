"""군사 양성·생산의 사전 자원 예약과 완료 인수. 수리·무기 조달은 지원하지 않는다."""
import json
from decimal import Decimal
from pathlib import Path

RULE=json.loads(Path(__file__).with_name('군사자산규칙.json').read_text())


def require(ok,message):
    if not ok:raise ValueError(message)


def number(value):
    require(not isinstance(value,bool),'군사 자원 수치 오류')
    n=Decimal(str(value));require(n.is_finite() and n>=0,'군사 자원은 유한 비음수 필요')
    return n


def spec_of(choice):return choice.get('project_spec',{}).get('military_asset')


def validate(state,choice,engine):
    spec=spec_of(choice)
    if spec is None:return
    require(choice['mode']=='project' and choice['project_spec']['project_type']=='construction','군사 자산은 장기 구축형만 지원')
    require(choice['effect_review']['primary']=='military_asset' and not choice['effect_review'].get('secondary'),'군사 자산은 독립 주효과 필요')
    require(not choice['growth_targets'],'군사 자산에 국정 성장 자동 지급 금지')
    require(all(not effects for rows in (choice['effects_by_grade'],choice['project_spec']['completion_effects_by_grade']) for effects in rows.values()),'군사 자산에 현금·태도·점수 직접효과 중복 금지')
    require(not any(k in choice['project_spec'] for k in ('facility_capacity','public_facility')),'군사 자산·시설 효과 중복 금지')
    require(spec.get('kind') in RULE['allowed_kinds'] and spec.get('operation')=='new','신규 병력 양성·함선 건조·항공기 생산만 허용·수리/무기/장비 제외')
    require(type(spec.get('quantity')) is int and spec['quantity']>0,'계획 수량은 양의 정수 필요')
    require(engine.participants(choice)==1,'군사 수량은 사업 전체값·참여거점 중복 배율 금지')
    require(all(isinstance(spec.get(k),str) and spec[k].strip() for k in ('model','technology_basis','budget_basis','service_basis')),'병종/선형/기종·현재 기술·최대2배 예산·운용 근거 공개 필요')
    require(type(spec.get('service_ready')) is bool,'인수 후 운용가능 여부 명시 필요')
    if spec['kind']=='aircraft':require(state['aviation_introduced'],'공군 도입 전 항공기 생산 금지')
    if spec['kind']=='ship':require(spec['model'] in state['ships'],'새 함종은 분류·유지비 규칙부터 확정 필요')
    if spec['kind']=='personnel' and state.get('population_calculation'):
        origin=spec.get('origin_node_id')
        require(origin in state['countries']['조선']['nodes'],'병력 모집 출신거점 명시 필요')
        require(spec['quantity']*RULE['max_multiplier']<=engine.dependency('인구계산').available(state,origin),'최대2배 인구 복무 상한 부족')
    upkeep=number(spec['unit_annual_upkeep'])
    if spec['kind']=='personnel':expected=engine.FINANCE.military_annual_cost(1,{})
    elif spec['kind']=='ship':expected=engine.FINANCE.military_annual_cost(0,{spec['model']:1})
    else:expected=upkeep;require(upkeep>0,'항공기 대당 연간 유지비 사전 공개 필요')
    require(upkeep==expected,'병력·함선 유지비는 기존 계산식과 일치해야 함')
    resources=spec.get('resources',[])
    require(isinstance(resources,list) and resources,'최대2배 인수 자원 목록 필요')
    require(set(RULE['required_resources'])<={x.get('kind') for x in resources},'인력·자재·생산 여력 모두 확인 필요')
    if spec['kind']!='personnel' and spec['service_ready']:require(any(x.get('kind')=='crew' for x in resources),'운용 가능한 함선·항공기는 승조/조종·정비 인력 필요')
    seen=set()
    for resource in resources:
        ident=resource.get('id');require(isinstance(ident,str) and ident.strip() and ident not in seen,'자원 풀 ID 누락/중복');seen.add(ident)
        require(isinstance(resource.get('basis'),str) and resource['basis'].strip() and type(resource.get('reusable')) is bool,'가용량 근거·재사용 여부 필요')
        if resource['kind'] in ('labor','crew','material'):require(not resource['reusable'],'인력·자재는 다른 사업에 재사용 금지')
        capacity=number(resource['capacity']);per=number(resource['per_unit']);require(per>0,'자산당 소요량은 양수 필요')
        pool=state.get('military_resource_pools',{}).get(ident)
        if pool:
            require(pool['capacity']==capacity and pool['reusable']==resource['reusable'] and pool['kind']==resource['kind'],'기존 자원 풀 가용량·종류 임의 재설정 금지')
            available=capacity-number(pool['used'])-number(pool['reserved'])
        else:available=capacity
        require(available>=per*spec['quantity']*RULE['max_multiplier'],'최대2배 생산의 인력·자재·생산 여력 부족 또는 중복 예약')


def reserve(state,project,engine):
    spec=spec_of(project['choice'])
    if spec is None:return
    validate(state,project['choice'],engine)
    require('military_reservation' not in project,'군사 자원 중복 예약')
    if spec['kind']=='personnel' and state.get('population_calculation'):
        engine.dependency('인구계산').reserve(state,project['id'],spec['origin_node_id'],spec['quantity']*RULE['max_multiplier'])
    reservations=[]
    for resource in spec['resources']:
        pool=state.setdefault('military_resource_pools',{}).setdefault(resource['id'],dict(capacity=number(resource['capacity']),used=Decimal(0),reserved=Decimal(0),kind=resource['kind'],reusable=resource['reusable'],basis=resource['basis']))
        amount=number(resource['per_unit'])*spec['quantity']*RULE['max_multiplier']
        pool['reserved']+=amount;reservations.append(dict(id=resource['id'],amount=amount))
    project['military_reservation']=reservations


def deliver(state,project,grade,changes,*,automatic=False):
    spec=spec_of(project['choice'])
    if spec is None:return
    require(project['status']=='completed','군사 자산은 실제 완료 후 인수')
    registry=state.setdefault('military_assets',{})
    require(project['id'] not in registry,'군사 자산 중복 인수 금지')
    require('military_reservation' in project,'군사 자원 예약 없는 인수 금지')
    require(spec['kind']!='aircraft' or state['aviation_introduced'],'공군 도입 전 항공기 인수 금지')
    multiplier=RULE['delayed_multiplier'] if automatic else RULE['completion_multipliers'][grade]
    quantity=spec['quantity']*multiplier
    for reservation,resource in zip(project['military_reservation'],spec['resources']):
        pool=state['military_resource_pools'][reservation['id']]
        require(pool['reserved']>=reservation['amount'],'군사 자원 예약 훼손')
        pool['reserved']-=reservation['amount']
        if not resource['reusable']:pool['used']+=number(resource['per_unit'])*quantity
    kind=spec['kind'];model=spec['model']
    if kind=='personnel':
        if state.get('population_calculation'):
            import importlib.util
            loader=importlib.util.spec_from_file_location('population_assets',Path(__file__).with_name('인구계산.py'))
            population=importlib.util.module_from_spec(loader);loader.loader.exec_module(population)
            population.receive(state,project['id'],quantity)
        if state['army'].get('training_version'):
            ident=project['id']+':legacy-asset'
            state['army']['cohorts'][ident]=dict(id=ident,name=model,grade='상비군',quantity=quantity,origin_node_id=spec.get('origin_node_id'),deployed=False)
        state['army']['personnel']+=quantity
        state['army']['division_equivalents']=number(state['army']['personnel'])/RULE['personnel_per_division_equivalent']
    elif kind=='ship':
        state['ships'][model]+=quantity
        if spec['service_ready']:state['deployable_ships'][model]+=quantity
    else:
        state.setdefault('aircraft',{})[model]=state.get('aircraft',{}).get(model,0)+quantity
        if spec['service_ready']:state.setdefault('deployable_aircraft',{})[model]=state.get('deployable_aircraft',{}).get(model,0)+quantity
    registry[project['id']]=dict(source_project=project['id'],kind=kind,model=model,quantity=quantity,planned_quantity=spec['quantity'],multiplier=multiplier,unit_annual_upkeep=number(spec['unit_annual_upkeep']),received_quarter=state['quarter_index'],service_ready=spec['service_ready'])
    changes.append(dict(label='군사 자산 인수',name=model,amount=quantity,asset_kind=kind,multiplier=multiplier,annual_upkeep=number(spec['unit_annual_upkeep'])*quantity,service_ready=spec['service_ready']))


def aircraft_upkeep(state):
    return sum((number(a['unit_annual_upkeep'])*number(a['quantity']) for a in state.get('military_assets',{}).values() if a['kind']=='aircraft'),Decimal(0))


def validate_state(state):
    for pool in state.get('military_resource_pools',{}).values():
        require(number(pool['used'])+number(pool['reserved'])<=number(pool['capacity']),'군사 자원 초과 사용')
    for asset in state.get('military_assets',{}).values():
        require(asset['kind'] in RULE['allowed_kinds'] and type(asset['quantity']) is int and asset['quantity']>0,'군사 자산 등록 오류')
