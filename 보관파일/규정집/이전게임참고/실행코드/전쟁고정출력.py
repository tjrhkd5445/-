"""고정 전쟁 문서 항목에 원장 값을 투영. 추첨·상태변경·과거 재판정 없음."""
import copy,json
from pathlib import Path
from 출력틀 import fill,TEMPLATE_FILE

COLUMNS=json.loads(TEMPLATE_FILE.read_text(encoding='utf-8'))['war_document_columns']

def text(value):
    if value is None:return '미확인'
    if isinstance(value,dict):return ' · '.join(f'{k}: {text(v)}' for k,v in value.items()) or '없음'
    if isinstance(value,list):return ' · '.join(map(text,value)) or '없음'
    return str(value).replace('|',r'\|').replace('\n','<br>')

def table(kind,rows):
    columns=COLUMNS[kind]
    if not rows:rows=[['미등록']+['미확인']*(len(columns)-1)]
    if any(len(row)!=len(columns) for row in rows):raise ValueError('전쟁 출력 열 불일치: '+kind)
    return fill('war_fixed_table',header=' | '.join(columns),separator=' | '.join(['---']*len(columns)),rows='\n'.join(fill('war_fixed_row',cells=' | '.join(map(text,row))) for row in rows))

def views(source):
    from 전쟁계획 import front_view
    return [front_view(source,f['id']) for f in source['fronts']] if source.get('fronts') else [source]

def progress(source):
    rows=[]
    for front in views(source):
        done=len(front.get('completed_stages',[]));steps=front.get('stages',[])
        rows.append([front.get('label',front.get('name','전선')),source.get('status'),f'{done}/{len(steps)}',steps[done]['objective'] if done<len(steps) else '완료',front.get('last_defender_movement')])
    return table('progress',rows)

def period(state):return f"{state['period']['turn']}턴 · {state['period']['year']}년 {state['period']['quarter']}분기"

def stage_data(state,front,stage):
    from 장비재합류 import current_stage
    current=stage['number']==len(front.get('completed_stages',[]))+1
    return (current_stage(state,front,stage),'현재 원장') if current else (stage,'최초 계획')

def force(state,front,stage,side,current):
    from 방어병력 import current_personnel
    f=stage['forces'][side]
    personnel=current_personnel(front,stage,side) if current else f['personnel']
    return {'사단':f['divisions'],'최초 병력':f['personnel'],'투입 병력':personnel,'전차':f.get('tanks'),'함선':f['ships'],'항공기':f['aircraft'],'기종별':f.get('aircraft_models'),'가동률':f.get('equipment_readiness'),'전차 기종계수':f.get('tank_model_coefficient'),'항공기 기종계수':f.get('aircraft_model_coefficient')}

def support_rows(state,front):
    from 장비전력 import mission_aircraft
    from fractions import Fraction
    from 작전보정 import calculate
    rows=[];done=len(front.get('completed_stages',[]))
    for original in front.get('stages',[])[len(front.get('completed_stages',[])):] :
        st,basis=stage_data(state,front,original);n=st['number'];counts={};base_info=[]
        for side in ('player','enemy'):
            readiness=st['forces'][side].get('equipment_readiness',{}).get('aircraft')
            for mission in ('fighter','bomber'):
                counts[side,mission]=(int(mission_aircraft(state,front,st,side,mission)*Fraction(str(readiness))) if readiness is not None else '미확인') if '공군' in st['military_fields'] else 0
            ids=st.get('air_operations',{}).get(side,{}).get('base_ids',[])
            base_info.append(' · '.join(b['name']+' '+text(b['distance_km_by_stage'].get(str(n)))+'km' for b in front.get('airfields',[]) if b['id'] in ids) or '없음')
        # 현재 단계만 실제 계산. 미래·과거는 최초 계획이며 당시 판정을 재생성하지 않는다.
        op=None
        if n==done+1 and front.get('status')=='진행 중':
            local={**state,'projects':[front]}
            op=calculate(local,{'war_project_id':front['id'],'stage_number':n})
        values=[op[k] if op else '현재 단계만 계산' for k in ('personnel','operational_quality','equipment_ratio','terrain','total')]
        rows.append([f'{n}·{st["objective"]}',basis,{'우리':st['forces']['player']['ships'],'적':st['forces']['enemy']['ships']},' / '.join(base_info),f'{counts["player","fighter"]} / {counts["enemy","fighter"]}',f'{counts["player","bomber"]} / {counts["enemy","bomber"]}',*values])
    return rows

