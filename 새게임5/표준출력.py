"""기존 고정 출력틀 재사용. 저장 보고값/원장 스냅샷만 표시하며 추첨/정산하지 않는다."""
import html
import importlib.util
import json
from pathlib import Path
from string import Template

ROOT=Path(__file__).resolve().parent
TEMPLATES=json.loads((ROOT/'출력틀.json').read_text())['templates']
spec=importlib.util.spec_from_file_location('display_numbers',ROOT/'성장률계산.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)


def esc(value):return html.escape(str(value),quote=False).replace('|','&#124;').replace('\n','<br>')

def fill(template_name,**values):return Template(TEMPLATES[template_name]).substitute(values)


def report_person(s,ident):
    p=s['people'][ident]
    image=p.get('report_thumbnail')
    picture=f'![{esc(p["name"])}](../{image})<br>' if image else ''
    return picture+esc(p['name'])+'<br>'+esc(p['office'])+'<br>'+esc(p.get('faction') or '')


def person_heading(s,ident):
    p=s['people'][ident]
    return esc(p['name']+' '+p['office']+'·'+(p.get('faction') or ''))


def bonus_text(b):
    return ' + '.join(esc(k)+' '+f'{int(v):+d}' for k,v in b['parts'].items())+' = '+str(b['total'])


def quarter_label(index):return str(1836+index//4)+'년 '+str(index%4+1)+'분기'


def changes_text(record):
    lines=[]
    if 'cash_before' in record:lines.append('현금 '+g.format_score(record['cash_before'])+' → '+g.format_score(record['cash_after']))
    for c in record['changes']:
        if 'before' in c:line=c['label']+' '+g.format_score(c['before'])+' → '+g.format_score(c['after'])
        elif 'annual_pp' in c:
            line=c['label']+' '+g.format_score(c['annual_pp'],change=True)+'%p · '+quarter_label(c['start'])+'~'+quarter_label(c['end']-1)+' · 10년'
            if c.get('reward_die') is not None:line+=' · 보상 주사위 '+str(c['reward_die'])
        elif c['label']=='파벌 이전':line=c['from']+' → '+c['to']+' '+g.format_score(c['amount'])
        elif c['label']=='장기 착수':line='장기 착수 · 현금 '+g.format_score(c['paid'])+' · '+str(c['duration'])+'분기'
        elif c['label']=='등록 보정치':line='등록 보정치 '+c['name']+' '+f'{c["modifier"]:+d}'
        else:raise ValueError('미지원 결과 표시·누락 금지')
        lines.append(esc(line))
    for d in record['deferred']:lines.append(esc(d['kind']+': '+d['reason']))
    return '<br>'.join(lines) or '수치 변화 없음'


def choice_effects(choice):
    disclosure=choice['disclosure']
    lines=[esc(choice['expected_effect']), '성장 대상·근거: '+esc('; '.join(disclosure['targets']) or '없음')]
    if choice['mode']=='project':lines.append('착수 비용·기간과 완료 성장보상은 별도 판정. 완료 보상구간은 할인/증가 후 실제 착수확정기간(거점수 배수 전)에 따름')
    execution={'choice':'선택안 집행','none':'미집행','winner':'최종 상대안 집행'}
    for row in disclosure['rows']:
        direct='; '.join(row['direct']) or '직접효과 없음'
        growth='; '.join(row['growth']) or '성장효과 없음'
        detail=row['grade']+': '+growth+' · '+direct
        if choice['mode']=='project':
            detail+=' · 착수 시 현금 '+g.format_score(row['cash'])+' / '+str(row['duration'])+'분기'
            if row['start_direct']:detail+=' · 착수효과 '+ '; '.join(row['start_direct'])
        else:detail+=' · 기본 집행비 '+g.format_score(row['cash'])
        detail+=' · '+execution[row['execution']]
        lines.append(esc(detail))
    if disclosure.get('attitude'):lines.append(esc(disclosure['attitude']))
    return '<br>'.join(lines)


def event_block(s,event):
    choices=[]
    for c in event['choices']:
        cost='현금 '+g.format_score(c['cash_cost'])+' × 참여거점 '+str(c['disclosure']['participant_count'])+'개'
        if c['mode']=='project':
            spec=c['project_spec'];cost+=' (최소 '+g.format_score(spec['cash']['min'])+') · 기간 '+str(spec['duration']['base'])+'분기 (최소 '+str(spec['duration']['min'])+') × 참여거점수'
            cost+=' · 완료DC '+str(spec['completion_dc'])+' · 조건 '+spec['completion_condition']
        effect=choice_effects(c)+'<br>보상 유형: '+esc(c['reward_kind'])+' · 추가희생 배율 '+esc(c['extra_burden'])+' · 보정40분기 · 다음 분기 발효'
        effect+='<br>추가희생 근거: '+esc(c['disclosure']['burden_reason'])
        effect+='<br>초등급 등록 보정치: '+esc(c['component_spec']['success_name'])+' / '+esc(c['component_spec']['failure_name'])
        choices.append(fill('choice',number=c['number'],proposer=person_heading(s,c['proposer_id']),title=esc(c['title']),speech=esc(c['speech']),
            mode='장기' if c['mode']=='project' else '즉시',difficulty=esc(event['difficulty']),opposition='정책경쟁' if event['type']=='policy_competition' else '실제대항',
            cost_period=esc(cost)+'<br>',basis=bonus_text(event['bonuses'][str(c['number'])]),expected_effect=effect))
    opponent=''
    if event['type']=='actual_opposition':
        o=event['opponent'];b=event['opponent_bonus']
        opponent=fill('actual_opponent',name=esc(o['name']),failure_effect=esc(o['failure_effect']),bonuses=bonus_text(b),bonus_values=str(b['total']),bonus_total=b['total'])
    return fill('event',title=esc(event['title']),speech=esc(event['speech']),actual_opponent=opponent,choices='<br><br>'.join(choices))


def result_block(record):
    if record['kind']=='completion':
        judgment=fill('comparison_nonopposed',die_sides=20,player_die=record['die'],player_bonus=record['bonus']['total'],adjustment='',player_final=record['final'],dc=record['dc'],margin=record['margin'],grade=record['grade'])
        judgment+='<br>완료조건: '+esc(record['condition_reason'])
        if not record['condition_met']:judgment+='<br>완료조건 불성립으로 실패 확정·위 주사위는 참고값' 
        return fill('completion',project=esc(record['title']),grade=record['grade'],speech=esc(record['speech']),judgment=judgment,status=record['status'],changes=changes_text(record))
    other=record['opponent']
    compare=fill('comparison_opposed',die_sides=10,player_die=record['player_die'],player_bonus=record['player_bonus'],adjustment=f'{record["adjustment"]:+d}',player_final=record['player_final'],
                 opponent_name=esc(record['opponent_name']),opponent_die=other['die'],opponent_bonus=other['bonus'],opponent_final=other['final'],margin=record['margin'],grade=record['grade'])
    adoption='' if record['adopted'] is None else '<br>집행안: '+str(record['adopted'])+'번'
    bonuses='<br>우리 보정: '+bonus_text(record['bonuses'])+'<br>상대 보정: '+bonus_text(record['opponent_bonuses'])
    # 모든 정책 대안의 저장 주사위를 노출해 최종 상대 선택을 검토할 수 있게 한다.
    if len(record['opponents'])>1:bonuses+='<br>다른 대안 판정: '+' / '.join(str(o['choice'])+'번 D10 '+str(o['die'])+'+보정'+str(o['bonus'])+'='+str(o['final']) for o in record['opponents'])
    components=[c for c in record['changes'] if c['label']=='등록 보정치']
    registration=''.join(fill('component_registration',polarity='긍정' if c['modifier']>0 else '부정',component=esc(c['name']),capacity=esc(c['field_name']),before=c['before_summary'],after=c['after_summary']) for c in components)
    if registration:registration+='<br>등록 요약이며 실제 판정은 조건에 맞는 항목만 적용'
    return fill('result',heading=esc(record['title'])+' — '+record['grade'],speech=esc(record['speech']),comparison='<br>'+compare,adoption=adoption,bonuses=bonuses,
                excluded='<br>'.join(esc(x) for x in record['bonuses']['excluded']) or '없음',operation='',registration=registration,changes=changes_text(record))


def render_report(s):
    q=s['quarter_index'] if s['phase']=='open' or not s['started'] else s['quarter_index']-1
    year,quarter=1836+q//4,q%4+1
    periodic=[]
    for r in s['settlements']:
        if r['quarter']!=q:continue
        if r['kind']=='finance':content=fill('periodic',speech='올해 세입과 평시 운영비를 정산했습니다.',changes='총징세 '+g.format_score(r['gross'])+' · 운영비 '+g.format_score(r['upkeep'])+' · 현금 '+g.format_score(r['before'])+' → '+g.format_score(r['after']))
        else:
            content=fill('periodic',speech='직전 연도의 국정 성장을 정산했습니다.',changes='<br>'.join(esc(label)+' '+g.format_score(value,change=True) for label,value in r['summary'].items()))
            content+='<br>성장 기회 검토(부족 순): '+ '<br>'.join(esc(s['countries']['조선']['nodes'][row['node_id']]['name']+' '+row['field'])+': 제안 '+str(row['offered'])+' / 선택 '+str(row['selected'])+' / 성과판정 '+str(row['executed']) for row in r['opportunity_review'])
        periodic.append(fill('row',reporter='정기정산',content=content))
    periodic_text='\n\n'+fill('periodic_table',rows='\n'.join(periodic)) if periodic else ''
    result_rows=[fill('row',reporter=report_person(s,r['reporter_id']),content=result_block(r)) for r in s['results'] if r['quarter']==q]
    completion_text='\n\n'+fill('table',title='판정·성과',rows='\n'.join(result_rows)) if result_rows else ''
    rows=[fill('row',reporter=report_person(s,e['reporter_id']),content=event_block(s,e)) for e in s['events'].values() if e['quarter']==q and e['status']=='published']
    events='\n\n'+fill('table',title='사건·선택지',rows='\n'.join(rows)) if rows else ''
    projects=[p for p in s['projects'].values() if p['status']=='active']
    project_text='\n\n'+fill('project_table',rows='\n'.join('| '+esc(p['title'])+' | 진행 중 | '+str(1836+p['due']//4)+'년 '+str(p['due']%4+1)+'분기 |' for p in projects)) if projects else ''
    report=fill('start',turn=q+1,year=year,quarter=quarter,cash=g.format_score(s['cash']),reserve='미정' if s['reserve'] is None else g.format_score(s['reserve']),projects=project_text,completions=completion_text,periodic=periodic_text,events=events)
    if not s['started']:report+='\n\n준비 원장입니다. 첫 분기를 개시하거나 사건을 편성하지 않았습니다.'
    return report


def markdown_table(headers,rows):
    return '| '+' | '.join(headers)+' |\n|'+'---|'*len(headers)+'\n'+'\n'.join('| '+' | '.join(esc(v) for v in row)+' |' for row in rows)+'\n'


def render_scoreboard(s):
    """정산 완료 원장의 저장합계만 사용. 불명인 편제/수치는 미정 유지."""
    q=s['quarter_index'];year,quarter=1836+q//4,q%4+1
    status='진행 중' if s['phase']=='open' else '시작 전' if not s['started'] else '다음 분기 개시 전'
    lines=[f'# 점수표 — {year}년 {quarter}분기 조선',f'\n{q+1}턴 {status}.\n','## 조선 국정표\n']
    nation=s['countries']['조선'];local=s['national_totals']['조선'];central=nation['central']
    pairs=[['현금',g.format_score(s['cash'])],['왕권',g.format_score(central['왕권'])]]+[[f,g.format_score(local[f])] for f in g.RULE['fields']]+[[f,g.format_score(central[f])] for f in ['외교','육군','해군','공군']]
    lines.append(markdown_table(['항목','현재'],pairs));lines.append('비상준비금: '+('미정' if s['reserve'] is None else g.format_score(s['reserve']))+'\n')
    ref=s['finance_reference'];lines.append(markdown_table(['재정 참고 ('+str(ref['reference'])+')','금액'],[['총징세',g.format_score(ref['gross'])],['평시비',g.format_score(ref['upkeep'])],['순수입',g.format_score(ref['net'])]]))
    lines.append('### 거점별 국정점수\n');lines.append(markdown_table(['거점']+list(g.RULE['fields']),[[n['name']]+[g.format_score(n['scores'][f]) for f in g.RULE['fields']] for n in nation['nodes'].values()]))
    lines.append('한성은 경기와 분리, 제주는 전라도에 포함. 국가 합계는 반올림 전 값 기준.\n')
    lines.append('## 정치세력\n'+markdown_table(['파벌','세력'],[[p,g.format_score(v)] for p,v in s['factions'].items()]))
    fields=list(g.RULE['fields'])+['육군','해군','공군','외교'];rows=[]
    for name,country in s['countries'].items():
        if name=='조선':continue
        rows.append([name]+[g.format_score(s['national_totals'][name][f] if f in g.RULE['fields'] else country['central'][f]) for f in fields])
    lines.append('## 외국 국정 — 초기 추정 및 실제 정산\n'+markdown_table(['국가']+fields,rows))
    lines.append('### 외교·국가 상태\n'+markdown_table(['국가','왕권/중앙 통제','외교 역량','민심','대조선 태도'],[[c,'미정',g.format_score(v['central']['외교']),g.format_score(s['national_totals'][c]['민심']),g.format_score(s['attitudes'][c]) if c in s['attitudes'] else '미등록'] for c,v in s['countries'].items() if c!='조선']))
    lines.append('## 육군 상비·예비 편제 — 승인 추정\n'+markdown_table(['구분','사단','병력','상태'],[['전국 운용 병력',str(s['army']['division_equivalents'])+'개 환산',f'{s["army"]["personnel"]:,}명','상비/예비·배치 미정'],['추가 예비','미정','미정','별도 추정 전']]))
    lines.append('### 전차\n'+markdown_table(['구분','편제','수량','상태'],[['전차','미편성','0대','기술/도입 전']]))
    lines.append('## 해병 — 승인 추정\n'+markdown_table(['구분','사단','병력','상태'],[['독립 해병','미정','미정','별도 초기 추정 없음']]))
    lines.append('## 해군 편제 — 승인 추정\n'+markdown_table(['함종','보유','가용(보유에 포함)'],[[kind,str(count)+'척',str(s['deployable_ships'][kind])+'척'] for kind,count in s['ships'].items()]))
    lines.append('조선 전통 군선의 슬루프 분류는 서양 슬루프 동등 성능을 뜻하지 않는다. 함대/배속/성능 보정 미정.\n')
    lines.append('## 공군 편제\n'+markdown_table(['기종','보유','작전편제','잉여'],[[name,'0대','미편성','—'] for name in ['전투기','폭격기','훈련기']]))
    lines.append('## 장기프로젝트\n'+markdown_table(['사업','상태','다음 검증·정산'],[[p['title'],p['status'],f'{1836+p["due"]//4}년 {p["due"]%4+1}분기'] for p in s['projects'].values()] or [['등록 사업 없음','미착수','—']]))
    reps=[p for p in s['people'].values() if p['name'] in ['정기은','권세린','오해린']]
    lines.append('## 민간대표 중앙 지지파벌\n'+markdown_table(['인물','직책','파벌'],[[p['name'],p['office'],str(p['faction'])+'·기반에 따른 추정'] for p in reps]))
    lines.append('## 운영·미정 항목\n\n국정 성장은 매년1분기 직전연도분 정산, 징세/평시비는2분기. 중앙 성장 지급은 보류. 미수교 태도는 미등록이며0/50으로 바꾸지 않는다.\n\n미정: 준비금·상비/예비/해병 및 거점 배치·외국 병력/함선·함선 성능/전투 보정·국왕 신상. 미지원: 신규 전쟁 판정·영토 이관·새 기술 해금/군사 생산의 실행 표준. 이 경우 임의 값으로 진행하지 않는다.\n\n32분야 성장 연결은 추천이며 추천 밖 보상도 인과근거/사전공개로 허용. 모든 점수변경은 실행원장 기준. [규정](새게임규정.md) · [초기 추정근거](1836외교군종추정.json).\n\n표시는 소수 둘째 자리 반올림. 합계는 반올림 전 값 기준.\n')
    return '\n'.join(lines)


def write_views(state,folder):
    """커밋된 원장으로부터 뷰 생성. 실패하면 원장 revision으로 재생성할 수 있다."""
    import hashlib
    import os
    import tempfile
    folder=Path(folder)
    report=render_report(state);scoreboard=render_scoreboard(state)
    stamp='<!-- 원장 revision: '+str(state['revision'])+' -->\n'
    texts={'보고서.md':stamp+report+'\n','점수표.md':stamp+scoreboard}
    manifest={'revision':state['revision'],'files':{name:hashlib.sha256(value.encode()).hexdigest() for name,value in texts.items()}}
    texts['출력검수.json']=json.dumps(manifest,ensure_ascii=False,indent=2)+'\n'
    for name,value in texts.items():
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=folder,delete=False) as f:
            temp=Path(f.name)
            try:f.write(value);f.flush();os.fsync(f.fileno())
            except BaseException:temp.unlink(missing_ok=True);raise
        os.replace(temp,folder/name)
    return manifest


def verify_views(state,folder):
    import hashlib
    folder=Path(folder)
    manifest=json.loads((folder/'출력검수.json').read_text())
    if manifest['revision']!=state['revision']:raise ValueError('원장/출력 버전 불일치·refresh 필요')
    for name in ('보고서.md','점수표.md'):
        value=(folder/name).read_bytes()
        if hashlib.sha256(value).hexdigest()!=manifest['files'][name]:raise ValueError('출력 변경 감지·refresh 필요')
    return True
