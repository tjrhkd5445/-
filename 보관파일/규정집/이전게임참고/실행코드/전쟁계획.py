"""사용자와 대신들이 확정한 전쟁 단계표 등록·완료·강화협상 예약."""
import copy

def pending_plan(state):
    c=state.get('peace_state',{}).get('campaign')
    return c if c and c.get('plan_status')=='단계표 등록 대기' else None

def declare(state,payload):
    if not payload.get('final_goal') or not payload.get('enemy'):raise ValueError('적과 전쟁 최종 목표 명시 필요')
    if state.get('peace_state',{}).get('status')=='전쟁 중':raise ValueError('진행 중인 전쟁을 암묵적으로 덮어쓸 수 없습니다')
    role=payload.get('player_role','attacker')
    if role not in ('attacker','defender'):raise ValueError('플레이어 공격/방어 역할 필요')
    import re
    filename=f"{state['period']['year']}년 {payload['enemy']}전쟁.md"
    if re.search(r'[\\/:*?"<>|]',filename):raise ValueError('전쟁 문서 파일명에 경로 문자 사용 금지')
    turn=state['period']['turn'];c={'id':f'war-{turn}','enemy':payload['enemy'],'final_goal':payload['final_goal'],'declaration_turn':turn,'plan_status':'단계표 등록 대기','player_role':role,'document_file':filename,'enemy_force_estimate':copy.deepcopy(payload.get('enemy_force_estimate',{}))}
    from 전쟁지속력 import declaration_policy
    policy=declaration_policy(state)
    if policy:c['endurance_clock']=policy
    state['peace_state'].update(status='전쟁 중',campaign=c)
    for f in state.get('foreign',[]):
        if f['country']==payload['enemy']:f['attitude']=0
    return c

def register_plan(state,payload):
    if payload.get('fronts'):return register_front_plan(state,payload)
    c=pending_plan(state)
    if not c or payload.get('campaign_id')!=c['id']:raise ValueError('현재 전쟁의 미등록 단계표만 등록 가능')
    if not payload.get('user_instruction'):raise ValueError('플레이어가 확정한 협의 결과 필요')
    for key in ('final_goal','critical_objectives','route','stages'):
        if not payload.get(key):raise ValueError('전쟁계획 필수값 누락: '+key)
    if payload['final_goal']!=c['final_goal']:raise ValueError('선전포고 최종 목표와 불일치')
    goals=payload['critical_objectives'];stages=payload['stages']
    if not isinstance(goals,list) or any(not isinstance(x,str) or not x for x in goals) or len(set(goals))!=len(goals):raise ValueError('핵심 목표 목록 오류')
    if not isinstance(stages,list) or any(not isinstance(x,dict) or not x.get('objective') for x in stages):raise ValueError('단계별 목표 필요')
    if [x.get('number') for x in stages]!=list(range(1,len(stages)+1)):raise ValueError('단계 번호는1부터 연속되어야 합니다')
    if set(g for step in stages for g in step.get('critical_objectives',[]))!=set(goals):raise ValueError('핵심 목표를 단계표에 연결해야 합니다')
    ident=c['id']+'-project'
    if any(p['id']==ident for p in state['projects']):raise ValueError('전쟁프로젝트 중복')
    project={'id':ident,'name':c['enemy']+' 전쟁','field':'전','project_type':'war_campaign','status':'진행 중','enemy':c['enemy'],'final_goal':c['final_goal'],'critical_objectives':copy.deepcopy(goals),'route':copy.deepcopy(payload['route']),'stages':copy.deepcopy(stages),'completed_stages':[],'attacker_side':'player' if c.get('player_role','attacker')=='attacker' else 'enemy','attacker_endurance':6,'start_turn':c['declaration_turn'],'plan_source':'플레이어·대신 협의 확정','user_instruction':payload['user_instruction']}
    project.update(airfields=copy.deepcopy(payload.get('airfields',[])),enemy_country=payload.get('enemy_country',c['enemy']),enemy_national_scores=copy.deepcopy(payload.get('enemy_national_scores')),fixed_enemy_bonus_review=copy.deepcopy(payload.get('fixed_enemy_bonus_review',[])),document_file=c['document_file'],enemy_force_estimate=c['enemy_force_estimate'])
    if payload.get('assembly_order_id'):project['assembly_order_id']=payload['assembly_order_id']
    if payload.get('preparation_scope'):project['preparation_scope']=payload['preparation_scope']
    if payload.get('equipment_rule_version')==1 or state['rules'].get('war_equipment_ratio',{}).get('version')==1:
        project['equipment_rule_version']=1
        if payload.get('equipment_pools'):project['equipment_pools']=copy.deepcopy(payload['equipment_pools'])
    from 작전보정 import validate_project
    from 보정공통 import normalize_reviews
    validate_project(project);normalize_reviews(state,project['fixed_enemy_bonus_review'])
    from 방어병력 import deployment
    project['defender_deployment']=deployment(project)
    from 전쟁지속력 import initialize as initialize_endurance
    initialize_endurance(project,c)
    state['projects'].append(project)
    state['peace_state']['campaign']={'id':c['id'],'project_id':ident}
    return project

