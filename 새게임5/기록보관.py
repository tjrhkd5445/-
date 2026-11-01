"""현재 상태를 작게 유지한다. 보관 파일은 명시 조회 때만 읽는다."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile


def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2,default=str)+'\n'


def write_segment(folder, label, payload):
    data=encode(payload).encode()
    token=hashlib.sha256(data).hexdigest()
    folder=Path(folder)/'기록보관';folder.mkdir(parents=True,exist_ok=True)
    path=folder/(label+'-'+token+'.json')
    # 내용 주소 방식: 재시도는 같은 파일을 사용하며 기존 기록을 덮어쓰지 않는다.
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
            temp=Path(f.name)
            try:f.write(data);f.flush();os.fsync(f.fileno())
            except BaseException:temp.unlink(missing_ok=True);raise
        os.replace(temp,path)
    return path


def add_statistics(state, removed):
    counts=state.setdefault('opportunity_counts',{})
    def add(node,field,key,value=1):
        row=counts.setdefault(node+'|'+field,dict(offered=0,selected=0,executed=0,successes=0))
        row[key]+=value
    offered={(r['event_id'],r.get('node_id'),r['score']) for r in removed.get('offered_opportunities',[]) if r['country']=='조선' and r.get('node_id')}
    for _,node,field in offered:add(node,field,'offered')
    for collection,key in [('selected_opportunities','selected'),('opportunities','executed')]:
        for record in removed.get(collection,[]):
            if key=='selected' and record['stage']!='immediate':continue
            targets={(t.get('node_id'),t['score']) for t in record['targets'] if t['country']=='조선' and t.get('node_id')}
            for node,field in targets:
                add(node,field,key)
                if key=='executed' and record['grade'] in ('성공','대성공','초성공'):add(node,field,'successes')


def compact(state, folder):
    """과거 데이터만 이동. 수치·역량·현재 판정·진행사업은 유지한다."""
    s=copy.deepcopy(state)
    if 'recent_event_concepts' in s:
        s['recent_event_concepts']=[r for r in s['recent_event_concepts'] if s['quarter_index']-9<=r['quarter']<=s['quarter_index']]
    q=s['quarter_index'];visible=q if s['phase']=='open' or not s['started'] else q-1
    buckets={}
    def archive(key,value,quarter=None):
        label='이관이력' if quarter is None else f'{1836+quarter//4}Q{quarter%4+1}'
        bucket=buckets.setdefault(label,{})
        if isinstance(value,dict):bucket.setdefault(key,{}).update(value)
        else:bucket.setdefault(key,[]).extend(value)
    # 완료 판정·자동 완료 각각 발생한 분기에만 전달한다.
    reports={r['record']['id']:r for r in s.get('completion_reports',[])}
    for record in s['results']:
        if record['kind']=='completion':
            reports[record['id']]={'record':copy.deepcopy(record),'report_through_quarter':record['quarter']}
    s['completion_reports']=[]
    for report in reports.values():
        report['report_through_quarter']=report['record']['quarter']
        if report['record']['quarter']==visible:s['completion_reports'].append(report)
        else:archive('completion_reports',[report],report['record']['quarter'])
    removed_events={k:v for k,v in s['events'].items() if v['quarter']<visible}
    for ident,event in removed_events.items():
        archive('events',{ident:event},event['quarter']);del s['events'][ident]
    lists=['results','transactions','settlements','growth_audit','central_growth_audit','opportunities','offered_opportunities','selected_opportunities','history_review']
    for key in lists:
        kept=[];removed=[]
        for item in s.get(key,[]):
            # 역사 후보 검토는 현 분기의 기록이며 다음 편성에서 교체된다.
            quarter=item.get('quarter',visible)
            if quarter<visible:
                archive(key,[item],quarter);removed.append(item)
            else:kept.append(item)
        s[key]=kept
        if key in ('opportunities','offered_opportunities','selected_opportunities'):add_statistics(s,{key:removed})
    for key in list(s):
        if key.endswith(('_audit','_revalidations','_corrections','_restorations')) or key in ('rule_revalidations','legacy_modifier_requests'):
            if key in ('growth_audit','central_growth_audit'):continue
            if s[key]:archive(key,s.pop(key))
    for key in ('modifier_requests','capacity_requests'):
        current_policies={c['policy_id'] for event in list(s['events'].values())+s.get('event_drafts',[]) for c in event.get('choices',[])}
        old=[r for r in s.get(key,[]) if r['policy_id'] not in current_policies]
        if old:archive(key,old)
        if key in s:s[key]=[r for r in s[key] if r['policy_id'] in current_policies]
    for key in ('special_events','player_event_requests','held_events'):
        kept=[]
        for r in s.get(key,[]):
            quarter=r.get('quarter',r.get('target_quarter',visible))
            if quarter<visible and (key!='special_events' or r['status']=='completed'):archive(key,[r],quarter)
            else:kept.append(r)
        if key in s:s[key]=kept
    for pid,project in list(s['projects'].items()):
        if project['status'] not in ('active','delayed','awaiting_start') and not any(r['id']==pid for r in s['results']):
            archive('projects',{pid:project})
            s.setdefault('completed_assets',{})[pid]={'title':project['title'],'status':project['status'],'source_event':project['source_event']}
            del s['projects'][pid]
    for key,value in list(s['draws'].items()):
        event=next((e for ident,e in removed_events.items() if key.startswith(ident+':')),None)
        if event is not None:
            archive('draws',{key:value},event['quarter']);del s['draws'][key]
    # 정산을 끝낸 연간 누적값은 다시 계산하지 않는다.
    for key in ('growth_accrual','central_growth_accrual'):
        for token,value in list(s[key].items()):
            year=json.loads(token)[0]
            if 'growth:'+str(year) in s['settled']:
                archive(key,{token:value});del s[key][token]
    for effect in list(s['effects']):
        if effect['end']<=q:
            archive('effects',[effect]);s['effects'].remove(effect)
    # 종료 직후 보고용 한 분기는 유지하지만 정본 보관본은 종료 즉시 저장한다.
    if s['phase']=='ready' and s['started']:
        label=f'{1836+visible//4}Q{visible%4+1}'
        bucket=buckets.setdefault(label,{})
        bucket['closed_quarter']={key:s.get(key) for key in ['events','results','settlements','draws','schedule','history_review','transactions','growth_audit','central_growth_audit']}
    for label,payload in buckets.items():write_segment(folder,label,payload)
    followups=[r for r in s.get('followups',[]) if r.get('kind')!='project']
    for pid,project in s['projects'].items():
        if project['status'] in ('active','delayed','awaiting_start'):
            followups.append({'id':pid,'kind':'project','title':project['title'],'due':(project['auto_start_quarter'] if project['status']=='awaiting_start' else project.get('auto_complete_quarter',project['due'])),'status':'pending','source_event':project['source_event']})
    s['followups']=followups
    s.setdefault('active_commitments',[])
    s['history_storage_version']=1
    return s


def read_quarter(folder,year,quarter):
    """명시 요청한 한 분기의 기록만 조회한다. 일상 처리에서는 호출하지 않는다."""
    if not isinstance(year,int) or not isinstance(quarter,int) or not 1<=quarter<=4:raise ValueError('연도/분기 오류')
    paths=sorted((Path(folder)/'기록보관').glob(f'{year}Q{quarter}-*.json'))
    return [json.loads(p.read_text()) for p in paths]