def land_rows(state,front):
    rows=[]
    for original in front.get('stages',[])[len(front.get('completed_stages',[])):] :
        st,basis=stage_data(state,front,original);f=st['forces']['player']
        rows.append([f'{st["number"]}·{st["objective"]}',basis,'/'.join(str(f.get(k,'미확인')) for k in ('standing_divisions','reserve_divisions','marine_divisions')),f['personnel'],f.get('rear_personnel'),f.get('tanks'),f['aircraft'].get('전투기'),f['aircraft'].get('폭격기')])
    return rows

def render_comparison(state,source,fronts_only=False):
    from 전쟁문서 import own_forces
    from 방어병력 import deployment
    fronts=[]
    for front in views(source):
        label=front.get('label',front.get('name','전선'));holdings=[]
        for name,data in [(source['enemy']+'(추정)',source.get('enemy_force_estimate',{})),('대한제국',own_forces(state))]:
            holdings.append([name,data.get('divisions'),data.get('personnel'),data.get('tanks'),data.get('ships'),data.get('aircraft')])
        stages=[]
        for original in front.get('stages',[])[len(front.get('completed_stages',[])):] :
            st,basis=stage_data(state,front,original);current=basis=='현재 원장'
            stages.append([st['number'],st['objective'],basis,force(state,front,st,'enemy',current),force(state,front,st,'player',current),st['terrain']['description'],st['terrain']['attacker_modifier'],st['terrain'].get('tank_factor'),st['military_fields'],st.get('air_operations')])
        bases=[]
        for b in front.get('airfields',[]):
            radius=b.get('radius_km') if b['side']=='enemy' else {m:state['aircraft_operations'].get('models',{}).get(m) for m in ('fighter','bomber')}
            bases.append([b['id']+'·'+b['name'],b['side'],f'{b["available_from_stage"]}~{b.get("available_through_stage",len(front.get("stages",[])))}',b.get('supported_types',['fighter','bomber']),b.get('operational',True),radius,b['distance_km_by_stage']])
        troops=deployment(front) if front.get('stages') else {}
        trooprows=[[key,troops.get(key)] for key in ('remaining_by_stage','peace_remaining_personnel')]
        equipment=[]
        for key,units in front.get('equipment_deployment',{}).get('units',{}).items():
            turn=state['period']['turn'];equipment.append([key,len(units),sum(u['status']=='available' and u['from_turn']<=turn for u in units),sum(u['status']=='available' and u['from_turn']>turn for u in units),sum(u['status']=='reserve' for u in units),sum(u['status']=='unavailable' for u in units)])
        fronts.append(fill('war_unified_front' if fronts_only else 'war_comparison_front',label=text(label),goal=text(front.get('final_goal')),holdings=table('holdings',holdings),stages=table('stages',stages),support=table('support',support_rows(state,front)),airfields=table('airfields',bases),personnel=table('personnel',trooprows),equipment=table('equipment',equipment),progress=progress(front)))
    if fronts_only:return '\n\n'.join(fronts)
    return fill('war_comparison',name=text(source.get('name',source['enemy']+'전쟁')),period=period(state),status=text(source.get('status','단계표 등록 대기')),endurance=source.get('attacker_endurance','미확인'),fronts='\n\n'.join(fronts),**record_sections(state,source))

