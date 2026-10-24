"""일본 담당 8개 지역의 간이 전황. 턴별 고정 추첨과 중복 처리 방지."""
from 턴공통 import Draws

def resolve(state):
    rule=state['rules'].get('japan_fronts')
    if not rule or state['period']['turn'] < rule['start_turn']:
        return []
    turn=state['period']['turn']
    ledger=state['ledger'][f'turn{turn}']
    if 'japan_fronts' in ledger:
        return ledger['japan_fronts']
    campaign=state['japan_fronts']
    if campaign.get('status')=='공세 종료':
        ledger['japan_fronts']=[]
        return []
    draws=Draws(state['runtime']['seed'])
    rows=[]
    for front in state['japan_fronts']['fronts']:
        before=front['completed_stages'];route=front['route']
        if before==len(route):
            continue
        die=draws.roll(f'japan-front:{turn}:{front["id"]}',6)
        delta=-1 if die==1 else 0 if die<=3 else 1 if die<=5 else 2
        after=max(0,min(len(route),before+delta))
        if before==0:
            after=min(after,1)
        for index in range(before+1,after+1):
            if index in front.get('stop_stages',[]) and index>before+1:
                after=index-1
                break
        front['completed_stages']=after
        rows.append({'front_id':front['id'],'name':front['name'],'die':die,
                     'result':'패배' if die==1 else '정체' if die<=3 else '승리' if die<=5 else '대승',
                     'before':before,'after':after,'secured':route[before:after] if after>before else [],
                     'current':route[after-1] if after else '상륙 전',
                     'next':route[after] if after<len(route) else '주요 거점 장악 완료'})
    endurance_rule=rule.get('endurance')
    if endurance_rule and turn>=endurance_rule['start_turn']:
        before=campaign['endurance']
        loss=sum(endurance_rule['loss_by_result'][row['result']] for row in rows)
        campaign['endurance']=max(0,before-loss)
        if campaign['endurance']==0:
            campaign['status']='공세 종료'
        elif all(f['completed_stages']==len(f['route']) for f in campaign['fronts']):
            campaign['status']='주요 거점 장악 완료'
        ledger['japan_endurance']={'before':before,'after':campaign['endurance'],'loss':loss,'status':campaign['status']}
        for row in rows:
            row['endurance_loss']=endurance_rule['loss_by_result'][row['result']]
        if rows:
            rows[-1]['shared_endurance']=ledger['japan_endurance'].copy()
    ledger['japan_fronts']=rows
    ledger.setdefault('rolls',{}).update(draws.values)
    return rows

def report(rows):
    if not rows:
        return ''
    lines=['\n\n| 일본 전역 | D6·결과 | 진척 | 현재 거점 | 다음 목표 |',
           '|---|---|---|---|---|']
    for row in rows:
        lines.append(f'| {row["name"]} | {row["die"]}·{row["result"]} | {row["before"]}→{row["after"]} | {row["current"]} | {row["next"]} |')
    endurance=rows[-1].get('shared_endurance')
    if endurance:
        lines.append(f'\n일본 공유 전쟁지속력 {endurance["before"]}→{endurance["after"]} · {endurance["status"]}')
    return '\n'.join(lines)
