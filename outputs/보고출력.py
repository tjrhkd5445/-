from 상시생산 import project_view
"""확정 데이터를 고정 보고틀에 표시한다. 보고 생성 중 계산/추첨/상태수정 없음."""
from 대사검수 import dialogue_errors
from pathlib import Path
import re
from 게임자료 import ROOT,known
from 출력틀 import fill
from 선택지표시 import choice_display,actual_opponent_bonus,validate_choice_heading,cost_period_display,validate_reporter_first_choice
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

def comparison_line(j):
    """저장된 주사위·합계·결과로 판정 경위를 표시. 재추첨/재판정 없음."""
    if j.get('player_die') is None:return '당시 주사위·보정값 미복구'
    sides=j.get('die_sides',10);bonus=j['player_bonus_sum'];adjust=j.get('difficulty_adjustment',0)
    extra=f"·난이도{adjust:+}" if adjust else ''
    values={'die_sides':sides,'player_die':j['player_die'],'player_bonus':bonus,'adjustment':extra,'player_final':j['player_final'],'grade':j['grade']}
    if sides==20:
        return fill('comparison_nonopposed',**values,dc=j['dc'],margin=f"{j['player_final']-j['dc']:+}")
    rivals=j.get('opponents') or [{'name':'상대','die':j.get('opponent_die'),'bonus_sum':j.get('opponent_bonus_sum'),'final':j['opponent_final']}]
    rival=next((o for o in rivals if o.get('option_number')==j.get('comparison_opponent_number') and o['final']==j['opponent_final']),None) or next(o for o in rivals if o['final']==j['opponent_final'])
    other_bonus=rival.get('bonus_sum')
    if other_bonus is None:other_bonus=rival['final']-rival['die']
    margin=j['player_final']-rival['final']
    label=rival['name'] if len(rivals)>1 else '상대'
    return fill('comparison_opposed',**values,opponent_name=label,opponent_die=rival['die'],opponent_bonus=other_bonus,opponent_final=rival['final'],margin=f'{margin:+}')

def validate_result_layout(content,has_roll=True):
    markers=(['우리 D','**우리 기본 보정**'] if has_roll else [])+['**빠진 명시 보정**','**수치·상태 결과**']
    positions=[content.find(m) for m in markers]
    if any(p<0 for p in positions) or positions!=sorted(positions):raise ValueError('기본 판정 보고 항목 누락/순서 오류')

def component_registration(record):
    return fill('component_registration',polarity='긍정' if record['polarity']>0 else '부정',
                component=cell(record['component']),capacity=cell(record['capacity']),
                before=f"{record['before']:+}",after=f"{record['after']:+}")

def registration_display(j):
    if j.get('event_kind')=='war':
        if j.get('grade') not in ('초성공','초실패'):return ''
        entry=j.get('war_lessons_entry')
        experience=(cell(entry['capacity'])+f" 전훈 점수 {entry['delta']:+} · 종전 후 군종별 평가" if entry else '당시 전훈 기록 없음')
        return fill('war_experience_registration',experience=experience)
    if j.get('capacity_component_record'):return component_registration(j['capacity_component_record'])
    return fill('no_component_registration') if j.get('grade') in ('초성공','초실패') else ''

