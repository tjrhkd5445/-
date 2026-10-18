"""확정 데이터를 고정 보고틀에 표시한다. 보고 생성 중 계산/추첨/상태수정 없음."""
from pathlib import Path
import re
from 게임자료 import ROOT,known
from 출력틀 import fill
from 판정유형 import validate_interaction,has_actual_opponent

def korean_speech_errors(speech):
    if not isinstance(speech,str) or not re.search('[가-힣]',speech):return ['한국어 대사 누락']
    if re.search('[\u3040-\u30ff\u31f0-\u31ff\uff66-\uff9f]',speech):return ['일본어 대사 혼입']
    return []

def cell(value):return str(value).replace('|',r'\|').replace('\n','<br>')

def person(state,name,office_override=None):
    p=next(p for p in state['portraits'] if p['name']==name);path=p.get('report_thumbnail')
    if path and (ROOT.parent/path).is_file():portrait=f'![{cell(name)} 초상화]({ROOT.parent/path})'
    else:portrait='[초상화 첨부 대기]'
    return portrait+'<br>'+cell(name+' '+(office_override or p['office_display']))

def table(rows,title):
    return fill('table',title=title,rows='\n'.join(fill('row',reporter=left,content=right) for left,right in rows))

def render_results(state,turn=None):
    turn=turn or state['last_completed_turn'];ledger=state['ledger'].get(f'turn{turn}')
    if ledger is None:raise ValueError('해당 턴 원장 미복구')
    rows=[]
    for j in ledger['judgments']:
        speech='“'+cell(j['speech'])+'”' if j.get('speech') else '당시 전체 대사 미복구. 판정값만 확인됨.'
        adoption=(f"<br><br>채택: {j['adopted_choice']}번 · 효과 적용: {j['applied_grade']}" if j.get('adopted_choice') else '')
        if j.get('player_die') is not None:
            comparison=f"우리 D10 {j['player_die']}+보정{j['player_bonus_sum']}"+(f"+난이도({j['difficulty_adjustment']:+})" if j.get('difficulty_adjustment') else '')+f"={j['player_final']} / 상대 D10 {j['opponent_die']}+보정{j['opponent_bonus_sum']}={j['opponent_final']}"
        else:comparison='당시 주사위·보정값 미복구'
        bonuses=[]
        for label,key,die in [('우리 기본 보정','player_basic_bonuses',j.get('player_die')),('상대 기본 보정','opponent_basic_bonuses',j.get('opponent_die'))]:
            if key in j:bonuses.append('**'+label+'**<br>'+f'D10 **{die}** · '+' · '.join(cell(f'{k} {v:+}') for k,v in j[key].items()))
        excluded=j.get('excluded_bonuses')
        missing=' · '.join(map(cell,excluded)) if excluded else '없음.' if excluded==[] else '당시 목록 미복구'
        changes=[cell(f"{c['target']} **{c['before']}→{c['after']}**") for c in j['changes']]
        for key,label in [('cash_change','현금'),('reserve_change','비상준비금')]:
            if j.get(key):
                c=j[key];changes.append(f"{label} **{c['before']}→{c['after']}**")
        content=fill('result',heading=cell(f"{j['field']}{j['choice']} — {j['grade']}"),speech=speech,
                     adoption=adoption,comparison='<br><br>'+comparison,
                     bonuses=''.join('<br><br>'+b for b in bonuses),excluded=missing,changes='<br>'.join(changes))
        rows.append((person(state,j['reporter'],j.get('office_display_at_turn')) if j.get('reporter') else '당시 보고자 미복구',content))
    return f'**{turn}턴 결과 — 대화 근거 복구본**\n\n'+table(rows,'결과 보고')+'\n'

def render_events(state,events=None):
    rows=[]
    for e in events if events is not None else state['current_events']:
        if has_actual_opponent(e):validate_interaction(state,e)
        if len(e['choices'])!=3:raise ValueError('사건 선택지는 3개')
        choices=[]
        for i,c in enumerate(e['choices'],1):
            choices.append(fill('choice',number=i,**{k:cell(c[k]) for k in ['proposer','title','mode','difficulty','opposition','speech','numeric_effect','basis']}))
        actual=e.get('actual_opponent')
        opponent=fill('actual_opponent',**{k:cell(actual[k]) for k in ['name','action','failure_effect','bonuses']}) if actual else ''
        content=fill('event',title=cell(e['title']),speech=cell(e['speech']),choices='<br><br>'.join(choices),actual_opponent=opponent)
        rows.append((person(state,e['reporter']),content))
    return table(rows,'보고 및 선택지')

def render_completion(state,record):
    """완료 여부·등급·수치·판정세부는 확정 입력만 사용한다."""
    content=fill('completion',**{k:cell(record[k]) for k in ['project','grade','speech','judgment','status','changes']})
    return table([(person(state,record['reporter']),content)],'완료 결과 보고')

def render_periodic(state,records):
    rows=[]
    for r in records:
        kind=r['kind']
        keys={'production':['speech','quantities','changes'],'foreign_growth':['speech'],'periodic':['speech','changes']}
        if kind not in keys:raise ValueError('정기정산 유형 미등록')
        content=fill(kind,**{k:cell(r[k]) for k in keys[kind]})
        rows.append(fill('row',reporter=person(state,r['reporter']),content=content))
    return fill('periodic_table',rows='\n'.join(rows)) if rows else ''

def render_start(state,completions=None,periodic=None):
    rows=[]
    for p in state['projects']:
        if p['status'] in ['completed','완료']:continue
        due=p.get('due') or p.get('annual_cycle',{}).get('next_settlement')
        rows.append('| '+cell(p['name'])+' | '+cell(p.get('phase',p['status']))+' | '+cell(known(due))+' |')
    blocks={'projects':fill('project_table',rows='\n'.join(rows)) if rows else '',
            'completions':'\n\n'.join(render_completion(state,r) for r in completions or []),
            'periodic':render_periodic(state,periodic or []),
            'events':render_events(state) if state['current_events'] else ''}
    return fill('start',turn=state['period']['turn'],year=state['period']['year'],quarter=state['period']['quarter'],
                cash=state['national']['현금'],reserve=state['reserve']['score'],
                **{k:'\n\n'+v if v else '' for k,v in blocks.items()})+'\n'

def validate_result_display(j,state):
    errors=korean_speech_errors(j['speech']) if j.get('speech') else []
    p=next((p for p in state['portraits'] if p['name']==j['reporter']),None)
    if p is None:errors.append('보고자 미등록')
    if j['player_final']!=j['player_die']+j['player_bonus_sum']+j.get('difficulty_adjustment',0):errors.append('우리 최종값 불일치')
    return errors
