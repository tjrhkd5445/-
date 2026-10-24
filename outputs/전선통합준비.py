"""휴전 중 기존 전선 잔존 전력을 통합한다. 선전포고·전투·점령은 하지 않는다."""
import copy


def prepare(state,source_project_id,front_ids,number=5):
    ident=f'front{number}-preparation'
    existing=next((p for p in state['projects'] if p['id']==ident),None)
    if existing:return existing
    if state['peace_state']['status']!='휴전 중':raise ValueError('휴전 유지 통합준비 명령만 처리')
    project=next(p for p in state['projects'] if p['id']==source_project_id)
    if project['status']=='진행 중':raise ValueError('진행 중인 전투 원장 임의 통합 금지')
    fronts=[next(f for f in project['fronts'] if f['id']==key) for key in front_ids]
    if any(f.get('redeployed_to') for f in fronts):raise ValueError('이미 다른 곳으로 이관한 전력')
    snapshots=[];force={'personnel':0,'included_reserve_personnel':0,'tanks':0,'ships':{},'aircraft':{},'aircraft_models':{},'fleets':[]}
    for f in fronts:
        pool=project['equipment_pools']['player']['fronts'][f['id']]
        snapshots.append({'front_id':f['id'],'manpower':copy.deepcopy(f['manpower']),'allocation':copy.deepcopy(f['allocation']),
                          'equipment_pool':copy.deepcopy(pool)})
        force['included_reserve_personnel']+=f['manpower'].get('player_reserve',0)
        force['personnel']+=f['manpower']['player'];force['tanks']+=pool['tanks'];force['fleets']+=f['allocation'].get('fleets',[])
        for category in ('ships','aircraft'):
            for name,count in pool[category].items():force[category][name]=force[category].get(name,0)+count
        for mission,models in pool.get('aircraft_models',{}).items():
            for model,count in models.items():
                dest=force['aircraft_models'].setdefault(mission,{});dest[model]=dest.get(model,0)+count
    if len(set(force['fleets']))!=len(force['fleets']):raise ValueError('동일 함대 중복 배속')
    # 이미 확보된 거점을 제외한 중국 잔여3거점. 적 현재 배치만 참조·예비 자동합산 금지.
    targets=[]
    for objective in ('난창','광저우','광둥 해안 잔여거점'):
        found=[(f,st) for f in fronts for st in f['stages'] if st['objective']==objective and st['number'] not in f['completed_stages']]
        if len(found)!=1:raise ValueError('미확보 거점 원장 확인 필요: '+objective)
        f,st=found[0]
        targets.append({'number':len(targets)+1,'objective':objective,'source_front':f['id'],'source_stage':st['number'],
            'defender_current':f['defender_deployment']['remaining_by_stage'][str(st['number'])],
            'terrain':copy.deepcopy(st['terrain']),'original_stage_plan':copy.deepcopy(st),
            'commitment':'통합 전력 전부 배속. 실제 교전·함포·항공 출격은 별도 공격 승인과 목표별 지원조건 확인 후',
            'support_status':'기존 확인 기지/함대 범위만 사용·목표 변경 거리/반경 재검증 필요'})
    plan={'id':ident,'name':f'전선{number} — 중국 잔여거점 통합작전 준비','field':'군','project_type':'war_preparation',
          'front_id':f'front{number}','label':f'전쟁{number}','status':'휴전 유지·재배치 및 공격 준비','due':'휴전 종료·별도 공격 개시 명령 대기',
          'start_turn':state['period']['turn'],'enemy':'중화민국','source_project_id':source_project_id,'source_fronts':list(front_ids),
          'force':force,'source_snapshots':snapshots,'stages':targets,'completed_stages':[],
          'attack_authorized':False,'war_declared':False,'cash_cost':0,'new_equipment_included':False,
          'prisoner_exchange_unchanged':True,'activation_requirement':'휴전 유지 중 공격 불가. 개시 전 휴전 상태·적 현재배치·군종지원조건·새 전쟁 지속력 규칙 확정',
          'resource_ownership':'원 전선에서 통합준비 전선으로 1회 이전·원 전선 과거 전투/배치 기록은 출처 스냅샷으로 보존'}
    # 현존 전력을 빼고 준비전선에 단일 배속한다. 과거 전투/단계표는 수정하지 않는다.
    for f in fronts:
        f['manpower']['player']=0;f['manpower']['player_reserve']=0
        f['redeployed_to']=ident;f['redeployment_turn']=state['period']['turn']
        f['allocation']['current_personnel']=0;f['allocation']['current_assignment']='전선5 이관 완료·과거 배치는 통합준비 출처 스냅샷 참조'
        for key in ('total_personnel','combat_personnel','support_personnel','tanks','fighters','bombers'):
            if key in f['allocation']:f['allocation'][key]=0
        f['allocation']['fleets']=[]
        f['allocation']['ships']={k:0 for k in f['allocation'].get('ships',{})}
        pool=project['equipment_pools']['player']['fronts'][f['id']]
        pool.update(tanks=0,ships={k:0 for k in pool['ships']},aircraft={k:0 for k in pool['aircraft']},
                    aircraft_models={m:{k:0 for k in v} for m,v in pool.get('aircraft_models',{}).items()})
    state['projects'].append(plan)
    return plan
