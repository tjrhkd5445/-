"""공개된 실제 집행안의 외교 약정과 장기 약속·성립. 자산·현금을 생성하지 않는다."""
import copy
import hashlib
import json
from pathlib import Path

PRESENCE_RULE=json.loads(Path(__file__).with_name('수교대표공관규칙.json').read_text())


def require(ok,message):
    if not ok:raise ValueError(message)


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()


def validate_spec(state,spec,engine):
    country=spec.get('country');initial=spec.get('initial_relation') is True
    require(country in engine.dependency('외교사건').SETTINGS['countries'],'등록 외국 필요')
    require(country in state['attitudes'] or initial,'협력 상대 태도 미등록·최초 특별사건 필요')
    if initial:
        require(country not in state['attitudes'] and spec.get('collection')=='treaties' and spec.get('operation')=='create' and spec.get('facts')=={'relation':'established'},'최초 수교는 신규 조약·수교 사실만 허용')
        require(isinstance(spec.get('initial_basis'),str) and spec['initial_basis'].strip(),'최초 수교 사용자 지시 근거 필요')
    profile=engine.dependency('외교사건').registry(state)['countries'][country]
    require(profile['appeared'] is True and profile['contact'] is True,'확인된 외교 등장·접촉 경로 필요')
    require(spec.get('collection') in ('treaties','cooperations'),'협정/협력 기록 종류 필요')
    require(spec.get('operation') in ('create','renew'),'신규 성립/기존 약정 갱신 명시 필요')
    record=spec.get('record');require(isinstance(record,dict),'공개할 약정 내용 필요')
    require(all(isinstance(record.get(k),str) and record[k].strip() for k in ('id','name','type')),'약정 ID·이름·유형 필요')
    require('end_quarter' in record and (record['end_quarter'] is None or type(record['end_quarter']) is int and record['end_quarter']>=state['quarter_index']),'약정 유효기간 사전 공개 필요')
    require(not(set(record)-{'id','name','type','terms','end_quarter'}),'자산·현금·미공개 상태의 우회 등록 금지')
    require(isinstance(record.get('terms'),str) and record['terms'].strip(),'실제 협력·협정 범위와 조건 명시 필요')
    facts=spec.get('facts',{})
    require(set(facts)<= {'relation','trade_active','legation_present','representative_present'},'지원되지 않는 관계 변경')
    for key,value in facts.items():
        require(value=='established' if key=='relation' else type(value) is bool,'관계 확정 값 오류')
    current=next((x for x in profile.get(spec['collection']) or [] if x['id']==record['id']),None)
    require(current is None if spec['operation']=='create' else current is not None,'신규/갱신 약정 대상 불일치')
    if 'success_only' in spec:require(type(spec['success_only']) is bool,'협력 성공 조건은 불리언')
    commitment=spec.get('conditional_commitment')
    if commitment is not None:
        require(spec.get('success_only') is True,'조건부 약정은 성공 이상에만 성립')
        require(set(commitment)=={'id','title','summary','trigger','terms','cash_cap'},'조건부 약정 공개 항목 불일치')
        require(all(isinstance(commitment[k],str) and commitment[k].strip() for k in ('id','title','summary','terms')),'조건부 약정 명칭·조건 필요')
        require(commitment['terms']==record['terms'],'조약 본문과 조건부 이행 약속 불일치')
        trigger=commitment['trigger']
        require(set(trigger)=={'kind','countries'} and trigger['kind']=='future_foreign_war','조건부 약정은 명시 미래 외국간 전쟁만 지원')
        require(isinstance(trigger['countries'],list) and len(trigger['countries'])==2 and len(set(trigger['countries']))==2 and all(c in engine.dependency('외교사건').SETTINGS['countries'] for c in trigger['countries']),'전쟁 당사국 둘 명시 필요')
        require(engine.num(commitment['cash_cap'])>=0,'조건부 지원금 상한 필요')
    frozen=copy.deepcopy(spec);frozen['previous_record']=copy.deepcopy(current)
    effective=dict(facts)
    if spec['collection']=='treaties' and '수교' in record['type'] and facts.get('relation',profile.get('relation'))=='established':
        for key,value in PRESENCE_RULE['facts'].items():effective.setdefault(key,value)
    frozen['facts']=effective
    frozen['previous_facts']={k:profile.get(k) for k in effective}
    return frozen


