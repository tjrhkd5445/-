"""승인된 지속동원·양측 인력손실. 과거 전투와 장비 손실은 변경하지 않는다."""

def active(state,project):
    return bool(project.get('manpower') and state['period']['turn']>=state['rules']['war_manpower']['effective_from_turn'])

def initialize(state,project):
    if project.get('manpower'):return
    turn=state['period']['turn']
    project['manpower']={'effective_turn':turn,'last_quarter':turn-1,'countries':{},'history':[]}
    for side in ('player','enemy'):
        project['manpower']['countries'][side]={'training':0,'recruits':[],'transit':[],'home':6000 if side=='player' else 0,'support':0,'other_theater_new':0,'permanent':0,'recoveries':[],'recruited_total':0,'opening_home':6000 if side=='player' else 0}
    for f in project['fronts']:
        remaining=f['defender_deployment']['remaining_by_stage']
        f['manpower']={'player':f['allocation']['total_personnel']-24000,'enemy':sum(remaining.values()),'enemy_reserve':0,'player_reserve':0,'history':[]}
        project['manpower']['countries']['player']['transit'].append({'due':turn+1,'destination':'home','count':24000,'kind':'home_transfer'})

def current(project,stage,side):
    m=project.get('manpower')
    if not m:return None
    # 양측 공통: 현존 총원에서 현재 목표 밖의 명시 배치만 제외한다.
    defending='enemy' if project.get('attacker_side','player')=='player' else 'player'
    other=0
    if side==defending:
        other=sum(n for key,n in project['defender_deployment']['remaining_by_stage'].items() if key!=str(stage['number']))
    detached=m.get('detached_personnel',{}).get(side,0)
    if type(detached) is not int or detached<0:raise ValueError('후방·주둔 제외 인원은0이상 정수')
    return max(0,m[side]-other-detached)

def quarter(state):
    turn=state['period']['turn']
    from 동원기반 import refresh,estimate
    refresh(state)
    for p in state['projects']:
        if p.get('status')!='진행 중' or not active(state,p):continue
        m=p['manpower']
        if m['last_quarter']>=turn:continue
        rule=state['rules']['war_manpower']
        for side,c in m['countries'].items():
            arrivals={f['id']:{'new':0,'recovery':0} for f in p['fronts']}
            for item in list(c['recoveries']):
                if item['due']<=turn:
                    f=next(f for f in p['fronts'] if f['id']==item['front'])
                    f['manpower'][side]+=item['count'];f['manpower'][side+'_reserve']+=item['count'];arrivals[f['id']]['recovery']+=item['count'];c['recoveries'].remove(item)
            for item in list(c['transit']):
                if item['due']>turn and item.get('kind')!='new':continue
                destination=item['destination']
                if destination in ('home','support','other_theater_new'):c[destination]+=item['count']
                else:
                    f=next(f for f in p['fronts'] if f['id']==destination)
                    f['manpower'][side]+=item['count'];f['manpower'][side+'_reserve']+=item['count']
                    arrivals[f['id']]['new']+=item['count']
                c['transit'].remove(item)
            eligible=sum(x['count'] for x in c['recruits'] if x['due']<=turn)
            dynamic=state['rules'].get('mobilization_capacity',{})
            use_dynamic=turn>=dynamic.get('effective_turn',10**9)
            country='대한제국' if side=='player' else p.get('enemy_country',p['enemy'])
            cap=estimate(state,country)['trained'] if use_dynamic else state['historical_rule_snapshots']['mobilization_before261'][side]['trained']
            trained=min(cap,eligible);left=trained
            for item in c['recruits']:
                if item['due']<=turn:
                    n=min(left,item['count']);item['count']-=n;left-=n
            c['recruits']=[x for x in c['recruits'] if x['count']]
            fronts=[f for f in p['fronts'] if len(f['completed_stages'])<len(f['stages'])]
            allocation=({f['id']:1 for f in fronts} or {'home':1}) if use_dynamic else state['historical_rule_snapshots']['mobilization_before261'][side]['allocation']
            denominator=sum(allocation.values());assigned=0
            for dest,count in allocation.items():
                n=trained*count//denominator;assigned+=n
                if dest in ('home','support','other_theater_new'):c[dest]+=n
                else:
                    f=next(f for f in p['fronts'] if f['id']==dest)
                    f['manpower'][side]+=n;f['manpower'][side+'_reserve']+=n
                    arrivals[f['id']]['new']+=n
            if trained>assigned:c['home']+=trained-assigned
            waiting=sum(x['count'] for x in c['recruits']);recruited=min(cap if use_dynamic else state['historical_rule_snapshots']['mobilization_before261'][side]['recruit'],max(0,2*cap-waiting))
            c['recruits'].append({'due':turn+1,'count':recruited});c['recruited_total']+=recruited;c['training']=waiting+recruited
            m['history'].append({'turn':turn,'side':side,'recruited':recruited,'trained':trained,'training':c['training'],'front_arrivals':arrivals})
        m['last_quarter']=turn

