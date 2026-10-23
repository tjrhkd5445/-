"""확정 원장에 존재하는 전투·재합류·종전·강화 기록만 표시한다."""
from 출력틀 import fill

def records(state,source):
    battles=[];peace=[]
    for ledger in state['ledger'].values():
        events={e['id']:e for e in ledger.get('events',[])}
        for judgment in ledger.get('judgments',[]):
            event=events.get(judgment['id'],{})
            if event.get('war_project_id')!=source['id']:continue
            if event.get('event_kind')=='war':battles.append((ledger['turn'],event,judgment))
            elif event.get('peace_winner') is not None:peace.append((ledger['turn'],event,judgment))
    return sorted(battles,key=lambda r:(r[0],r[1].get('front_id',''))),sorted(peace,key=lambda r:r[0])

def render_sections(state,source):
    from 전쟁고정출력 import table,views
    fronts={f.get('id'):f for f in views(source)}
    battles,peace=records(state,source);rows=[]
    for turn,event,j in battles:
        front=fronts.get(event.get('front_id'),source)
        changes=j.get('changes',[])
        stage=next((c for c in changes if '단계' in c['target']),None)
        endurance=next((c for c in changes if '지속력' in c['target']),None)
        before,after=(stage['before'],stage['after']) if stage else (None,None)
        steps=front.get('stages',[])
        secured=' · '.join(st['objective'] for st in steps[before:after]) if stage and after>before else ''
        next_goal=steps[after]['objective'] if stage and after<len(steps) else ''
        from 전쟁공개표시 import loss_details
        details=loss_details(state,j,turn)
        rows.append([turn,front.get('label',j.get('field','')),j['grade'],j.get('choice',''),f'{before}→{after}' if stage else '',secured,next_goal,f'{endurance["before"]}→{endurance["after"]}' if endurance else '',j.get('speech','')+details])
    trooprows=[];equipmentrows=[]
    for front in fronts.values():
        history=front.get('defender_movement_history',[])
        if not history and front.get('last_defender_movement') and front.get('last_battle_turn') is not None:
            history=[{'turn':front['last_battle_turn'],**front['last_defender_movement']}]
        for item in history:
            if 'regrouped_personnel' not in item:continue
            trooprows.append([item['turn'],front.get('label',''),item['defeated_personnel'],item['regrouped_personnel'],item['unavailable_personnel'],item.get('destination_stage') or '전역 잔여'])
        for item in front.get('equipment_deployment',{}).get('history',[]):
            for kind,change in item['changes'].items():
                if not change['engaged']:continue
                kind=kind.replace('tanks','전차').replace('ships:','').replace('aircraft:','')
                equipmentrows.append([item['turn'],front.get('label',''),kind,change['engaged'],change['regrouped'],change['unavailable'],change.get('destination_stage') if change['regrouped'] and change.get('destination_stage') else '전역 예비' if change['regrouped'] else '',item['turn']+1 if change['regrouped'] else ''])
    parts=[]
    for title,kind,data in [('전투 결과','battle_records',rows),('장비 재합류','equipment_regroup_records',equipmentrows)]:
        if data:parts.append(fill('war_record_subsection',title=title,content=table(kind,data)))
    battle_report=fill('war_battle_report',content='\n\n'.join(parts))
    endrows=[[label,source[key]] for key,label in [('war_end_turn','종전 턴'),('status','승패'),('winner','승자'),('war_end_reason','종료 사유')] if 'war_end_turn' in source and key in source]
    if endrows:
        for front in fronts.values():
            completed=set(front.get('completed_stages',[]))
            objectives=[st['objective'] for st in front.get('stages',[]) if st['number'] in completed]
            if objectives:endrows.append([front.get('label','전선')+' 최종 확보 목표',objectives])
    peacerows=[[turn,event.get('title',''),j['grade'],j.get('speech','')] for turn,event,j in peace]
    agreement=state.get('armistice_agreements',{}).get(source.get('armistice_agreement_id'))
    if agreement:
        peacerows.append([agreement['signed']['turn'],agreement['name'],agreement['status'],' / '.join(agreement['clauses'])])
    parts=[]
    if endrows:parts.append(table('confirmed_war_end',endrows))
    if peacerows:parts.append(table('confirmed_peace_records',peacerows))
    peace_report=fill('war_peace_report',content='\n\n'.join(parts))
    return {'battle_report':battle_report,'peace_report':peace_report}