def prepare_choice(state,choice,event,engine):
    spec=choice.get('cooperation_spec')
    if spec is None:return
    if spec.get('initial_relation') is True:
        require(choice.get('mode')=='project' and choice.get('project_spec',{}).get('project_type')=='objective','최초 수교는 완료 성공 목표형만 지원')
        require(any(slot['id']==event['slot_id'] and slot['kind']=='special' for slot in state['schedule']),'최초 수교는 사용자 특별사건만 허용')
    frozen=validate_spec(state,spec,engine)
    attitude_effects=[x for rows in [choice['effects_by_grade'],choice.get('project_spec',{}).get('completion_effects_by_grade',{})] for group in rows.values() for x in group if x.get('kind')=='attitude' and x.get('country')==spec['country']]
    require(not attitude_effects or 'diplomatic_attitude' in {choice['effect_review']['primary'],*choice['effect_review'].get('secondary',[])},'태도 효과는 별도 효과 선정·기존 중복 방지 검수 필요')
    choice['cooperation_frozen']=frozen
    choice['cooperation_frozen_hash']=digest(frozen)


def form(state,frozen,changes,source,engine):
    country=frozen['country'];data=state.setdefault('diplomacy_registry',engine.dependency('외교사건').initial_registry(state));profile=data['countries'][country]
    collection=frozen['collection'];current=profile.get(collection)
    previous=next((x for x in current or [] if x['id']==frozen['record']['id']),None)
    require(previous==frozen['previous_record'],'약정 대상이 공개 후 변경됨·재검수 필요')
    require(all(profile.get(k)==v for k,v in frozen['previous_facts'].items()),'관계 상태가 공개 후 변경됨·재검수 필요')
    record=copy.deepcopy(frozen['record']);record.update(status='active',start_quarter=state['quarter_index'],source=source)
    require(record['end_quarter'] is None or record['end_quarter']>=state['quarter_index'],'완료 때 유효기간이 지난 약정·기간 재확정 필요')
    if current is None:profile[collection]=[];profile[collection+'_complete']=False
    if previous is not None:profile[collection].remove(previous)
    commitment=frozen.get('conditional_commitment')
    if commitment:
        require(not any(x['id']==commitment['id'] for x in state.get('active_commitments',[])),'조건부 약정 중복 등록 금지')
        record['conditional_commitment']=copy.deepcopy(commitment)
        state.setdefault('active_commitments',[]).append({**copy.deepcopy(commitment),'status':'awaiting_trigger','source_event':source,'signed_quarter':state['quarter_index'],'cash_paid':'0','triggered':False})
    profile[collection].append(record);profile.update(copy.deepcopy(frozen.get('facts',{})))
    changes.append({'label':'외교 협력 성립','country':country,'name':record['name'],'collection':collection})


def on_resolution(state,event,record,engine):
    if record.get('adopted') is None:return
    choice=next(c for c in event['choices'] if c['number']==record['adopted'])
    frozen=choice.get('cooperation_frozen')
    if frozen is None:return
    require(digest(frozen)==choice['cooperation_frozen_hash'],'공개 협력 내용 변경 금지')
    if frozen.get('success_only') and record['grade'] not in engine.SUCCESS:return
    if choice['mode']=='project':
        project=next(p for p in state['projects'].values() if p['source_event']==event['id'])
        data=state.setdefault('diplomacy_registry',engine.dependency('외교사건').initial_registry(state))
        promises=data.setdefault('promises',{});require(project['id'] not in promises,'외교 약속 중복 등록')
        promises[project['id']]={'status':'promised','spec':copy.deepcopy(frozen),'quarter':state['quarter_index']}
        record['changes'].append({'label':'외교 협력 약속','country':frozen['country'],'name':frozen['record']['name']})
    else:form(state,frozen,record['changes'],event['id'],engine)


