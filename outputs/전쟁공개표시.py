"""전쟁 규칙과 확정 원장을 고정틀로 표시한다. 추첨·저장 없음."""
from 출력틀 import fill

GRADES=('대실패','실패','성공','대성공')

def choice_details(state,event,choice):
    if event.get('capacity_contract'):
        return event['capacity_contract']['choices'][event['choices'].index(choice)]['war_display']
    if event.get('event_kind')!='war' or event.get('completion_check') or event.get('event_type')=='completion':return ''
    from 전쟁전술 import select
    tactic=select(state,event,choice)
    if tactic is None:return ''
    project=next(p for p in state['projects'] if p['id']==event['war_project_id'])
    front=next((f for f in project.get('fronts',[]) if f['id']==event.get('front_id')),project)
    remaining=len(front['stages'])-event['stage_number']+1
    outcomes=[]
    from 전쟁손실 import active,GRADES as SIX_GRADES
    from 전쟁전술 import outcome
    grades=SIX_GRADES if active(state) else GRADES
    for grade in grades:
        advance,loss=outcome(tactic,grade)
        advance=min(advance,remaining) if advance>0 else advance
        movement=f'{advance}단계 진군' if advance>0 else f'{-advance}단계 후퇴' if advance<0 else '유지'
        outcomes.append(f'{grade}: {movement}·지속력 −{loss}')
    rule=state['rules']['war_manpower']
    table=state['rules']['war_tactical_casualties']['profiles'][tactic['key']] if active(state) else rule['battle_rates']
    rates=' · '.join(f'{g} {table[g][0]}/{table[g][1]}%' for g in grades)
    return fill('war_choice_details',tactic=tactic['name'],modifier=f'{tactic["modifier"]:+}',outcomes='<br>'.join(outcomes),loss_rates=rates)

def operation_details(op):
    if not op:return ''
    tactic=op.get('tactic') or {}
    return fill('war_operation_details',gaps=' · '.join(f'{k} {v:+}' for k,v in op.get('military_gaps',{}).items()) or '미기록',equipment=str(op.get('equipment_details',{}).get('component_modifiers',op.get('equipment_details',{}).get('modifiers','미기록'))),tactic=tactic.get('name','미기록'),modifier=f'{tactic.get("modifier",0):+}')

def loss_details(state,judgment,turn):
    for p in state['projects']:
        for f in p.get('fronts',[]):
            if judgment['id']!=f['id']+'-battle'+str(turn):continue
            row=next((r for r in f.get('manpower',{}).get('history',[]) if r.get('turn')==turn and 'losses' in r),None)
            if row is None:return ''
            rates=row.get('loss_rates')
            return fill('war_loss_details',basis=f'{row["loss_basis"]:,}' if 'loss_basis' in row else '당시 공통 기준 미기록',rates=f'{rates[0]}/{rates[1]}%' if rates else '당시 적용률 미기록',player=f'{row["losses"]["player"]:,}',enemy=f'{row["losses"]["enemy"]:,}')
    return ''
