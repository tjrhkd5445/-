"""지역 군역 제도의 완료 활성화와 군역세 대체 계산. 병력을 생성하지 않는다."""
import copy
import json
from decimal import Decimal as D, ROUND_FLOOR
from pathlib import Path

RULE=json.loads(Path(__file__).with_name('군역시범규칙.json').read_text())

def require(ok,message):
    if not ok:raise ValueError(message)

def validate_choice(state,c):
    spec=c.get('project_spec',{}).get('service_reform')
    if spec is None:return
    require(c['mode']=='project' and c['project_spec']['project_type']=='objective','군역 제도는 장기 목표형만 지원')
    require(c['effect_review']['primary']=='military_service_reform' and not c['effect_review'].get('secondary'),'군역 제도는 독립 주효과 필요')
    require(not c['growth_targets'] and not c.get('army_action') and not c['project_spec'].get('military_asset'),'제도 개선과 성장·징집 효과 중복 금지')
    require(spec.get('version')==1 and isinstance(spec.get('player_text'),str) and spec['player_text'].strip(),'군역 시범 승인 근거 필요')
    ids=spec.get('node_ids');require(isinstance(ids,list) and bool(ids) and len(ids)==len(set(ids)) and set(ids)<=set(state['countries']['조선']['nodes']),'군역 개편 대상 거점 오류')
    stages=spec.get('stages')
    if len(ids)>1:
        require(isinstance(stages,list) and [r.get('name') for r in stages]==['중부','남부','북부'],'다거점 군역 개편은 중부·남부·북부 순차 단계 필요')
        grouped=[i for r in stages for i in r.get('node_ids',[])]
        require(len(grouped)==len(set(grouped)) and set(grouped)==set(ids) and all(r['node_ids'] for r in stages),'단계별 거점 중복·누락 금지')
        require(int(c['project_spec']['duration']['min'])>=len(stages),'각 순차 단계에 최소1분기 필요')
    require(spec.get('rules')==RULE,'군역 시범 공개 규칙 불일치')
    require(not any(rows for table in (c['effects_by_grade'],c['project_spec']['completion_effects_by_grade']) for rows in table.values()),'군역 시범에 별도 직접효과 중복 금지')
    for record in state.get('military_service_pilots',{}).values():
        require(not set(ids)&set(record['node_ids']),'이미 활성화된 군역 시범 지역 중복')

def complete(state,project,grade,changes,engine):
    spec=project['choice'].get('project_spec',{}).get('service_reform')
    if spec is None or project['status']!='completed' or grade not in engine.SUCCESS:return
    require(project['id'] not in state.get('military_service_pilots',{}),'군역 시범 중복 활성화')
    require(spec['rules']==RULE,'공개 규칙 변경·재검수 필요')
    policy={'id':project['id']+':service-policy','name':project['title'],'basis':spec['player_text'],'start_quarter':state['quarter_index'],'end_quarter':None,'node_ids':spec['node_ids'],'parameters':{'service_ratio':RULE['service_ratio']}}
    engine.dependency('인구계산').add_policy(state,policy)
    state.setdefault('military_service_pilots',{})[project['id']]={'source_project':project['id'],'node_ids':copy.deepcopy(spec['node_ids']),'start_quarter':state['quarter_index'],'rules':copy.deepcopy(spec['rules']),'status':'active','no_recruitment':True}
    changes.append({'label':'군역 시범 제도 적용','nodes':[state['countries']['조선']['nodes'][i]['name'] for i in spec['node_ids']]})