def on_completion(state,project,grade,changes,engine):
    frozen=project['choice'].get('cooperation_frozen')
    if frozen is None:return
    if project.get('status')=='delayed' and project['choice']['project_spec'].get('project_type')=='objective':return
    promise=state['diplomacy_registry'].get('promises',{}).get(project['id'])
    followup=state.get('diplomacy_completion_followups',{}).get(project['id'])
    remediation=bool(followup and followup.get('allow_remediation') is True and project.get('status')=='completed' and promise and promise['status']=='failed')
    require(promise is not None and (promise['status']=='promised' or remediation) and promise['spec']==frozen,'장기 협력 약속 불일치/중복 완료')
    if grade in engine.SUCCESS:
        form(state,frozen,changes,project['id'],engine);promise['status']='formed'
        if followup and followup.get('status')=='pending':
            require(followup['country']==frozen['country'],'후속 태도 상대국 불일치')
            register_initial_attitude(state,{'country':followup['country'],'value':followup['value'],'reason':followup['reason']},changes,engine)
            followup['status']='applied';followup['applied_quarter']=state['quarter_index']
    else:
        promise['status']='failed';changes.append({'label':'외교 협력 미성립','country':frozen['country'],'name':frozen['record']['name']})
    promise['completion_grade']=grade;promise['completion_quarter']=state['quarter_index']


def validate_initial_attitude(state,effect,engine):
    country=effect.get('country');module=engine.dependency('외교사건')
    require(country in module.SETTINGS['countries'] and country not in state['attitudes'],'미등록 국가의 최초 태도만 확정 가능')
    value=effect.get('value');require(type(value) in (int,float) and 0<=value<=100,'최초 대조선태도0~100 사전 공개 필요')
    facts=effect.get('profile_facts',{})
    require(set(facts)<={'appeared','contact','relation','trade_active','legation_present','representative_present'},'최초 외교 사실 항목 오류')
    for key,v in facts.items():require(v in module.RELATIONS if key=='relation' else type(v) is bool,'최초 외교 사실 값 오류')
    temporary=copy.deepcopy(state);data=temporary.setdefault('diplomacy_registry',module.initial_registry(temporary));data['countries'][country].update(facts);temporary['attitudes'][country]=value
    require(data['countries'][country]['appeared'] is True and data['countries'][country]['contact'] is True,'최초 등장·접촉 확인 필요')
    if effect.get('agreement'):validate_spec(temporary,effect['agreement'],engine);require(effect['agreement']['country']==country,'최초 약정 상대국 불일치')


def register_initial_attitude(state,effect,changes,engine):
    validate_initial_attitude(state,effect,engine);country=effect['country'];data=state.setdefault('diplomacy_registry',engine.dependency('외교사건').initial_registry(state));data['countries'][country].update(copy.deepcopy(effect.get('profile_facts',{})));state['attitudes'][country]=effect['value']
    if effect.get('agreement'):
        frozen=validate_spec(state,effect['agreement'],engine);form(state,frozen,changes,'initial-diplomacy:'+country+':'+str(state['quarter_index']),engine)
    data['history'].append({'kind':'initial_attitude','country':country,'quarter':state['quarter_index'],'value':effect['value'],'reason':effect['reason']})
    changes.append({'label':'최초 외교태도 확정','country':country,'value':effect['value']})


