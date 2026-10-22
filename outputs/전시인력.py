"""승인된 지속동원·양측 인력손실. 과거 전투와 장비 손실은 변경하지 않는다."""
from fractions import Fraction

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
        f['manpower']={'player':f['allocation']['total_personnel']-24000,'enemy':sum(remaining.values()),'enemy_reserve':0,'player_reserve':0,'history':[],'noncombat_rate':'0.01','supply_connected':True}
        project['manpower']['countries']['player']['transit'].append({'due':turn+1,'destination':'home','count':24000,'kind':'home_transfer'})
        for stage in f['stages'][len(f['completed_stages']):]:
            stage['logistics']['personnel_supply_cap']=stage['forces']['player']['personnel']
            stage['logistics']['supply_cap_basis']='기존 승인 단계 투입 규모 유지·증대는 수송 검증 후 별도 승인'

def current(project,stage,side):
    m=project.get('manpower')
    if not m:return None
    if side=='player':
        cap=stage.get('logistics',{}).get('personnel_supply_cap',stage['forces'][side]['personnel'])
        return min(m[side],stage['forces'][side]['personnel'],cap)
    return min(m[side],project['defender_deployment']['remaining_by_stage'][str(stage['number'])]+m.get('enemy_reserve',0))

def quarter(state):
    turn=state['period']['turn']
    for p in state['projects']:
        if p.get('status')!='진행 중' or not active(state,p):continue
        m=p['manpower']
        if m['last_quarter']>=turn:continue
        rule=state['rules']['war_manpower']
        for side,c in m['countries'].items():
            for item in list(c['recoveries']):
                if item['due']<=turn:
                    f=next(f for f in p['fronts'] if f['id']==item['front'])
                    f['manpower'][side]+=item['count'];f['manpower'][side+'_reserve']+=item['count'];c['recoveries'].remove(item)
            for item in list(c['transit']):
                if item['due']>turn:continue
                destination=item['destination']
                if destination in ('home','support','other_theater_new'):c[destination]+=item['count']
                else:
                    f=next(f for f in p['fronts'] if f['id']==destination)
                    if not f['manpower']['supply_connected']:continue
                    f['manpower'][side]+=item['count'];f['manpower'][side+'_reserve']+=item['count']
                c['transit'].remove(item)
            eligible=sum(x['count'] for x in c['recruits'] if x['due']<=turn)
            cap=rule[side]['trained'];trained=min(cap,eligible);left=trained
            for item in c['recruits']:
                if item['due']<=turn:
                    n=min(left,item['count']);item['count']-=n;left-=n
            c['recruits']=[x for x in c['recruits'] if x['count']]
            allocation=rule[side]['allocation'];assigned=0
            for dest,count in allocation.items():
                n=trained*count//cap;assigned+=n
                c['transit'].append({'due':turn+1,'destination':dest,'count':n,'kind':'new'})
            if trained>assigned:c['transit'].append({'due':turn+1,'destination':'home','count':trained-assigned,'kind':'new'})
            waiting=sum(x['count'] for x in c['recruits']);recruited=min(rule[side]['recruit'],max(0,2*cap-waiting))
            c['recruits'].append({'due':turn+1,'count':recruited});c['recruited_total']+=recruited;c['training']=waiting+recruited
            m['history'].append({'turn':turn,'side':side,'recruited':recruited,'trained':trained,'training':c['training']})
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
    rates=list(rule['battle_rates'][grade]);rates[0]+=rule['tactic_adjustment'].get((tactic or {}).get('key'),0)
    if stage.get('terrain',{}).get('kind') in rule['high_loss_terrain']:rates[0]+=1
    attacker=p.get('attacker_side','player');defender='enemy' if attacker=='player' else 'player'
    losses={};engaged={side:current(view,stage,side) for side in ('player','enemy')}
    for side,rate in [(attacker,rates[0]),(defender,rates[1])]:
        n=engaged[side]*rate//100;losses[side]=remove(state,p,f,side,n,30,'battle')
    if after>before:
        remaining=f['defender_deployment']['remaining_by_stage'];survivors=0
        for n in range(before+1,after+1):survivors+=remaining[str(n)];remaining[str(n)]=0
        if after<len(f['stages']):remaining[str(after+1)]+=survivors
        else:f['manpower']['enemy_reserve']+=survivors
    elif after<before:
        remaining=f['defender_deployment']['remaining_by_stage'];origin=str(before+1);dest=str(after+1)
        remaining[dest]+=remaining[origin];remaining[origin]=0
    row={'turn':turn,'engaged':engaged,'losses':losses,'grade':grade,'tactic':tactic,'advance':after-before}
    f['manpower']['history'].append(row)
    return [{'target':f['label']+' '+('우리' if side=='player' else '적')+' 전투이탈','before':engaged[side],'after':engaged[side]-losses[side]} for side in ('player','enemy')]

