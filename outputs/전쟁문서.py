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
    return {'overview':render_overview(state,source),'comparison':render(state,source)}

def export(state,root):
    sources=[p for p in state['projects'] if p.get('project_type')=='war_campaign' and p.get('document_file')]
    campaign=state.get('peace_state',{}).get('campaign',{})
    if campaign.get('document_file'):sources.append(campaign)
    changed=[];folder=Path(root)/'현재 사용 폴더'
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