def render_results(state,turn=None,judgment_ids=None):
    turn=turn or state['last_completed_turn'];ledger=state['ledger'].get(f'turn{turn}')
    if ledger is None:raise ValueError('해당 턴 원장 없음')
    rows=[];wanted=set(judgment_ids) if judgment_ids is not None else None
    for j in ledger['judgments']:
        if wanted is not None and j['id'] not in wanted:continue
        speech='“'+cell(j['speech'])+'”' if j.get('speech') else '당시 전체 대사 미복구. 판정값만 확인됨.'
        adoption=(f"<br><br>채택: {j['adopted_choice']}번 · 효과 적용: {j['applied_grade']}" if j.get('adopted_choice') else '')
        sides=j.get('die_sides',10);bonuses=[]
        def bonus_line(label,die,basic,final,show_final=False):
            return fill('basic_bonus',label=cell(label),die_sides=sides,die=die,basic=(' · '+' · '.join(cell(f'{k} {v:+}') for k,v in basic.items())) if basic else '',final=f' · 최종 **{final}**' if show_final else '')
        if j.get('player_die') is not None:
            if 'player_basic_bonuses' in j:bonuses.append(bonus_line('우리 기본 보정',j['player_die'],j['player_basic_bonuses'],j['player_final']))
            else:bonuses.append('**우리 기본 보정**<br>당시 세부 보정 항목 미복구')
            if sides==20:comparison=f"비대항 · DC **{j['dc']}**"
            else:
                opponents=j.get('opponents') or ([{'name':'상대','die':j.get('opponent_die'),'basic_bonuses':j.get('opponent_basic_bonuses',{}),'final':j['opponent_final']}] if j.get('opponent_final') is not None else [])
                for other in opponents:bonuses.append(bonus_line(other['name']+' 기본 보정',other['die'],other['basic_bonuses'],other['final'],len(opponents)>1))
                comparison='최종 비교 상대 **'+cell(next((o['name'] for o in opponents if o['final']==j.get('opponent_final')),'상대'))+'**'
        else:comparison='당시 주사위·보정값 미복구'
        operation_text=''
        op=j.get('operation_modifier')
        if op:
            side='우리' if op['applied_to']=='player' else '적'
            operation_text='<br><br>**'+side+' 작전 보정**<br>'+f"병력 {op['personnel']:+} · 운용능력 차이 {op['equipment']:+} · 장비 전력비 {op.get('equipment_ratio',0):+} · 지형 {op['terrain']:+} · 합계 **{op['total']:+}**"
        from 전쟁공개표시 import operation_details,loss_details
        operation_text+=operation_details(op)+loss_details(state,j,turn)
        excluded=j.get('excluded_bonuses');missing=' · '.join(map(cell,excluded)) if excluded else '없음.' if excluded==[] else '당시 목록 미복구'
        changes=[cell(f"{c['target']} **{c['before']}→{c['after']}**") for c in j['changes']]
        for key,label in [('cash_change','현금'),('reserve_change','비상준비금')]:
            if j.get(key) and (key=='cash_change' or j[key]['before']!=j[key]['after']):
                c=j[key];changes.append(f"{label} **{c['before']}→{c['after']}**")
        content=fill('result',heading=cell(f"{j['field']}{j['choice']} — {j['grade']}"),speech=speech,adoption=adoption,comparison='<br><br>'+cell(comparison_line(j)),
                     bonuses=''.join('<br><br>'+v for v in bonuses),excluded=missing,operation=operation_text,registration=registration_display(j),changes='<br>'.join(changes))
        validate_result_layout(content,j.get('player_die') is not None)
        rows.append((person(state,j['reporter'],j.get('office_display_at_turn')) if j.get('reporter') else '당시 보고자 미복구',content))
    return f'**{turn}턴 결과**\n\n'+(table(rows,'결과 보고') if rows else '새 판정 결과 없음.')+'\n'


def automatic_reports(records):
    completions=[];periodic=[]
    labels={'tank':'전차','fighter':'전투기','bomber':'폭격기','destroyer':'구축함','cruiser':'순양함','battleship':'전함'}
    for record in records:
        r=dict(record);kind=r.get('kind')
        if kind in ('war_lessons','armistice'):
            completions.append(r);continue
        if kind not in ['completion','production','foreign_growth','periodic']:continue
        if kind=='completion':
            j=r['judgment'];base=' · '.join(f'{k} {v:+}' for k,v in j['player_basic_bonuses'].items())
            r['judgment']=f"D20 **{j['player_die']}** · {base} · 최종 **{j['player_final']}** · DC **{j['dc']}**<br>빠진 명시 보정: "+(' · '.join(j['excluded_bonuses']) or '없음.')
            r['changes']=' · '.join(f"{c['target']} **{c['before']}→{c['after']}**" for c in r['changes']) or '변동 없음.'
            completions.append(r)
        else:
            if kind!='foreign_growth':r['changes']=' · '.join(f"{c['target']} **{c['before']}→{c['after']}**" for c in r['changes']) or '변동 없음.'
            if kind=='production':r['quantities']=' · '.join(f'{labels[k]} {v}'+('척' if k in ['destroyer','cruiser','battleship'] else '대') for k,v in r['quantities'].items())
            periodic.append(r)
    return completions,periodic