def end_quarter(state):
    turn=state['period']['turn']
    for p in state['projects']:
        if not active(state,p) or p.get('status') not in ('진행 중','승리','패배'):continue
        if p.get('war_end_turn',turn)<turn:continue
        if p['manpower'].get('last_attrition',0)>=turn:continue
        for f in p['fronts']:
            rate=Fraction(f['manpower']['noncombat_rate']);row={'turn':turn,'noncombat':{}}
            for side in ('player','enemy'):
                n=int(f['manpower'][side]*rate);row['noncombat'][side]=remove(state,p,f,side,n,10,'noncombat')
            f['manpower']['history'].append(row)
        p['manpower']['last_attrition']=turn

def report(state,p):
    if not p.get('manpower'):return ''
    m=p['manpower'];r=state['rules']['war_manpower']
    lines=['## 지속 동원·인력 현황 — 258턴부터 적용','전선 폭 계산 없음. 과거 손실·판정은 소급 변경하지 않는다. 기존 단계별 배치는 최초계획이며 현재 인력은 아래 별도 원장을 따른다.','', '| 구분 | 대한제국 | 중국 |','|---|---:|---:|',f"| 분기 모집 목표 | {r['player']['recruit']:,} | {r['enemy']['recruit']:,} |",f"| 분기 전력화 상한 | {r['player']['trained']:,} | {r['enemy']['trained']:,} |"]
    for key,label in [('training','훈련 대기'),('home','본토·중앙예비'),('support','신규 외부지원'),('permanent','258턴 이후 복귀 불가')]:
        lines.append('| '+label+' | '+' | '.join(f"{m['countries'][side][key]:,}" for side in ('player','enemy'))+' |')
    lines+=['','| 전선 | 우리 현존 | 적 현존 | 현재 우리 교전 투입 | 현재 적 교전 투입 |','|---|---:|---:|---:|---:|']
    for f in p['fronts']:
        n=len(f['completed_stages']);view={**p,**f};stage=f['stages'][min(n,len(f['stages'])-1)]
        engaged=[current(view,stage,side) if n<len(f['stages']) else 0 for side in ('player','enemy')]
        lines.append(f"| {f['label']} | {f['manpower']['player']:,} | {f['manpower']['enemy']:,} | {engaged[0]:,} | {engaged[1]:,} |")
    lines+=['','모집 다음분기 훈련·무장 완료, 이후1분기 수송. 258턴 신규 도착0명. 본토전환48,000명은259턴 도착 예정.','사단 내부 지원은 정원 포함. 사단 외부 지원은 별도 신병에서 편성하며 세부 편제 미확정.','투입 상한은 기존 승인 편제·보급 규모 유지. 초과병력은 후방대기, 보급 단절시 증원 도착 연기.','전투손실(공격/방어): 대실패10/3%, 실패6/4%, 성공4/7%, 대성공3/10%. 공격측 신중−1%p·균형0·돌파+1%p, 지정 험지+1%p.','비전투 이탈: 양호0.5%·불안1%·단절2%. 전투이탈30%·비전투이탈10% 복귀불가, 나머지2·4분기 후 절반씩 복귀.','후속 방어선 철수·무력화 및 보급 확인 없이는 추가 진군 불가. 생존 방어군은 다음 방어선으로 이동하며70% 자동 소멸 없음.','중국 일본전구 신규 배분은 별도 인력계정으로 누적하며 기존 일본 간이D6 전황을 인원으로 환산하지 않는다.']
    for f in p['fronts']:
        for row in f['manpower']['history']:lines.append(f"\n{f['label']} 인력 기록: {row}")
    return '\n'.join(lines)
