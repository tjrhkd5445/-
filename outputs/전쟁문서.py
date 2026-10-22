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
    if source.get('fronts') and state.get('japan_fronts'):
        from 출력틀 import fill
        j=state['japan_fronts'];rows=[]
        for f in j['fronts']:
            n=f['completed_stages'];route=f['route']
            rows.append('| '+' | '.join([f['name'],str(n)+'/'+str(len(route)),route[n-1] if n else '상륙 전',route[n] if n<len(route) else '완료'])+' |')
        extra+='\n\n'+fill('war_japan_status',status=j['status'],endurance=j['endurance'],rows='\n'.join(rows))
    return {'overview':render_overview(state,source)+('\n\n'+extra if extra else ''),'comparison':render(state,source)+('\n\n'+extra if extra else '')}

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
        path=Path(root)/'보관 자료'/'중국전쟁_현행규칙.md'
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
    # 사용자 승인: 기존 보관 중국전쟁 파일을 현행 원장으로 갱신. 새 문서 생성 없음.
    for source in state['projects']:
        if not source.get('manpower') or not source.get('archived_document_files'):continue
        documents=render_documents(state,source)
        for kind,name in source['archived_document_files'].items():
            if name not in ('중국전쟁.md','중국전쟁_전력배치.md'):raise ValueError('허용된 보관 전쟁 파일만 갱신')
            path=Path(root)/'보관 자료'/name
            if path.is_symlink() or not path.is_file():raise ValueError('기존 보관 전쟁 파일 필요')
            value=documents[kind]+'\n'
            if path.read_text()!=value:path.write_text(value);changed.append(name)
    return changed


def render_current_rules(state):
    from 전쟁고정출력 import table
    from 출력틀 import fill
    keys=('war_tactics','war_manpower','mobilization_capacity','war_equipment_difference','war_equipment_regrouping')
    return fill('war_rule_document',rules=table('rules',[[k,state['rules'][k]] for k in keys if k in state['rules']]))