def complete_stages(state,project_id,numbers):
    p=next((p for p in state['projects'] if p['id']==project_id and p['project_type']=='war_campaign'),None)
    if not p:raise ValueError('등록된 전쟁프로젝트 필요')
    if p.get('fronts'):raise ValueError('두 전선은 front_id를 지정한 전투 판정으로만 진행')
    if not isinstance(numbers,list) or not numbers or any(type(n) is not int or not 1<=n<=len(p['stages']) for n in numbers) or len(set(numbers))!=len(numbers):raise ValueError('완료 단계 번호 오류')
    before=set(p['completed_stages']);done=before|set(numbers)
    if done!=set(range(1,max(done)+1)):raise ValueError('앞 단계 완료 전 후속 단계 완료 처리 금지')
    p['completed_stages']=sorted(done)
    if len(done)==len(p['stages']) and p['status']=='진행 중':finish_war(state,p,'attacker','최종 단계 완료')
    return p

def finish_war(state,project,winner_side,reason):
    if project['status']!='진행 중':return
    attacker=project.get('attacker_side','player')
    winner=attacker if winner_side=='attacker' else ('enemy' if attacker=='player' else 'player')
    turn=state['period']['turn']
    project.update(status='승리' if winner=='player' else '패배',winner=winner,war_end_turn=turn,war_end_reason=reason)
    if winner=='player':project['victory_turn']=turn
    if project.get('preparation_scope')=='china-war-planning250':
        for bonus in state['explicit_bonuses']:
            if bonus.get('keyword')=='중국전쟁':bonus['active']=False
    from 전훈평가 import schedule as schedule_lessons
    schedule_lessons(state,project)
    state['peace_state']['status']='전투 종료·강화협상 대기'
    ident=project['id']+'-peace'
    if not any(x.get('id')==ident for x in state['scheduled_events']):
        state['scheduled_events'].append({'id':ident,'turn':turn+1,'field':'외','event_kind':'special','title':project['enemy']+' 전쟁 강화협상','topics':['점령지','포로','배상금'],'war_project_id':project['id'],'interaction_type':'actual_opposition','peace_winner':winner,'demanding_side':winner,'war_result_locked':True})

def advance(state,project_id,grade):
    from 전쟁손실 import movement_grade
    grade=movement_grade(grade)
    delta={'대실패':-1,'실패':0,'성공':1,'대성공':2}[grade]
    p=next((p for p in state['projects'] if p['id']==project_id and p['project_type']=='war_campaign'),None)
    if not p or p['status']!='진행 중':raise ValueError('진행 중인 전쟁프로젝트 필요')
    if p.get('fronts'):raise ValueError('두 전선은 front_id를 지정한 전투 판정으로만 진행')
    before=len(p['completed_stages']);after=max(0,min(len(p['stages']),before+delta))
    if after>before:complete_stages(state,project_id,list(range(before+1,after+1)))
    else:p['completed_stages']=list(range(1,after+1))
    return {'target':'전쟁 단계','before':before,'after':after}


def settle_battle(state,project_id,player_grade,front_id=None,tactic=None):
    project=next((p for p in state['projects'] if p['id']==project_id and p['project_type']=='war_campaign'),None)
    if not project or project['status']!='진행 중':raise ValueError('진행 중인 전쟁프로젝트 필요')
    if project.get('fronts'):return settle_front_battle(state,project,front_id,player_grade,tactic)
    defender=project.get('attacker_side','player')=='enemy'
    from 전쟁손실 import REVERSE,movement_grade
    attacker_grade=REVERSE[player_grade] if defender else player_grade
    before=project.get('attacker_endurance',6)
    previous=len(project['completed_stages'])
    change=advance(state,project_id,attacker_grade)
    from 방어병력 import redistribute
    movement=redistribute(project,previous,len(project['completed_stages']))
    if defender:change['target']='적 공격 진척 단계'
    after=max(0,before-{'대실패':2,'실패':1,'성공':0,'대성공':0}[movement_grade(attacker_grade)])
    project['attacker_endurance']=after
    if after==0:finish_war(state,project,'defender','공격자 전쟁지속력 소진')
    result=[change,{'target':('적 ' if defender else '우리 ')+'공격자 전쟁지속력','before':before,'after':after}]
    if movement:
        project['last_defender_movement']=movement
        project.setdefault('defender_movement_history',[]).append({'turn':state['period']['turn'],**movement})
    return result


