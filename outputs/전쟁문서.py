"""원장에 등록된 전쟁만 전용 MD로 출력. 그 밖의 MD에는 접근하지 않는다."""
from pathlib import Path
import re

def text(value):
    if value is None:return '미확인'
    if isinstance(value,dict):return ' · '.join(f'{k} {v}' for k,v in value.items()) or '없음'
    return str(value).replace('|',r'\|').replace('\n',' ')

def own_forces(state):
    m=state['military_inventory_report'];a=m['army'];mar=m['marines']
    return {'divisions':{'상비':a['active_divisions'],'예비':a['reserve_divisions'],'해병':mar['divisions']},'personnel':{'상비':a['standing_personnel'],'예비 동원정원':a['reserve_mobilization_personnel'],'해병':mar['personnel']},'ships':{ {'patrol_boats':'경비정','destroyers':'구축함','cruisers':'순양함','armored_cruisers':'장갑순양함','battleships':'전함'}[k]:v for k,v in m['navy']['holdings'].items()},'aircraft':m['aircraft']}

def render(state,source):
    if source.get('fronts'):
        from 전쟁계획 import front_view
        head='# '+source['name']+' — 두 전선\n\n공유 전쟁지속력: '+str(source['attacker_endurance'])+' / 전체 상태: '+source['status']+'\n\n'
        return head+'\n\n'.join(render(state,front_view(source,f['id'])) for f in source['fronts'])
    enemy=source.get('enemy_force_estimate',{});ours=own_forces(state)
    rows=['# '+text(source.get('name',source['enemy']+'전쟁')),'','최종 목표: '+text(source['final_goal']),'','원본은 판정기준.json입니다. 장비 전력비 규칙이 등록된 전쟁은 실제 사용 가능한 배치 장비의 가중 전력비를 작전 보정에 반영합니다.','','## 전체 보유 전력','','| 진영 | 육군·해병 사단 | 병력 | 함종별 보유 | 기종별 보유 |','|---|---|---|---|---|']
    for name,f in [(source['enemy']+'(추정)',enemy),('대한제국',ours)]:rows.append('| '+name+' | '+' | '.join(text(f.get(k)) for k in ('divisions','personnel','ships','aircraft'))+' |')
    if source.get('stages'):
        rows+=['','## 작전 단계','','진군 루트: '+text(source['route']),'','| 단계 | 목표 | 적 투입 전력 | 우리 투입 전력 | 지형 | 공격자 지형 보정 | 군종 | 공군 지원 기지 |','|---|---|---|---|---|---:|---|---|']
        for step in source['stages']:
            def force(side):
                from 장비재합류 import current_stage
                f=current_stage(state,source,step)['forces'][side] if step['number']>len(source['completed_stages']) else step['forces'][side]
                from 방어병력 import current_personnel
                actual=current_personnel(source,step,side)
                return f"{f['divisions']}사단 · 최초 {f['personnel']}명 / 현재 {actual}명 · 전차: {text(f.get('tanks'))} · 함선: {text(f['ships'])} · 항공기: {text(f['aircraft'])} · 기종별: {text(f.get('aircraft_models',{}))} · 가동률: {text(f.get('equipment_readiness',{}))}"
            air=step.get('air_operations',{});bases=' · '.join({'player':'우리','enemy':'적'}[side]+': '+','.join(v['base_ids']) for side,v in air.items()) or '없음'
            rows.append('| '+' | '.join(map(text,[step['number'],step['objective'],force('enemy'),force('player'),step['terrain']['description'],step['terrain']['attacker_modifier'],'·'.join(step['military_fields']),bases]))+' |')
        from 방어병력 import deployment
        troops=deployment(source)
        rows+=['',f"방어군 최초 배치 합계: {troops['initial_total']:,}명 · 재투입 불가: {troops['unavailable_personnel']:,}명 · 최종 단계 후 강화협상 대상 잔여: {troops['peace_remaining_personnel']:,}명",'재투입 불가는 사상·포로·분산·재편 대기를 구분하지 않은 합계이며 전사자 수가 아닙니다.']
        rows+=['','## 공개 비행장','','| 식별자·위치 | 소유측 | 사용 가능 단계 | 지원 기종 | 적 작전반경 추정 | 단계별 목표 거리(km) |','|---|---|---:|---|---|---|']
        for b in source['airfields']:rows.append('| '+' | '.join(map(text,[b['id']+'·'+b['name'],{'player':'우리','enemy':'적'}[b['side']],str(b['available_from_stage'])+'~'+str(b.get('available_through_stage',len(source['stages']))),'·'.join({'fighter':'전투기','bomber':'폭격기'}[x] for x in b.get('supported_types',['fighter','bomber'])),{ {'fighter':'전투기','bomber':'폭격기'}[k]:v for k,v in b.get('radius_km',{}).items()} if b['side']=='enemy' else {'전투기':state['aircraft_operations'].get('current_fighter_radius_km'),'폭격기':state['aircraft_operations'].get('current_bomber_radius_km')},b['distance_km_by_stage']]))+' |')
        rows+=['','## 현재 진행','','상태: '+text(source['status']),f"단계: {len(source['completed_stages'])}/{len(source['stages'])}",f"공격자 전쟁지속력: {source['attacker_endurance']}"]
    else:rows+=['','단계표: 플레이어·대신 협의 결과 등록 대기.']
    return '\n'.join(rows)+'\n'

def export(state,root):
    sources=[p for p in state['projects'] if p.get('project_type')=='war_campaign' and p.get('document_file')]
    c=state.get('peace_state',{}).get('campaign',{})
    if c.get('document_file'):sources.append(c)
    changed=[];folder=Path(root)/'현재 사용 폴더'
    for source in sources:
        name=source['document_file']
        if not re.fullmatch(r'[^/\\]+전쟁\.md',name) or name in ('왕실.md','설정집.md'):raise ValueError('허용된 전쟁 문서 경로만 출력 가능')
        path=folder/name
        if path.is_symlink():raise ValueError('전쟁 문서 심볼릭 링크 출력 금지')
        value=render(state,source)
        if not path.exists() or path.read_text()!=value:path.write_text(value);changed.append(name)
    return changed
