"""중국전쟁 전쟁4의 후속 진군을 전쟁3 후방 거점에 역순 연결한다.

전투목표의 담당만 이전한다. 점령·병력손실·주사위는 생성하지 않는다.
원 단계표는 별도로 보존하고 실제 방어병력과 기반 연결은 한 전선에만 둔다.
"""
import copy


def enabled(project):return project.get('convergence',{}).get('rear_assault',{}).get('enabled',False)


def reserve_targets(state,project):
    if not enabled(project) or project['status']!='진행 중':return []
    rule=project['convergence']['rear_assault']
    source=next(f for f in project['fronts'] if f['id']==rule['source_front'])
    attacker=next(f for f in project['fronts'] if f['id']==rule['attacking_front'])
    # 최대2단계 진군에 필요한 미확보 목표만 사전 연결한다.
    spare=max(0,len(attacker['completed_stages'])+2-len(attacker['stages']))
    transferred=[]
    while spare and len(source['stages'])>len(source['completed_stages']):
        original=source['stages'][-1];old_number=original['number'];new_number=len(attacker['stages'])+1
        # 현재 승인 중국전쟁 후방 구간은 적 전차·함선·항공기가 없다.
        enemy=original['forces']['enemy']
        if enemy.get('tanks',0) or any(enemy.get('ships',{}).values()) or any(enemy.get('aircraft',{}).values()):
            raise ValueError('후방 거점 적 장비의 고유 배분 검토 필요')
        stage=copy.deepcopy(original)
        stage.update(number=new_number,shared_origin={'front_id':source['id'],'stage':old_number})
        stage['forces']['player']=copy.deepcopy(attacker['stages'][-1]['forces']['player'])
        # 새 목표까지 승인된 지원 자료가 없으면 지상군만 연결한다.
        stage['military_fields']=['육군'];stage['air_operations']={}
        stage['forces']['player']['ships']={};stage['forces']['player']['aircraft']={}
        stage['forces']['player'].pop('aircraft_models',None)
        stage['support_review']={'basis':'후방 협공 구간은 전쟁4 지상배속 유지·해공군 지원은 목표별 승인 전 미적용'}
        original_remaining=source['defender_deployment']['remaining_by_stage'].pop(str(old_number))
        reinforcement=source['defender_deployment']['reinforcements_by_stage'].pop(str(old_number),0)
        attacker['defender_deployment']['remaining_by_stage'][str(new_number)]=original_remaining
        attacker['defender_deployment']['reinforcements_by_stage'][str(new_number)]=reinforcement
        # 담당 이전은 같은 적 병력의 위치 표기만 변경한다. 총량·회복·손실은 유지.
        for front,sign in ((source,-1),(attacker,1)):
            front['manpower']['enemy']+=sign*original_remaining
            front['defender_deployment']['initial_total']+=sign*original_remaining
        attacker.setdefault('basis_stage_links',{})[str(new_number)]=source.get('basis_stage_links',{}).pop(str(old_number),[])
        source['stages'].pop();attacker['stages'].append(stage)
        source['airfields']=[b for b in source.get('airfields',[]) if b['available_from_stage']<=len(source['stages'])]
        for base in source['airfields']:
            if 'available_through_stage' in base:base['available_through_stage']=min(base['available_through_stage'],len(source['stages']))
        source['route']=[x['objective'] for x in source['stages']]
        attacker['route']=[x['objective'] for x in attacker['stages']]
        row={'turn':state['period']['turn'],'source_stage':old_number,'attacking_stage':new_number,
             'objective':stage['objective'],'defender_personnel':original_remaining,'status':'담당 이전·미점령'}
        rule.setdefault('transfers',[]).append(row);transferred.append(row);spare-=1
    return transferred


def record_capture(project,front,before,after,turn):
    if not enabled(project) or front['id']!=project['convergence']['rear_assault']['attacking_front']:return []
    rows=[]
    for stage in front['stages'][before:after]:
        if not stage.get('shared_origin'):continue
        row={'turn':turn,'objective':stage['objective'],'source_front':stage['shared_origin']['front_id'],
             'source_stage':stage['shared_origin']['stage'],'attacking_stage':stage['number']}
        project['convergence']['rear_assault'].setdefault('captures',[]).append(row);rows.append(row)
    return rows