def front_view(project,front_id):
    front=next((f for f in project.get('fronts',[]) if f['id']==front_id),None)
    if front is None:raise ValueError('전선 식별자 필요')
    view={**project,**front};view.pop('fronts',None)
    # 전선 이름과 전쟁 프로젝트 식별자를 구분한다.
    view['id']=project['id'];view['name']=project['name']+' / '+front['label']
    view['status']=project['status'];view['attacker_endurance']=project['attacker_endurance']
    return view


def register_front_plan(state,payload):
    c=pending_plan(state)
    if not c or payload.get('campaign_id')!=c['id']:raise ValueError('현재 전쟁의 미등록 단계표만 등록 가능')
    if not payload.get('user_instruction') or payload.get('final_goal')!=c['final_goal']:raise ValueError('최종목표·사용자 확정 필요')
    fronts=copy.deepcopy(payload['fronts'])
    if len(fronts)!=2 or [f.get('label') for f in fronts]!=['전쟁1','전쟁2']:raise ValueError('전쟁1·전쟁2 두 전선 필요')
    goals=payload.get('critical_objectives',[])
    if not goals or len(set(goals))!=len(goals):raise ValueError('핵심 목표 목록 오류')
    covered=[]
    for f in fronts:
        steps=f.get('stages',[])
        if not steps or [x.get('number') for x in steps]!=list(range(1,len(steps)+1)):raise ValueError('전선별 연속 단계 필요')
        if not f.get('route') or not f.get('final_goal'):raise ValueError('전선별 목표·경로 필요')
        f['completed_stages']=[];f.pop('attacker_endurance',None);f.pop('defender_deployment',None);f.pop('last_battle_turn',None)
        covered.extend(g for step in steps for g in step.get('critical_objectives',[]))
    if set(covered)!=set(goals):raise ValueError('핵심 목표의 전선 단계 연결 필요')
    ident=c['id']+'-project'
    if any(p['id']==ident for p in state['projects']):raise ValueError('전쟁프로젝트 중복')
    project={'id':ident,'name':c['enemy']+' 전쟁','field':'전','project_type':'war_campaign','status':'진행 중','enemy':c['enemy'],'enemy_country':payload.get('enemy_country',c['enemy']),'final_goal':c['final_goal'],'critical_objectives':copy.deepcopy(goals),'route':copy.deepcopy(payload.get('route',[])),'stages':[],'completed_stages':[],'fronts':fronts,'attacker_side':'player' if c.get('player_role','attacker')=='attacker' else 'enemy','attacker_endurance':6,'start_turn':c['declaration_turn'],'plan_source':'플레이어·대신 협의 확정','user_instruction':payload['user_instruction'],'airfields':copy.deepcopy(payload.get('airfields',[])),'enemy_national_scores':copy.deepcopy(payload.get('enemy_national_scores')),'fixed_enemy_bonus_review':copy.deepcopy(payload.get('fixed_enemy_bonus_review',[])),'document_file':c['document_file'],'enemy_force_estimate':c['enemy_force_estimate']}
    if payload.get('assembly_order_id'):project['assembly_order_id']=payload['assembly_order_id']
    if payload.get('preparation_scope'):project['preparation_scope']=payload['preparation_scope']
    if payload.get('equipment_rule_version')==1 or state['rules'].get('war_equipment_ratio',{}).get('version')==1:
        project['equipment_rule_version']=1
        if payload.get('equipment_pools'):project['equipment_pools']=copy.deepcopy(payload['equipment_pools'])
    from 작전보정 import validate_project
    from 보정공통 import normalize_reviews
    from 방어병력 import deployment
    validate_project(project);normalize_reviews(state,project['fixed_enemy_bonus_review'])
    for f in fronts:f['defender_deployment']=deployment(front_view(project,f['id']))
    from 전쟁지속력 import initialize as initialize_endurance
    initialize_endurance(project,c)
    state['projects'].append(project);state['peace_state']['campaign']={'id':c['id'],'project_id':ident}
    return project


