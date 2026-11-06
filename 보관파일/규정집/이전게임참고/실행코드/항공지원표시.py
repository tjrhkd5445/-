"""사건 준비 시 항공 지원 대수를 확정하고 출력 시 저장값만 표시한다."""
from fractions import Fraction

def snapshot(state,event):
    from 작전보정 import stage_context
    from 장비전력 import mission_aircraft
    project,stage=stage_context(state,event)
    result={}
    for mission,label in [('fighter','전투기'),('bomber','폭격기')]:
        result[label]={}
        for side in ('player','enemy'):
            count=mission_aircraft(state,project,stage,side,mission) if '공군' in stage['military_fields'] else 0
            rate=Fraction(str(stage['forces'][side]['equipment_readiness']['aircraft']))
            result[label][side]={'eligible':count,'ready':int(count*rate)}
    return result

def render(events):
    from 출력틀 import fill
    wars=[e for e in events if e.get('event_kind')=='war']
    if not wars:return ''
    if any('air_support_display' not in e for e in wars):
        raise ValueError('전력조건: 전투기·폭격기 지원 대수 준비 필요')
    rows=[]
    for label in ('전투기','폭격기'):
        values=[]
        for e in wars:
            data=e['air_support_display'][label]
            values.append(e['field']+': '+str(data['player']['ready'])+' / '+str(data['enemy']['ready'])+'대')
        rows.append(fill('war_air_support_row',label=label,values=' · '.join(values)))
    return fill('war_air_support_table',rows='\n'.join(rows))
