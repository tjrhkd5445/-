"""등록된 전쟁의 개요·전력 비교를 고정 출력틀에서 생성한다."""
from pathlib import Path
import re

def own_forces(state):
    m=state['military_inventory_report'];a=m['army'];mar=m['marines']
    return {'divisions':{'상비':a['active_divisions'],'예비':a['reserve_divisions'],'해병':mar['divisions']},'personnel':{'상비':a['standing_personnel'],'예비 동원정원':a['reserve_mobilization_personnel'],'해병':mar['personnel']},'tanks':m['ground_equipment'].get('표준전차'),'ships':{{'patrol_boats':'경비정','destroyers':'구축함','cruisers':'순양함','armored_cruisers':'장갑순양함','battleships':'전함'}[k]:v for k,v in m['navy']['holdings'].items()},'aircraft':m['aircraft']}

def render(state,source):
    """기존 호출 호환: 상세 전력 비교 문서를 반환한다."""
    from 전쟁고정출력 import render_comparison
    return render_comparison(state,source)

def render_documents(state,source):
    from 전쟁고정출력 import render_overview
    from 전시인력 import report
    from 동원기반 import report as mobilization_report
    extra=report(state,source)+'\n\n'+mobilization_report(state)
    if source.get('convergence'):
        from 전쟁고정출력 import table
        extra+='\n\n## 협공·합류 종전 조건\n\n'+table('rules',[[k,v] for k,v in source['convergence'].items() if k!='rear_assault'])
    rear=source.get('convergence',{}).get('rear_assault',{})
    if rear.get('enabled'):
        extra+='\n\n## 전쟁4 후방 협공\n\n난창 이후 광둥 해안 잔여거점 → 광저우 → 사오관 순으로 전쟁3 후방을 확보한다. 담당 이전은 점령이 아니며 기존 진군 한도는 유지한다. 전쟁3이 먼저 확보한 거점은 제외한다.\n\n'
        extra+=table('rules',[[f"전쟁3 원{r['source_stage']} → 전쟁4 {r['attacking_stage']}",r['objective']+' · 담당 이전·미점령(실제 점령은 아래 확정 이력 참조)'] for r in rear.get('transfers',[])])
        if rear.get('captures'):extra+='\n\n'+table('rules',[[str(r['turn'])+'턴',r['objective']+' 확보'] for r in rear['captures']])
    preparations=[p for p in state['projects'] if p.get('project_type')=='war_preparation' and p.get('source_project_id')==source['id']]
    for preparation in preparations:
        force=preparation['force']
        extra+='\n\n## '+preparation['name']+'\n\n'+preparation['status']+'. 공격·점령은 미실행.\n\n'
        extra+=table('rules',[['병력',force['personnel']],['전차',force['tanks']],['함선',force['ships']],['항공기',force['aircraft']],['목표',[st['objective'] for st in preparation['stages']]],['기존 전선','전선3·4 현 전력은 전선5로 이관. 원 전선의 기존 단계별 배치는 과거 기록.']])
    links=[[f['label'],f['basis_stage_links']] for f in source.get('fronts',[]) if f.get('basis_stage_links')]
    if links:
        from 전쟁고정출력 import table
        extra+='\n\n## 확대 전선·기반 거점 연결\n\n'+table('rules',links)
    if source.get('redeployments'):
        from 전쟁고정출력 import table
        extra+='\n\n## 전선 재배치 기록\n\n'+table('rules',[[str(r['turn'])+'턴',r] for r in source['redeployments']])
    if source.get('fronts') and state.get('japan_fronts'):
        from 출력틀 import fill
        j=state['japan_fronts'];rows=[]
        for f in j['fronts']:
            n=f['completed_stages'];route=f['route']
            rows.append('| '+' | '.join([f['name'],str(n)+'/'+str(len(route)),route[n-1] if n else '상륙 전',route[n] if n<len(route) else '완료'])+' |')
        extra+='\n\n'+fill('war_japan_status',status=j['status'],endurance=j['endurance'],rows='\n'.join(rows))
    if source.get('enemy_country')=='중화민국' and 'mobilization_capacity' in state['rules']:
        from 전쟁고정출력 import table
        r=state['rules']['mobilization_capacity']
        extra+='\n\n## 중국전쟁 고유 기반 비중\n\n'+table('rules',[[k,v] for k,v in r['china_stage_weights'].items()]+[['전선 밖 잔존 기반',r['unassigned_china']],['점령 반영',r['occupation']]])
    return {'combined':(render_overview(state,source,True)+'\n\n'+extra).rstrip()+'\n','overview':render_overview(state,source)+('\n\n'+extra if extra else ''),'comparison':render(state,source)+('\n\n'+extra if extra else '')}

def export(state,root):
    sources=[p for p in state['projects'] if p.get('project_type')=='war_campaign' and p.get('document_file')]
    campaign=state.get('peace_state',{}).get('campaign',{})
    if campaign.get('document_file'):sources.append(campaign)
    changed=[];folder=Path(root)/'현재 사용 폴더'
    for archived in state['projects']:
        files=archived.get('archived_document_files',{})
        if not files or not archived.get('fronts'):continue
        documents=render_documents(state,archived)
        for kind,name in files.items():
            if kind not in documents or Path(name).name!=name:raise ValueError('보관 전쟁 문서 경로 오류')
            path=Path(root)/'보관 자료'/name
            if not path.exists() or path.read_text()!=documents[kind]:path.write_text(documents[kind]);changed.append(str(path))
        path=Path(root)/'보관 자료'/'전쟁규칙.md'
        value=render_current_rules(state)
        if not path.exists() or path.read_text()!=value:path.write_text(value);changed.append(str(path))
    for source in sources:
        name=source['document_file']
        if not isinstance(name,str) or not re.fullmatch(r'[^/\\]+전쟁\.md',name):raise ValueError('허용된 전쟁 문서 경로만 출력 가능')
        paths={'overview':folder/name,'comparison':folder/(name[:-3]+'_전력비교.md')}
        for path in paths.values():
            if path.is_symlink():raise ValueError('전쟁 문서 심볼릭 링크 출력 금지')
        documents=render_documents(state,source)
        for kind,path in paths.items():
            value=documents[kind]
            if not path.exists() or path.read_text()!=value:
                path.write_text(value);changed.append(path.name)
    return changed


def render_current_rules(state):
    import copy
    from 전쟁고정출력 import table
    from 출력틀 import fill
    keys=('war_parallel_fronts','war_tactics','war_manpower','mobilization_capacity','war_operation_modifier','war_equipment_difference','war_equipment_ratio','war_equipment_regrouping','war_endurance_clock','war_tactical_casualties','war_two_stage_movement')
    rows=[]
    for k in keys:
        if k not in state['rules']:continue
        value=copy.deepcopy(state['rules'][k])
        if k=='war_manpower':
            value.pop('home',None);value['scope']='지속동원·전투손실·회복의 공통 규칙. 전선별 배치는 각 전쟁 원장 참조.'
        if k=='mobilization_capacity':
            for field in ('china_stage_weights','unassigned_china','occupation'):value.pop(field,None)
        rows.append([k,value])
    return fill('war_rule_document',rules=table('rules',rows))