def disclosure(spec):
    record=spec['record'];end=record['end_quarter']
    duration='별도 종료 전까지' if end is None else str(1836+end//4)+'년 '+str(end%4+1)+'분기까지'
    facts=[]
    for key,value in spec.get('facts',{}).items():
        if key=='relation':facts.append('수교 관계 확립')
        else:facts.append({'trade_active':('교역 허용','교역 중단'),'legation_present':('공관 설치','공관 철수'),'representative_present':('대표 파견','대표 철수')}[key][0 if value else 1])
    return record['name']+' · '+record['terms']+' · '+duration+(' · '+', '.join(facts) if facts else '')


def initial_disclosure(effect):
    pieces=[effect['country']+' 최초 대조선태도 '+str(effect['value'])+' 확정']
    labels={'appeared':('국가 등장 확인','국가 등장하지 않음'),'contact':('접촉 경로 확인','접촉 없음'),'trade_active':('교역 허용','교역 없음'),'legation_present':('공관 있음','공관 없음'),'representative_present':('대표 파견 있음','대표 파견 없음')}
    for key,value in effect.get('profile_facts',{}).items():
        if key=='relation':pieces.append({'traditional':'전통 관계','established':'수교 관계 확립','unregistered':'수교 미성립','severed':'관계 단절'}[value])
        else:pieces.append(labels[key][0 if value else 1])
    if effect.get('agreement'):pieces.append(disclosure(effect['agreement']))
    return ' · '.join(pieces)


def activate_treaty_presence(state,payload,engine):
    """명시 사용자 변경: 현재 유효 조약과 미완료 수교 약속의 배치 조건을 이관한다."""
    require(isinstance(payload,dict) and payload.get('player_text','').strip(),'대표·공관 자동 배치 사용자 요청 필요')
    suffix=' / 추가 확정: 조약 발효 시 교역·양국 대표 주재·공관 설치를 자동 시행한다. 이 합의는 앞선 공관 별도 합의 문구보다 우선하며 군사·치외법권·별도 수익·현금 지출을 자동 생성하지 않는다.'
    def terms(record):
        if suffix not in record['terms']:record['terms']+=suffix
    def action(s):
        data=s.setdefault('diplomacy_registry',engine.dependency('외교사건').initial_registry(s));changed=[]
        for country,profile in data['countries'].items():
            active=[r for r in profile.get('treaties') or [] if r.get('status')=='active' and '수교' in r.get('type','') and r.get('start_quarter',s['quarter_index'])<=s['quarter_index'] and (r.get('end_quarter') is None or s['quarter_index']<r['end_quarter'])]
            if profile.get('relation')!='established' or not active:continue
            before={k:profile.get(k) for k in PRESENCE_RULE['facts']}
            profile.update(PRESENCE_RULE['facts'])
            for record in active:terms(record)
            changed.append({'country':country,'before':before,'after':dict(PRESENCE_RULE['facts'])})
        pending=[]
        for project in s.get('projects',{}).values():
            if project['status'] not in ('active','delayed','awaiting_start'):continue
            c=project['choice'];f=c.get('cooperation_frozen')
            if not f or f['collection']!='treaties' or '수교' not in f['record']['type']:continue
            before=json.loads(json.dumps(f));country=f['country'];profile=data['countries'][country]
            f.setdefault('facts',{}).update(PRESENCE_RULE['facts'])
            for key in PRESENCE_RULE['facts']:f['previous_facts'].setdefault(key,profile.get(key))
            terms(f['record']);c['cooperation_frozen_hash']=digest(f)
            if c.get('cooperation_spec'):
                c['cooperation_spec'].setdefault('facts',{}).update(PRESENCE_RULE['facts']);terms(c['cooperation_spec']['record'])
            promise=data.get('promises',{}).get(project['id'])
            require(promise is not None and promise['status']=='promised' and promise['spec']==before,'미완료 수교 약속 스냅샷 불일치')
            promise['spec']=copy.deepcopy(f)
            c['disclosure']=engine.disclose_choice(s,c)
            pending.append({'project_id':project['id'],'country':country,'before':before,'after':copy.deepcopy(f)})
        s.setdefault('treaty_presence_migrations',[]).append({'quarter':s['quarter_index'],'player_text':payload['player_text'],'active':changed,'pending':pending,'past_cash_and_results_unchanged':True})
    return engine.atomic(state,'activate-treaty-presence',action)