def render_overview(state,source,unified=False):
    plan=state.get('china_assembly_order252',{}) if source.get('assembly_order_id')==state.get('china_assembly_order252',{}).get('id') else {}
    fronts=views(source);assembly=[];routes=[];air=[];fleets=[];conditions=[];land=[]
    for front in fronts:
        a=front.get('allocation',{});label=front.get('label',front.get('name','전선'))
        assembly.append([label,a.get('assembly_location'),[a.get(k) for k in ('standing_divisions','reserve_divisions','marines')],{'사단':a.get('division_count'),'병력':a.get('total_personnel')},a.get('fleets'),a.get('tanks'),a.get('fighters'),a.get('bombers')])
        for st in front.get('stages',[]):
            routes.append([st['number'],label,st['objective'],st['number'] in front.get('completed_stages',[])])
            conditions.append([label,st['number'],{'완료조건':st.get('completion_condition'),'병참':st.get('logistics')}])
        models=state['aircraft_operations'].get('models',{})
        air.append([label,a.get('fighters'),a.get('bombers'),{k:v['radius_km'] for k,v in models.get('fighter',{}).items()},{k:v['radius_km'] for k,v in models.get('bomber',{}).items()}])
        composition=front.get('fleet_composition') or {name:plan['fleet_composition'][name] for name in a.get('fleets',[]) if name in plan.get('fleet_composition',{})}
        for name,ships in composition.items():fleets.append([name,label,*[ships.get(k) for k in ('전함','장갑순양함','순양함','구축함','경비정')]])
        if not composition:
            fleets.append([a.get('fleets'),label,*[a.get('ships',{}).get(k) for k in ('전함','장갑순양함','순양함','구축함','경비정')]])
        land.append(fill('war_overview_front',label=text(label),land=table('land',land_rows(state,front)),support=table('support',support_rows(state,front))))
    reserves=[]
    for side,pool in source.get('equipment_pools',{}).items():
        stock=pool['available_stock'];assigned=pool['fronts']
        for key in [('tanks',None)]+[(c,k) for c in ('ships','aircraft') for k in stock.get(c,{})]:
            category,kind=key
            total=stock.get(category) if kind is None else stock[category][kind]
            used=sum(f.get(category,0) if kind is None else f.get(category,{}).get(kind,0) for f in assigned.values())
            reserves.append([side,kind or category,total,used,total-used if total is not None else None])
    from 전쟁손실 import description as casualty_description
    movement=state['rules'].get('war_two_stage_movement',{})
    movement_text=movement['advance_limits'] if movement and state['period']['turn']>=movement['effective_from_turn'] else '전술별 결과대로 신중 최대1·균형 최대2·돌파 최대3단계, 남은 단계까지만. 사전 승인 제한 없음.'
    rules=[['진군',movement_text],['병력','양측 현존에서 다른 거점·명시 후방 배치만 제외.'],['손실',casualty_description(state)],['동원','공통 국정 산식과 훈련·군수 가동률 적용. 상세는 전쟁규칙.md 참조.']]
    agreement=state.get('korea_japan_china_agreement250',{}) if plan else {}
    rules.extend([['협정명',agreement.get('name')],['통치·영향권',agreement.get('spheres')],['중립지대',agreement.get('neutral_zones')],['협정 조건',agreement.get('reciprocal_terms')],['후속 군사협의',agreement.get('working_level_settlement')]])
    budget=[['현재 현금',state['national']['현금']],['비상준비금',state['reserve']['score']],['저장된 비용 검토',plan.get('budget_review')],['집결기한(원계획)',plan.get('ready_by')]]
    return fill('war_unified' if unified else 'war_overview',name=text(source.get('name',source['enemy']+'전쟁')),period=period(state),status=text(source.get('status','단계표 등록 대기')),endurance=source.get('attacker_endurance','미확인'),assembly=table('assembly',assembly),routes=table('routes',routes),air=table('air',air),fleets=table('fleets',fleets),reserves=table('reserves',reserves),fronts=render_comparison(state,source,True) if unified else '\n\n'.join(land),conditions=table('conditions',conditions),rules=table('rules',rules),budget=table('budget',budget),progress=progress(source),**record_sections(state,source))

def record_sections(state,source):
    from 전쟁결과출력 import render_sections
    return render_sections(state,source)