def remove(state,p,f,side,count,permanent_fraction,kind):
    c=p['manpower']['countries'][side];turn=state['period']['turn'];m=f['manpower']
    count=min(count,m[side]);permanent=count*permanent_fraction//100;recoverable=count-permanent
    m[side]-=count;c['permanent']+=permanent
    if side=='enemy':
        remaining=f['defender_deployment']['remaining_by_stage'];left=count
        k=str(len(f['completed_stages'])+1)
        for key in [k]+[x for x in remaining if x!=k]:
            n=min(left,remaining.get(key,0));remaining[key]-=n;left-=n
        m['enemy_reserve']=max(0,m['enemy_reserve']-left)
    else:m['player_reserve']=min(m['player_reserve'],m[side])
    for due,n in [(turn+2,recoverable//2),(turn+4,recoverable-recoverable//2)]:
        if n:c['recoveries'].append({'due':due,'front':f['id'],'count':n,'kind':kind})
    return count

def battle(state,p,f,grade,tactic,before,after):
    rule=state['rules']['war_manpower'];stage=f['stages'][before];view={**p,**f};turn=state['period']['turn']
    rates=list(rule['battle_rates'][grade])
    attacker=p.get('attacker_side','player');defender='enemy' if attacker=='player' else 'player'
    losses={};engaged={side:current(view,stage,side) for side in ('player','enemy')}
    basis=min(engaged.values())
    for side,rate in [(attacker,rates[0]),(defender,rates[1])]:
        n=basis*rate//100;losses[side]=remove(state,p,f,side,n,30,'battle')
    if after>before:
        remaining=f['defender_deployment']['remaining_by_stage'];survivors=0
        for n in range(before+1,after+1):survivors+=remaining[str(n)];remaining[str(n)]=0
        if after<len(f['stages']):remaining[str(after+1)]+=survivors
        else:f['manpower']['enemy_reserve']+=survivors
    elif after<before:
        remaining=f['defender_deployment']['remaining_by_stage'];origin=str(before+1);dest=str(after+1)
        remaining[dest]+=remaining[origin];remaining[origin]=0
    row={'turn':turn,'engaged':engaged,'losses':losses,'grade':grade,'tactic':tactic,'advance':after-before,'loss_basis':basis,'loss_rates':rates}
    f['manpower']['history'].append(row)
    return [{'target':f['label']+' '+('우리' if side=='player' else '적')+' 전투이탈','before':engaged[side],'after':engaged[side]-losses[side]} for side in ('player','enemy')]

def end_quarter(state):
    return None

def report(state,p):
    if not p.get('manpower'):return ''
    import copy
    m=p['manpower'];r=copy.deepcopy(state['rules']['war_manpower'])
    r.update(player={},enemy={})
    if 'mobilization_capacity' in state['rules']:
        from 동원기반 import estimate
        for side,country in [('player','대한제국'),('enemy',p.get('enemy_country',p['enemy']))]:
            n=estimate(state,country)['trained'];r[side]['recruit']=n;r[side]['trained']=n
    lines=['## 지속 동원·인력 현황 — 258턴부터 적용','전선 폭 계산 없음. 과거 손실·판정은 소급 변경하지 않는다. 기존 단계별 배치는 최초계획이며 현재 인력은 아래 별도 원장을 따른다.','', '261턴부터 신규 모집·전력화 기준. 기존 훈련 대기·확정 병력은 유지.','| 구분 | 대한제국 | 중국 |','|---|---:|---:|',f"| 분기 모집 목표 | {r['player']['recruit']:,} | {r['enemy']['recruit']:,} |",f"| 분기 전력화 상한 | {r['player']['trained']:,} | {r['enemy']['trained']:,} |"]
    for key,label in [('training','훈련 대기'),('home','본토·중앙예비'),('support','신규 외부지원'),('permanent','258턴 이후 복귀 불가')]:
        lines.append('| '+label+' | '+' | '.join(f"{m['countries'][side][key]:,}" for side in ('player','enemy'))+' |')
    lines+=['','| 전선 | 우리 현존 | 적 현존 | 현재 우리 교전 투입 | 현재 적 교전 투입 |','|---|---:|---:|---:|---:|']
    for f in p['fronts']:
        n=len(f['completed_stages']);view={**p,**f};stage=f['stages'][min(n,len(f['stages'])-1)]
        engaged=[current(view,stage,side) if n<len(f['stages']) else 0 for side in ('player','enemy')]
        lines.append(f"| {f['label']} | {f['manpower']['player']:,} | {f['manpower']['enemy']:,} | {engaged[0]:,} | {engaged[1]:,} |")
    lines+=['','모집 다음분기 훈련·무장 완료 후 배정 전선에 즉시 합류.','사단 내부 지원은 정원 포함. 사단 외부 지원은 별도 신병에서 편성하며 세부 편제 미확정.','양측 동일: 전선 현존 병력에서 다른 거점·명시 후방 배치만 제외해 투입. 과거 단계별 계획은 투입 상한이 아님.','전투손실은 양측 중 적은 교전 병력 기준. 공격/방어: 대실패12/1%, 실패7/3%, 성공3/7%, 대성공1/12%. 전술·험지 손실률 가감 없음.','전투이탈30% 복귀불가, 나머지2·4분기 후 절반씩 복귀.','생존 방어군은 다음 방어선으로 이동하며70% 자동 소멸 없음.','중국 일본전구 신규 배분은 별도 인력계정으로 누적하며 기존 일본 간이D6 전황을 인원으로 환산하지 않는다.']
    for f in p['fronts']:
        for row in f['manpower']['history']:
            if 'noncombat' in row:continue
            lines.append(f"\n{f['label']} 인력 기록: {row}")
    return '\n'.join(lines)