def actual_service(state):
    """현재 병적의 상시 병력과 실제 출전분만 집계. 표시용 해군 정원은 제외."""
    nodes=state['countries']['조선']['nodes'];known={i:D(0) for i in nodes};unknown=D(0)
    army=state['army'];year_start=state['quarter_index']-state['quarter_index']%4
    if army.get('training_version'):
        for c in army['cohorts'].values():
            fraction=D(1) if c['grade'] in ('상비군','정예군','특임군') else D(sum(q in c.get('deployment_quarters',[]) for q in range(year_start,year_start+4)))/4
            amount=D(c['quantity'])*fraction
            if c.get('origin_node_id') in known:known[c['origin_node_id']]+=amount
            else:unknown+=amount
    else:unknown+=D(army['personnel'])
    # 실제 승조 병적이 추후 별도 승인된 경우에만 공제한다.
    for entry in state.get('naval_service_personnel',[]):
        amount=D(entry['personnel'])*D(str(entry.get('service_fraction',1)))
        if entry.get('origin_node_id') in known:known[entry['origin_node_id']]+=amount
        else:unknown+=amount
    total=sum(n['population'] for n in nodes.values())
    return {i:known[i]+unknown*D(n['population'])/D(total) for i,n in nodes.items()}

def node_tax(state,node_id,base_collection):
    record=next((p for p in state.get('military_service_pilots',{}).values() if p['status']=='active' and node_id in p['node_ids'] and p['start_quarter']<=state['quarter_index']),None)
    if record is None:return None
    rule=record['rules'];nodes=state['countries']['조선']['nodes'];n=nodes[node_id];P=D(n['population']);M=D(str(n['scores']['민심']))
    eligible=int((P*D(rule['obligation_ratio'])).to_integral_value(rounding=ROUND_FLOOR))
    serving=actual_service(state)[node_id];taxpayers=max(D(0),D(eligible)-serving)
    cooperation=M/(M+D(rule['mood_reference']))
    collection=base_collection+(1-base_collection)*cooperation
    levy=taxpayers/10000*D(rule['annual_levy_per_10000'])*collection
    old=D(rule['legacy_national_military_tax'])*P/D(sum(x['population'] for x in nodes.values()))
    return {'eligible':eligible,'service_cap':int(P*D(rule['service_ratio'])),'direct_service_estimate':serving,'taxpayers':taxpayers,'collection':collection,'annual_levy':levy,'legacy_deduction':old,'annual_delta':levy-old}

def validate_state(state):
    seen=set()
    for ident,p in state.get('military_service_pilots',{}).items():
        require(p['source_project']==ident and p['status']=='active' and p['no_recruitment'] is True,'군역 시범 등록 오류')
        require(p['rules']['version'] in (1,2) and 0<=p['start_quarter']<=state['quarter_index'],'군역 시범 적용 시점 오류')
        require(not seen.intersection(p['node_ids']),'군역 시범 중복 지역')
        seen.update(p['node_ids'])


def start(state,project):
    spec=project['choice'].get('project_spec',{}).get('service_reform')
    if not spec or not spec.get('stages'):return
    require(not project.get('service_rollout'),'순차 시행 일정 중복 생성')
    count=len(spec['stages']);duration=project['duration'];require(duration>=count,'순차 단계 기간 부족')
    base,extra=divmod(duration,count);cursor=project['started'];rows=[]
    for index,stage in enumerate(spec['stages']):
        span=base+(index<extra)
        rows.append({'name':stage['name'],'node_ids':copy.deepcopy(stage['node_ids']),'start':cursor,'end':cursor+span})
        cursor+=span
    require(cursor==project['due'],'최종 만기와 순차 일정 불일치')
    project['service_rollout']={'stages':rows,'activate_only_after_final_completion':True}

def rollout_status(state,project):
    schedule=project.get('service_rollout')
    if not schedule:return None
    if project['status']=='completed':return '전 지역 최종 완료'
    if project['status']=='delayed':return '최종 완료 보완 중·계산식 미적용'
    q=state['quarter_index']
    stage=next((r for r in schedule['stages'] if r['start']<=q<r['end']),None)
    return (stage['name']+' 순차 시행 중·계산식 미적용') if stage else '최종 완료 판정 대기·계산식 미적용'