def render_events(state,events=None):
    rows=[]
    for e in events if events is not None else state['current_events']:
        if state['period']['turn'] >= state['rules'].get('character_dialogue',{}).get('effective_from_turn',10**9):
            for item in [e]+e['choices']:
                if dialogue_errors(item.get('speech','')):raise ValueError('인물 대사에 진행자 관점 표현 혼입')
        if has_actual_opponent(e):validate_interaction(state,e)
        if len(e['choices'])!=3:raise ValueError('사건 선택지는 3개')
        from 정책선택지검수 import validate as validate_policy_choices
        validate_policy_choices(state,e)
        validate_reporter_first_choice(state,e)
        choices=[]
        for i,c in enumerate(e['choices'],1):
            rendered=fill('choice',number=i,cost_period=cost_period_display(c),**{k:cell(v) for k,v in choice_display(state,e,c).items()})
            from 전쟁공개표시 import choice_details
            rendered+=choice_details(state,e,c)
            from 사건역량 import display as capacity_display
            rendered+=capacity_display(e,i)
            validate_choice_heading(state,c,i,rendered)
            choices.append(rendered)
        actual=e.get('actual_opponent')
        opponent=''
        if actual:
            summary=actual_opponent_bonus(state,e)
            opponent=fill('actual_opponent',**{k:cell(actual[k]) for k in ['name','failure_effect']},bonuses=cell(summary['labels']),bonus_values=cell(summary['values_text']),bonus_total=cell(summary['total_text']))
        if e.get('capacity_contract'):
            opponent+='<br><br>발생 근거: '+cell(e['occurrence_basis'])+'<br>판정 범위: '+cell(e['resolution_scope'])
        content=fill('event',title=cell(e['title']),speech=cell(e['speech']),choices='<br><br>'.join(choices),actual_opponent=opponent)
        rows.append((person(state,e['reporter']),content))
    return table(rows,'보고 및 선택지')

def render_completion(state,record):
    if record.get('kind')=='armistice':
        return table([(person(state,record['reporter']),'“'+cell(record['speech'])+'”<br><br>'+'<br>'.join(str(i)+'. '+cell(c) for i,c in enumerate(record['clauses'],1)))],'협정 체결 — '+cell(record['title']))
    if record.get('kind')=='war_lessons':
        lines=[]
        for row in record['evaluation']:
            result=('긍정 구성 1개' if row['polarity']>0 else '부정 구성 1개' if row['polarity']<0 else '추가 없음')
            text=cell(row['capacity'])+f": 초성공 {row['positive_battles']}회 · 초실패 {row['negative_battles']}회 → {row['score']:+} · {result}"
            if row['component']:text+=component_registration({'component':row['component'],'capacity':row['capacity'],'polarity':row['polarity'],'before':row['bonus_before'],'after':row['bonus_after']})
            lines.append(text)
        return table([(person(state,record['reporter']),'“'+cell(record['speech'])+'”<br><br>'+'<br><br>'.join(lines))],'특별 사건 — '+cell(record['title']))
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
    from 항공지원표시 import render as render_air_support
    rows=[]
    for p in (project_view(state,x) for x in state['projects']):
        if p['status'] in ['completed','완료']:continue
        due=p.get('due') or p.get('annual_cycle',{}).get('next_settlement')
        rows.append('| '+cell(p['name'])+' | '+cell(p.get('phase',p['status']))+' | '+cell(known(due))+' |')
    blocks={'projects':fill('project_table',rows='\n'.join(rows)) if rows else '',
            'completions':'\n\n'.join(render_completion(state,r) for r in completions or []),
            'periodic':render_periodic(state,periodic or []),
            'events':(render_events(state)+'\n\n'+render_air_support(state['current_events'])).rstrip() if state['current_events'] else ''}
    from 동원기반 import report as mobilization_report
    if any(e.get('event_kind')=='war' for e in state['current_events']):blocks['events']+='\n\n'+mobilization_report(state)
    return fill('start',turn=state['period']['turn'],year=state['period']['year'],quarter=state['period']['quarter'],
                cash=state['national']['현금'],reserve=state['reserve']['score'],
                **{k:'\n\n'+v if v else '' for k,v in blocks.items()})+'\n'

def validate_result_display(j,state):
    errors=korean_speech_errors(j['speech']) if j.get('speech') else []
    p=next((p for p in state['portraits'] if p['name']==j['reporter']),None)
    if p is None:errors.append('보고자 미등록')
    if j['player_final']!=j['player_die']+j['player_bonus_sum']+j.get('difficulty_adjustment',0):errors.append('우리 최종값 불일치')
    return errors