def settle_front_battle(state,project,front_id,player_grade,tactic=None):
    from 장비재합류 import initialize,redistribute as redistribute_equipment
    initialize(state,project)
    f=next((f for f in project['fronts'] if f['id']==front_id),None)
    if f is None:raise ValueError('전선 식별자 필요')
    turn=state['period']['turn']
    if f.get('last_battle_turn')==turn:raise ValueError('전선별 턴당1회만 판정 가능')
    before=len(f['completed_stages'])
    if before==len(f['stages']):raise ValueError('완료 전선은 전투사건 없음')
    defender=project.get('attacker_side','player')=='enemy'
    from 전쟁손실 import REVERSE
    grade=REVERSE[player_grade] if defender else player_grade
    from 전쟁전술 import outcome
    delta,loss=outcome(tactic,grade)
    from 전시인력 import active,battle
    manpower_active=active(state,project)
    after=max(0,min(len(f['stages']),before+delta))
    manpower_changes=battle(state,project,f,grade,tactic,before,after) if manpower_active else []
    f['completed_stages']=list(range(1,after+1));f['last_battle_turn']=turn
    from 후방협공 import record_capture
    record_capture(project,f,before,after,turn)
    from 방어병력 import redistribute
    view=front_view(project,front_id);movement=None if manpower_active else redistribute(view,before,after)
    f['defender_deployment']=view['defender_deployment']
    redistribute_equipment(state,view,before,after)
    if movement:
        f['last_defender_movement']=movement
        f.setdefault('defender_movement_history',[]).append({'turn':turn,**movement})
    endurance=project['attacker_endurance'];project['attacker_endurance']=max(0,endurance-loss)
    return manpower_changes+[{'target':f['label']+' 단계','before':before,'after':after},{'target':'공유 공격자 전쟁지속력','before':endurance,'after':project['attacker_endurance']}]


def finalize_front_wars(state):
    # 같은 분기의 두 전투를 모두 계산한 뒤 종료한다. 지속력0의 패전이 우선한다.
    for p in state['projects']:
        if p.get('project_type')!='war_campaign' or p.get('status')!='진행 중' or not p.get('fronts'):continue
        if p['attacker_endurance']==0:finish_war(state,p,'defender','공유 공격자 전쟁지속력 소진')
        elif all(len(f['completed_stages'])==len(f['stages']) for f in p['fronts']):finish_war(state,p,'attacker','전쟁3·전쟁4 담당 거점 및 중간 연결축 확보·합류 완료' if p.get('convergence') else '등록된 모든 전선 필수 단계 완료')


def apply_stage_allocation(state,allocation):
    """공개 선택안의 전선 내 재배분을 준비 단계표에 적용한다. 전투/생산은 하지 않는다."""
    key=allocation['planning_key']
    if key!='china_war_planning250' or state['peace_state']['status']=='전쟁 중':
        raise ValueError('평시 승인 준비계획만 재배분 가능')
    project=copy.deepcopy(state[key]['detailed_campaign']['project_template'])
    front=next(f for f in project['fronts'] if f['id']==allocation['front_id'])
    stage=next(x for x in front['stages'] if x['number']==allocation['stage_number'])
    force=copy.deepcopy(allocation['player_force']);pool=front['allocation']
    counts=[force[k] for k in ('standing_divisions','reserve_divisions','marine_divisions')]
    if any(type(n) is not int or n<0 for n in counts):raise ValueError('사단 수 오류')
    if (force['standing_divisions']>pool['standing_divisions'] or force['reserve_divisions']>pool['reserve_divisions'] or force['marine_divisions']>pool['marines']):raise ValueError('전선 사단 배속 초과')
    if force['divisions']!=sum(counts) or force['personnel']!=counts[0]*12000+counts[1]*10000+counts[2]*6000:raise ValueError('사단 정원 합계 불일치')
    if force['rear_personnel']!=pool['total_personnel']-force['personnel']:raise ValueError('후속제대 합계 불일치')
    stage['forces']['player']=force
    stage['completion_condition']=allocation['completion_condition']
    stage['logistics']['transport_requirement']=allocation['transport_requirement']
    from 작전보정 import validate_project
    validate_project(project)
    state[key]['detailed_campaign']['project_template']=project
    state.setdefault('recent_policy_results',{})['landing_allocation']=copy.deepcopy(allocation)
