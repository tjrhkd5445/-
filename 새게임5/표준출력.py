"""기존 고정 출력틀 재사용. 저장 보고값/원장 스냅샷만 표시하며 추첨/정산하지 않는다."""
import html
import copy
import importlib.util
import json
import re
from pathlib import Path
from string import Template

ROOT=Path(__file__).resolve().parent
TEMPLATES=json.loads((ROOT/'출력틀.json').read_text())['templates']
spec=importlib.util.spec_from_file_location('display_numbers',ROOT/'성장률계산.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
spec_backup=importlib.util.spec_from_file_location('new5_backup',ROOT/'백업검수.py')
BACKUP=importlib.util.module_from_spec(spec_backup);spec_backup.loader.exec_module(BACKUP)
spec_category=importlib.util.spec_from_file_location('modifier_category',ROOT/'보정분류.py')
generation_category=importlib.util.module_from_spec(spec_category);spec_category.loader.exec_module(generation_category)
spec_agreed=importlib.util.spec_from_file_location('agreed_display',ROOT/'합의정치이전.py')
AGREED=importlib.util.module_from_spec(spec_agreed);spec_agreed.loader.exec_module(AGREED)


spec_relative=importlib.util.spec_from_file_location('relative_display',ROOT/'상대판정.py')
relative=importlib.util.module_from_spec(spec_relative);spec_relative.loader.exec_module(relative)

spec_workload=importlib.util.spec_from_file_location('scoreboard_workload',ROOT/'시대작업량.py')
workload=importlib.util.module_from_spec(spec_workload);spec_workload.loader.exec_module(workload)


def esc(value):return html.escape(str(value),quote=False).replace('|','&#124;').replace('\n','<br>')

def event_heading(state, event):
    """편성 정보로 사건 구분을 표시하며 저장 제목은 변경하지 않는다."""
    title = event['title']
    slot = next((item for item in state.get('schedule', [])
                 if item['id'] == event.get('slot_id')), None)
    if not slot:
        return title
    if slot['kind'] == 'regional':
        label = state['countries']['조선']['nodes'][slot['node_id']]['name']
    elif slot['kind'] == 'central':
        prefix = slot['id'].rsplit('-slot-', 1)[0] + '-slot-'
        central = [item for item in state['schedule']
                   if item['id'].startswith(prefix) and item['kind'] == 'central']
        label = '중앙 ' + str(next(i for i, item in enumerate(central, 1)
                                   if item['id'] == slot['id']))
    else:
        return title
    # 이미 지역·중앙 구분을 넣은 제목도 중복 표시하지 않는다.
    title = re.sub(r'^(?:중앙\s*\d+|' + re.escape(label) + r')\s*·\s*', '', title)
    return label + ' · ' + title


def display_scores(scores):
    return esc(', '.join(f'{name} {value:.2f}' for name,value in scores.items()))


def display_power(power):
    if 'advantage' in power:
        return g.format_score(power['advantage'])+' (기여도)'
    exponent=power['log_power']
    return g.format_score(2**exponent) if abs(exponent)<1000 else '2^'+format(exponent,'.2f')


def requirement_formula(event, choice):
    if relative.is_integrated(event):
        return '통합 난이도 **'+esc(choice['requirement']['difficulty'])+'**'
    rule=event['relative_rule'];spec=choice['requirement']
    task=g.number(rule['task_levels'][str(spec['level'])])
    labels={1:'기초 과업',2:'표준 과업',3:'공통체계 도입',4:'권한 재편',5:'국가 복합 개편'}
    if choice.get('workload_reference'):
        parts=['시대 기준 '+g.format_score(choice['workload_reference']['base']),
               labels[spec['level']]+' '+g.format_score(task/g.number(event['workload_rule']['task_normalizer']))]
    else:
        parts=[labels[spec['level']]+' 기준값 '+g.format_score(task)]
    parts.append({'single':'단일 범위','regional':'지역 범위','wide':'광역 범위','national':'전국 범위'}[spec['scale']]+' '+g.format_score(rule['scale_factors'][spec['scale']]))
    parts.append({'familiar':'익숙한 업무','new':'새 방법·전문업무','complex':'복합 업무'}[spec['complexity']]+' '+g.format_score(rule['complexity_factors'][spec['complexity']]))
    return ' × '.join(parts)+' = **'+g.format_score(choice['requirement_value'])+'**'


def fill(template_name,**values):return Template(TEMPLATES[template_name]).substitute(values)


def report_person(s,ident):
    p=s['people'][ident]
    image=p.get('report_thumbnail')
    picture=f'![{esc(p["name"])}]({ROOT.parent/image})<br>' if image else ''
    return picture+esc(p['name'])+'<br>'+esc(p['office'])+'<br>'+esc(p.get('faction') or '')


def person_heading(s,ident):
    p=s['people'][ident]
    return esc(p['name']+' '+p['office']+'·'+(p.get('faction') or ''))


def bonus_text(b, *, bold=False):
    """이름만 표시하고 중복방지용 parts 키/적용ID는 내부에 보존한다."""
    ids=set(b.get('applied_modifier_ids',[]))|set(b.get('automatic_modifier_ids',[]))
    def label(key):
        for ident in ids:
            suffix=' ['+ident+']'
            if key.endswith(suffix):return key[:-len(suffix)]
        # 이전 원장 중 적용ID 목록이 없는 보정 키도 호환한다.
        return re.sub(r' \[(?:joseon[0-9]+-modifier-[0-9]+|[^\[\]\r\n]*:component)\]$','',key)
    def value(v):return '**'+f'{int(v):+d}'+'**' if bold else f'{int(v):+d}'
    total='**'+f'{b["total"]:+d}'+'**' if bold else str(b['total'])
    parts=dict(b['parts'])
    # 과거 저장값도 합계는 유지하고 출처 분야 역량 하나로 표시한다.
    automatic=set(b.get('automatic_modifier_ids',[]))
    keys=[k for k in parts if any(k.endswith(' ['+ident+']') for ident in automatic)]
    if keys and b.get('source_field_id') is not None:
        fields={f['id']:f['name'] for file in ('구형사건분야.json','사건분야.json') for f in json.loads((ROOT/file).read_text())['fields']}
        aggregate=sum(parts.pop(k) for k in keys)
        name=fields[b['source_field_id']]+' 역량'
        parts[name]=parts.get(name,0)+aggregate
    return ' + '.join(esc(label(k))+' '+value(v) for k,v in parts.items())+' = '+total


def project_status(state,project):
    if project.get('service_rollout'):
        loader=importlib.util.spec_from_file_location('service_rollout_display',ROOT/'군역시범.py')
        rollout=importlib.util.module_from_spec(loader);loader.loader.exec_module(rollout)
        return rollout.rollout_status(state,project)
    if project['status']=='awaiting_start':return '착수 대기 ('+quarter_label(project['auto_start_quarter'])+')'
    if project['status']=='delayed':return '보완 중' if project['choice']['project_spec'].get('project_type')=='objective' else '준공 지연'
    return '진행 중'


def project_due(p):
    return p['auto_start_quarter']+p['duration'] if p['status']=='awaiting_start' else p.get('auto_complete_quarter',p['due'])


def quarter_label(index):return str(1836+index//4)+'년 '+str(index%4+1)+'분기'


def faction_score(value):
    value=g.number(value)
    return f'{int(value):,}' if value==value.to_integral_value() else g.format_score(value)


def report_results(s):
    """이번 보고 분기의 저장 결과만 사용한다. 과거 역산·복사·보관 조회 없음."""
    q=s['quarter_index'] if s['phase']=='open' or not s['started'] else s['quarter_index']-1
    return [r for r in s['results'] if r['quarter']==q]


def changes_text(record):
    lines=[]
    if 'cash_before' in record:lines.append('현금 '+g.format_score(record['cash_before'])+' → '+g.format_score(record['cash_after']))
    # 표시값이 같은 조선 9개 지역 보상만 전국 한 줄로 묶는다.
    nationwide={'한성','경기도','충청도','전라도','경상도','강원도','황해도','평안도','함경도'}
    groups={}
    for index,change in enumerate(record['changes']):
        match=re.fullmatch(r'조선 (.+) (.+) 연성장 보정',change.get('label',''))
        if match and 'annual_pp' in change:
            key=(match[2],change['start'],change['end'],g.format_score(change['annual_pp'],change=True))
            groups.setdefault(key,[]).append((index,match[1]))
    collapsed={};hidden=set()
    for (field,start,end,value),rows in groups.items():
        if len(rows)==len(nationwide) and {node for _,node in rows}==nationwide:
            collapsed[rows[0][0]]='전국 '+field+' 연성장 보정 '+value+'%p · '+quarter_label(start)+'~'+quarter_label(end-1)+' · 10년'
            hidden.update(index for index,_ in rows[1:])
    population_rows=[c for c in record['changes'] if c.get('label','').endswith(' 외부 인구 유입·정착') and 'before' in c and 'after' in c]
    population_shown=False
    shown_pools=set()
    for index,c in enumerate(record['changes']):
        if index in hidden:continue
        if c in population_rows:
            if population_shown:continue
            population_shown=True
            deltas=[g.number(row['after'])-g.number(row['before']) for row in population_rows]
            each=sum(deltas)//len(deltas)
            if all(delta==each for delta in deltas[:-1]) and deltas[-1]>=each:
                line='인구 유입·정착: 거점당 '+format(each,'+,')+'명'
                remainder=deltas[-1]-each
                if remainder:line+='(잔여 '+format(remainder,',')+'명은 '+population_rows[-1]['label'].removesuffix(' 외부 인구 유입·정착')+')'
            else:line='인구 유입·정착: 총 '+format(sum(deltas),'+,')+'명('+str(len(deltas))+'개 거점 배분)'
            lines.append(esc(line));continue
        if index in collapsed:
            lines.append(esc(collapsed[index]));continue
        pool=c.get('growth_pool')
        if pool:
            key=(pool['id'],pool['field'],c['start'],c['end'])
            if key in shown_pools:continue
            shown_pools.add(key)
            lines.append(esc('성장 보상: '+pool['field']+' 연성장 보정 총량 '+g.format_score(pool['total'],change=True)+'%p ÷ 수혜거점 '+str(pool['count'])+'개 = 거점당 '+g.format_score(c['annual_pp'],change=True)+'%p · '+quarter_label(c['start'])+'~'+quarter_label(c['end']-1)+' · 10년'))
            lines.append(esc('수혜거점: '+' · '.join(pool['nodes'])))
            continue
        if c['label']=='최초 외교태도 확정':line=c['country']+' 최초 대조선태도 '+str(c['value'])+' 확정'
        elif c['label'] in ('외교 협력 성립','외교 협력 약속','외교 협력 미성립'):line=c['country']+' '+c['name']+' · '+c['label']
        elif c['label']=='외교 통보 집행':
            fields={'representative_present':'대표 파견','relation':'외교 관계','trade_active':'교역','cooperations':'지정 협력'}
            values={True:'있음',False:'없음','traditional':'전통 관계','established':'공식 관계','severed':'단절','active':'유효','ended':'종료'}
            line=c['country']+' '+fields[c['field']]+' '+values[c['before']]+' → '+values[c['after']]
        elif c['label']=='외교 통보 집행 저지':line=c['country']+'의 통보 집행 저지 · 기존 관계 유지'
        elif 'before' in c:line=c['label']+' '+g.format_score(c['before'])+' → '+g.format_score(c['after'])
        elif 'annual_pp' in c:
            line=c['label']+' '+g.format_score(c['annual_pp'],change=True)+'%p · '+quarter_label(c['start'])+'~'+quarter_label(c['end']-1)+' · 10년'
            if c.get('reward_die') is not None:line+=' · 보상 주사위 '+str(c['reward_die'])
        elif c['label']=='파벌 이전':
            line=' '.join(fill('faction_change',faction=esc(name),before=faction_score(c['faction_before'][name]),after=faction_score(c['faction_after'][name])) for name in (c['from'],c['to']))
        elif c['label']=='관직 파직':line=c['name']+' '+c['office']+' 파직 · 후임 미정'
        elif c['label']=='특별조사단 설치':line=c['name']+' 설치'
        elif c['label']=='군역 시범 제도 적용':line='군역·군역세 시범 제도 적용: '+esc(' · '.join(c['nodes']))+' · 신규 징집 없음'
        elif c['label']=='육군 훈련 인수':line=c['name']+' · '+c['grade']+' '+format(c['amount'],',')+'명 확보·승급'
        elif c['label']=='즉시 징집 지연':line=c['name']+' · '+quarter_label(c['due'])+' 기본 인원 확보 예정'
        elif c['label']=='군사 자산 인수':line='군사 자산 '+c['name']+' '+str(c['amount'])+' 인수 · 계획량 ×'+str(c['multiplier'])+' · 연간 유지비 '+g.format_score(c['annual_upkeep'])+' · '+('운용 가능' if c['service_ready'] else '운용 인력·여건 확보 대기')
        elif c['label']=='장기 착수':line='장기 착수 · 현금 '+g.format_score(c['paid'])+' · '+str(c['duration'])+'분기'
        elif c['label']=='시설 보정치 등록':line='시설 보정치 '+c['name']+' · '+c['field_name']+' '+f'{c["modifier"]:+d}'
        elif c['label']=='대학 사업비 후불 예약':line='사업비 '+f'{float(c["amount"]):.2f}'+' · '+quarter_label(c['due'])+' 세입 정산 후 일괄 지급 예정'
        elif c['label']=='완료 제도 보정치 등록':line='제도 보정치 '+c['name']+' · '+c['field_name']+' '+f'{c["modifier"]:+d}'
        elif c['label']=='착수 지연·재판정 없음':line=quarter_label(c['due'])+' 자동 착수 예정 · 성장률 보상 없음'
        elif c['label']=='준공 지연·성장률 없음':line='성장률 보상 없음 · '+quarter_label(c['due'])+' 자동 완공 예정'
        elif c['label']=='보완 지연·추가 보상 없음':line='추가 성장률 보상 없음 · '+quarter_label(c['due'])+' 보완 후 자동 완료 예정'
        elif c['label']=='등록 보정치':line='등록 보정치 '+c['name']+' '+f'{c["modifier"]:+d}'
        else:raise ValueError('미지원 결과 표시·누락 금지')
        lines.append(esc(line))
    for d in record['deferred']:
        if d['kind'] in ('중앙점수 성장','중앙성장','중앙점수 직접증감'):continue
        lines.append(esc(d['kind']+': '+d['reason']))
    return '<br>'.join(lines) or '수치 변화 없음'


def effect_text(value, targets):
    """실제 대상만 강조. 먼저 이스케이프하고 긴 지역/분야명부터 치환한다."""
    text=esc(value)
    terms=set()
    for location,score in targets:
        terms.update((esc(location+' '+score),esc(score)))
    if not terms:return text
    pattern='|'.join(re.escape(t) for t in sorted(terms,key=lambda t:(-len(t),t)))
    return re.sub(pattern,lambda m:'**'+m.group(0)+'**',text)


def compact_effects(s,c):
    if c.get('agreed_political_reward'):
        return AGREED.disclosure(c)
    if c.get('cash_reward'):
        reward=c['cash_reward']
        return '현금 수입: 성공/대성공/초성공 '+('/'.join('+'+reward['amounts'][g] for g in ('성공','대성공','초성공')))+' · 실패계열 수입 없음. 기준 연간 징세액 '+reward['annual_tax_base'][:8]+' × 등급 1/4/7 × 비용 배율 '+reward['cost_multiplier']+' · 집행 비용 별도.'
    pact=c.get('cooperation_frozen',{})
    if pact.get('conditional_commitment'):
        return esc(c['expected_effect'])+'<br>**보장 조건:** '+esc(pact['record']['terms'])+'<br>**실패계열:** 조약·조건부 지원 의무 미성립·현금 지출 없음·자동 비밀 누설 없음.'
    if c.get('project_spec',{}).get('university'):return c['expected_effect']
    if c.get('project_spec',{}).get('service_reform'):return c['expected_effect']
    if c.get('population_reward'):
        reward=c['population_reward']
        table=c['project_spec']['completion_effects_by_grade'] if c['mode']=='project' else c['effects_by_grade']
        amounts=[sum(x['delta'] for x in table[grade] if x['kind']=='population_inflow') for grade in ('성공','대성공','초성공')]
        return '국외 인구 정착 총량: 성공/대성공/초성공 '+('/'.join(format(n,',') for n in amounts))+'명 · 수혜거점 '+str(len(reward['node_ids']))+'개에 균등 배분(잔여는 마지막 거점). 실패계열 0명 · 국내 이동 제외·같은 인원 중복 지급 없음.'
    attitude_countries=list(dict.fromkeys(effect['country'] for effects in c.get('effects_by_grade',{}).values() for effect in effects if effect.get('kind')=='attitude'))
    if attitude_countries:
        return ' · '.join(esc(country)+' 태도 증감' for country in attitude_countries)
    targets=[]
    for t in c['growth_targets']:
        location=s['countries'][t['country']]['nodes'][t['node_id']]['name'] if t['scope']=='node' else '중앙'
        targets.append((location,t['score']))
    if c.get('growth_distribution'):
        distribution=c['growth_distribution'];base=c['growth_targets'][0]
        area='전국' if distribution['coverage']=='nationwide' else '적용 지역'
        if distribution['version'] in (2,3,4) and not c.get('project_spec',{}).get('negative_removal_reward_version'):
            facility=c.get('project_spec',{}).get('facility_capacity')
            suffix=(' 준공 시설 역량은 사업 전체 +'+str(facility['modifier'])+'로 한 번 등록.') if facility else ''
            return base['country']+' '+area+' '+'**'+esc(base['score'])+'** 성장 보상 총량을 **'+str(len(distribution['node_ids']))+'개 지역에 균등 배분**.'+suffix
        return '완료 성공은 부정치 제거만. 대성공·초성공은 제거와 '+base['country']+' '+area+' '+'**'+esc(base['score'])+'** 성장 보상 총량 A를 **'+str(len(distribution['node_ids']))+'개 지역에 균등 배분**. 실패계열은 보완 기간 동안 부정치 유지 후 자동 제거. 대실패·초실패의 같은 총량 −A 배분은 유지. 초등급 역량은 기존 규칙에 따라1회.'
    if c.get('project_spec',{}).get('negative_removal_reward_version')==1:
        return '완료: 성공은 부정치 제거. 대성공·초성공은 제거 + 지정 분야 성공 성장률 보상. 실패계열은 1/2/3분기 보완 후 자동 제거, 대실패·초실패의 같은 크기 음수 성장률 보정은 유지. 성장 대상: '+esc(' · '.join(location+' '+score for location,score in targets))
    if c.get('civil_savings_version')==2:
        return '성공/대성공/초성공: 다음 재정정산부터 남은 관청 민간운영비 1%/2%/3% 추가 절감(기존 계수 × 0.99/0.98/0.97). 별도 성공은 곱하여 누적·실패계열 현상 유지·즉시 현금 및 성장 보상 없음.'
    if c.get('civil_savings_version')==1:
        return '성공/대성공/초성공: 다음 재정정산부터 관청 민간운영비 1%/2%/3% 절감(계수 0.99/0.98/0.97). 실패계열 현상 유지. 같은 계수 중복 누적 없음·즉시 현금 및 성장 보상 없음.'
    summary=c.get('expected_effect_short')
    if not isinstance(summary,str) or not summary.strip():
        summary=' · '.join(location+' '+score for location,score in targets)+' 기반 강화.' if targets else c['expected_effect'].split('。')[0].split('. ')[0]
    return effect_text(summary,targets)


def event_block(s,event):
    if event.get('type_validation_version'):
        spec=importlib.util.spec_from_file_location('event_type_validator',ROOT/'사건유형검수.py')
        validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
        validator.validate_event(event)
    if event.get('dialogue_validation_version'):
        spec=importlib.util.spec_from_file_location('dialogue_validator',ROOT/'대사검수.py')
        validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
        validator.validate_event(event)
    choices=[]
    fields={f['id']:f['name'] for file in ('구형사건분야.json','사건분야.json') for f in json.loads((ROOT/file).read_text())['fields']}
    for c in event['choices']:
        cost='현금 **'+g.format_score(c['cash_cost'])+'** × 참여거점 **'+str(c['disclosure']['participant_count'])+'개**'
        central_pool=c.get('growth_distribution',{}).get('version')==3
        pooled=c.get('growth_distribution',{}).get('version')==2
        if central_pool:cost='총현금 **'+g.format_score(c['cash_cost'])+'** · 참여거점 **1개** · 성장 총량 ÷ 수혜거점 **'+str(len(c['growth_distribution']['node_ids']))+'개**'
        if pooled:cost='총현금 **'+g.format_score(c['cash_cost'])+'** · 효과 ÷ 참여거점 **'+str(len(c['growth_distribution']['node_ids']))+'개**'
        total_terms=c.get('total_terms_version')==1
        if total_terms:
            cost=('총사업비' if c['mode']=='project' else '총비용')+' **'+g.format_score(c['project_spec']['cash']['base'] if c['mode']=='project' else c['cash_cost'])+'**'
            if c['mode']=='immediate':cost+=' · 시행 시점 **이번 턴**'
        if c.get('task_reward') and c['task_reward']['version']!=3 and c.get('growth_targets') and not c.get('army_action'):
            cost+=' · 성장 보상 **'+g.format_score(c['task_reward']['multiplier'])+'배**'
            if c['task_reward']['version']==2:cost+=' (통합 난이도 '+esc(c['task_reward']['difficulty'])+')'
            else:cost+=' (과업 '+g.format_score(c['task_reward']['task_factor'])+' × 범위 '+g.format_score(c['task_reward']['scale_factor'])+')'
        if c['mode']=='project':
            spec=c['project_spec']
            preview=c.get('workload_duration',{}).get('converted',spec['duration'])
            cost+=(' · 총기간 **' if total_terms else ' · 기간 **')+str(preview['base'])+'분기**'+('' if total_terms else (' (확정)' if c.get('army_action') else ' × 1개 참여거점' if central_pool else ' × '+(str(len(c['growth_distribution']['node_ids']))+'개 거점' if pooled else '참여거점수')))
            if c.get('workload_duration') and not c.get('army_action'):
                cost+=' · 예상 범위 '+str(preview['min'])+'~'+str(preview['max'])+'분기 · 착수 직전 확정'
            if event.get('relative_rule'):
                cost+=' · 완료 '+('난이도 **'+esc(spec['completion_level']) if relative.is_integrated(event) else '요구 수준 **'+str(spec['completion_requirement']))+'** · 착수 전문 역량 고정'
            else:cost+=' · 완료: D20+착수 때 적용한 역량 합계 / 완료 DC **'+str(spec['completion_dc'])+'**'
        if total_terms and c.get('growth_distribution'):
            cost+='<br>**성장 배분:** 보상 총량 ÷ 수혜거점 **'+str(len(c['growth_distribution']['node_ids']))+'개**'
        if c['mode']=='project' and c['project_spec'].get('project_type')=='objective':
            cost+=' · 완료 실패/대실패/초실패는 1/2/3분기 보완 후 자동 완료·추가 비용/판정 없음'
        stages=c.get('project_spec',{}).get('service_reform',{}).get('stages')
        if stages:cost+='<br>**순차 시행:** '+' → '.join(esc(r['name']) for r in stages)+' · 총기간 내 순차 운영 · 최종 완료 후 계산식 일괄 적용'
        income=c.get('project_spec',{}).get('public_facility')
        if income:
            if 'base_construction_cost' in income:cost+=' · 민간분 포함 시설 기본 건설비 '+g.format_score(income['base_construction_cost'])
            cost+=' · 시설 순수익 연 '+g.format_score(g.number(income.get('net_yield_rate','0.05'))*100)+'% × 국가 몫 '+g.format_score(g.number(income['state_share'])*100)+'%'
            if 'concession_quarters' in income:cost+=' · '+str(income['concession_quarters'])+'분기 후 국가 몫 '+g.format_score(g.number(income['state_share_after'])*100)+'%'
        if event['type']=='project_start' and not event.get('relative_rule'):
            funding=c['project_spec'].get('funding',{'state_cash_share':1})
            cost+=' · 착수 D20+역량 대 DC **'+str(event['start_dc'])+'** · 국가 현금 부담 '+g.format_score(g.number(c['project_spec']['cash']['base'])*g.number(funding['state_cash_share']))
        effect=compact_effects(s,c)
        if event.get('effect_selection_version'):
            review=c['effect_review']
            if 'political_influence' in {review['primary'],*review.get('secondary',[])} and not event.get('agreed_political_transfer'):
                effect+=' · 파벌 이전 성공2/대성공2×D2/초성공2×D3, 실패 역방향·기본 이전 대체'
        if c['disclosure'].get('attitude'):effect+=' · '+esc(c['disclosure']['attitude'])
        military=c.get('project_spec',{}).get('military_asset')
        if military:
            effect+='<br>계획 수량 '+str(military['quantity'])+' · 완료 성공 ×1 / 대성공·초성공 ×2 · 실패 1/2/3분기 지연 후 기본량 인수 · 초성공 출처 역량 +1'
            effect+='<br>병종·선형·기종: '+esc(military['model'])+' · 대당/인당 연간 유지비 '+g.format_score(military['unit_annual_upkeep'])
            effect+='<br>기술: '+esc(military['technology_basis'])+' · 최대 2배 예산: '+esc(military['budget_basis'])+' · 운용: '+esc(military['service_basis'])
            for resource in military['resources']:
                effect+='<br>자원 '+esc(resource['id'])+' · 가용 '+str(resource['capacity'])+' · 단위 소요 '+str(resource['per_unit'])+' · '+esc(resource['basis'])
        army_action=c.get('army_action')
        if army_action:
            effect+='<br>육군 '+esc({'recruit':'즉시 징집','train':'기존 병력 단계 승급','special':'특임군 신규 양성'}[army_action['operation']])+' · 기본 '+format(army_action['quantity'],',')+'명'
            effect+='<br>'+('승급 인원 고정·성공 이상 한 단계 상승' if army_action['operation']=='train' else '성공 기본량·대성공/초성공 2배·추가 양성비 없음')+' · 실패/대실패/초실패 1/2/3분기 보완 후 기본량 · 초성공/초실패 출처 역량 +1/−1'
        component=c['component_spec']
        if 'success_category' in component or 'failure_category' in component:
            effect+='<br>등록 종류: 초성공 '+esc(generation_category.LABELS[component.get('success_category','experience')])+' / 초실패 '+esc(generation_category.LABELS[component.get('failure_category','experience')])
        roleplay=s.get('roleplay_dc_reviews',{}).get(event['id'])
        numbered=event.get('numbered_policy')
        label={'policy_competition':'정책경쟁','actual_opposition':'실제대항','project_start':'합의 장기착수 D20'}[event['type']]
        if event.get('relative_rule'):
            forecast=copy.deepcopy(c['relative_forecast'])
            review=s.get('roleplay_dc_reviews',{}).get(event['id']) if c['number']==1 else None
            if review and review.get('status')=='final':
                if relative.is_integrated(event):forecast=relative.integrated().roleplay(forecast,review)
                else:
                    forecast['log_ratio']-=review['delta']/12
                    forecast['probabilities']=relative.probabilities(forecast['log_ratio'])
            cost+='<br>**요구 수준:** '+requirement_formula(event,c)
            cost+='<br>'+relative.summary(forecast).split('<br>',1)[0]
            if review:
                cost+='<br>역할극 요구 수준: '+g.format_score(review.get('base_requirement',review['base_dc']))+' → '+g.format_score(review.get('final_requirement',review['final_dc'])) if review['status']=='final' else '<br>역할극 요구 수준 검토 중·판정 대기'
            label='비대항' if numbered and c['number']==1 else '1번과 정책경쟁' if numbered else '실제대항' if event['type']=='actual_opposition' else '합의 장기착수'
            if numbered:
                effect+='<br>**실패:** 선택한 1번의 실패 효과 적용 · 파벌 이전 없음' if c['number']==1 else '<br>**패배:** 1번 자동 집행 · 실패등급 효과 · 1번 비용 음수 허용'
        elif numbered:
            if c['number']==1:
                label='비대항'
                cost+='<br>**판정:** D10 + 보정 **'+str(event['bonuses']['1']['total'])+'** / 즉시·착수 DC **'+str(numbered['nonopposed_dc'][event['difficulty']])+'**'
                if roleplay:
                    cost+='<br>역할극 기준 DC '+str(roleplay['base_dc'])+' · '+('검토 중·판정 대기' if roleplay['status']=='open' else '조정 '+format(roleplay['delta'],'+d')+' → 최종 DC **'+str(roleplay['final_dc'])+'** · '+esc(roleplay['reason']))
                effect+='<br>**실패:** 선택한 1번의 실패 효과 적용'+(' · 장기 착수 실패' if c['mode']=='project' else '')+' · 파벌 이전 없음'
            else:
                label='1번과 대항'
                effect+='<br>**패배:** 1번 자동 집행 · 실패등급 효과 · 1번 비용 지출·현금 음수 허용'
        choices.append(fill('choice',number=c['number'],proposer=person_heading(s,c['proposer_id']),title=esc(c['title']),speech=esc(c['speech']),
            field=esc(fields[c['component_spec']['field_id']]),mode=({'construction':'장기 구축형','objective':'장기 목표형'}.get(c['project_spec'].get('project_type'),'장기·유형 지정 필요') if c['mode']=='project' else '즉시형'),difficulty=esc(c['requirement']['difficulty'] if relative.is_integrated(event) else event['difficulty']),opposition=label,
            cost_period=cost+'<br>',basis=((esc(str(event['bonuses'][str(c['number'])]['parts']))) if event.get('relative_rule') else bonus_text(event['bonuses'][str(c['number'])],bold=True))+(' · 역량은 이 안 선택 시에만 경쟁 판정에 적용' if event['type']=='policy_competition' and not numbered else ''),expected_effect=effect))
    opponent=''
    if event['type']=='actual_opposition':
        o=event['opponent'];b=event['opponent_bonus']
        failure_notice=''
        if event.get('automatic_faction_transfer'):
            failure_notice+='<br>**파벌 이전:** 선택안 제안자↔상대 파벌'
        alignment=event.get('political_alignment_review')
        if alignment:
            failure_notice+='<br>**대항자 소속:** '+esc(alignment['affiliation_faction'])
            failure_notice+='<br>**영향력 이전 상대:** '+esc(alignment.get('transfer_faction') or '없음 · 소속만으로 파벌 간 대립을 인정하지 않음')
        elif not o.get('country') and o.get('faction') and o.get('faction_basis_reason'):
            failure_notice+='<br>**상대 파벌 연결:** '+esc(o['faction'])
        if event.get('relative_rule'):
            opponent=fill('relative_actual_opponent',name=esc(o['name']),requirement=requirement_formula(event,o),failure_notice=failure_notice,bonuses=bonus_text(b))
        else:opponent=fill('actual_opponent',name=esc(o['name']),failure_notice=failure_notice,bonuses=bonus_text(b),bonus_values=str(b['total']),bonus_total=b['total'])
    return fill('event',title=esc(event_heading(s,event)),speech=esc(event['speech']),actual_opponent=opponent,choices='<br><br>'.join(choices))


def result_block(record, state):
    if record.get('judgment_mode') == 'roleplay_agreement':
        agreement = record['agreement']
        terms = '<br>'.join(esc(term) for term in agreement['terms'])
        return ('**' + esc(record['title']) + ' — 합의 확정 (' + esc(record['grade']) + ')**<br>“'
                + esc(record['speech']) + '”<br>' + terms + '<br>' + changes_text(record))
    if record.get('relative_result'):
        rr=record['relative_result']
        stage='완료판정 ' if record['kind']=='completion' else '착수판정 ' if record['kind']=='project_start' else ''
        content='**'+esc(record['title'])+' — '+stage+esc(record['grade'])+'**<br>“'+esc(record['speech'])+'”<br>'+relative.summary(rr).split('<br>',1)[0]
        if rr.get('roleplay_review'):
            review=rr['roleplay_review'];content+='<br>역할극 요구 수준 '+g.format_score(review['base_requirement'])+' → '+g.format_score(review['final_requirement'])+' · '+esc(review['reason'])
        if record['kind']=='event':
            event=state['events'][record['id']]
            chosen=next(c for c in event['choices'] if c['number']==record['choice'])
            adopted=next((c for c in event['choices'] if c['number']==record['adopted']),None)
            if adopted and adopted['number']!=record['choice']:content+='<br>정책경쟁 패배로 1번의 해당 실패등급 효과 적용'
            content+='<br>최종 수행력 '+display_power(rr['ours'])+' · 국정 원점수: '+display_scores(rr['ours']['national_scores'])
            content+='<br>적용 전문성 '+g.format_score(rr['ours']['expert'])+' · 집행 지원 '+g.format_score(rr['ours']['political'])+' · 왕권 '+g.format_score(rr['ours']['royal'])
            content+='<br>적용 역량·지원: '+bonus_text(record['bonuses'])
            if rr.get('opponent'):content+='<br>상대 최종 수행력 '+display_power(rr['opponent'])+' · 상대 국정 원점수: '+display_scores(rr['opponent']['national_scores'])+' · 전문성 '+g.format_score(rr['opponent']['expert'])+' · 집행 지원 '+g.format_score(rr['opponent']['political'])
            content+='<br>미적용 요청 역량: '+(' · '.join(esc(x.split(':',1)[0]) for x in record['bonuses']['excluded']) or '없음')
        if record.get('status'):content+='<br>상태: '+esc(record['status'])
        if record.get('auto_complete_quarter') is not None:content+='<br>'+('추가 성장률 보상 없음 · '+quarter_label(record['auto_complete_quarter'])+' 보완 후 자동 완료 예정' if record.get('project_type')=='objective' else '성장률 보상 없음 · '+quarter_label(record['auto_complete_quarter'])+' 자동 완공 예정')
        return content+'<br>'+changes_text(record)
    if record['kind']=='project_start':
        if record.get('automatic'):
            return '**'+esc(record['title'])+' — 지연 후 자동 착수**<br>“'+esc(record['speech'])+'”<br>'+changes_text(record)
        comparison=fill('comparison_nonopposed',die_sides=20,player_die=record['die'],player_bonus=record['bonus']['total'],adjustment='',player_final=record['final'],dc=record['dc'],margin=record['margin'],grade=record['grade'])
        return '**'+esc(record['title'])+' — '+esc(record['grade'])+'**<br>“'+esc(record['speech'])+'”<br>'+comparison+'<br>착수 보정: '+bonus_text(record['bonus'])+'<br>'+changes_text(record)
    if record['kind']=='completion':
        if record.get('automatic'):
            return '**'+esc(record['title'])+(' — 보완 후 자동 완료**<br>“' if record.get('project_type')=='objective' else ' — 지연 후 자동 완공**<br>“')+esc(record['speech'])+'”<br>최초 완료 판정: '+esc(record['grade'])+' 유지 · 추가 성장률 보상 없음 · 재판정·추가 비용 없음<br>'+changes_text(record)
        judgment=fill('comparison_nonopposed',die_sides=20,player_die=record['die'],player_bonus=record['bonus']['total'],adjustment='',player_final=record['final'],dc=record['dc'],margin=record['margin'],grade=record['grade'])
        judgment+='<br>완료 보정: '+bonus_text(record['bonus'])
        if record.get('auto_complete_quarter') is not None:
            judgment+='<br>'+('추가 성장률 보상 없음 · '+quarter_label(record['auto_complete_quarter'])+' 보완 후 자동 완료 예정' if record.get('project_type')=='objective' else '성장률 보상 없음 · '+quarter_label(record['auto_complete_quarter'])+' 자동 완공 예정')
        return fill('completion',project=esc(record['title']),grade=record['grade'],speech=esc(record['speech']),judgment=judgment,status=record['status'],changes=changes_text(record))
    other=record['opponent']
    if record.get('judgment_mode')=='nonopposed':
        compare=fill('comparison_nonopposed',die_sides=10,player_die=record['player_die'],player_bonus=record['player_bonus'],adjustment='',player_final=record['player_final'],dc=record['dc'],margin=record['margin'],grade=record['grade'])
    else:compare=fill('comparison_opposed',die_sides=10,player_die=record['player_die'],player_bonus=record['player_bonus'],adjustment=f'{record["adjustment"]:+d}',player_final=record['player_final'],
                 opponent_name=esc(record['opponent_name']),opponent_die=other['die'],opponent_bonus=other['bonus'],opponent_final=other['final'],margin=record['margin'],grade=record['grade'])
    if record.get('roleplay_dc_review'):
        review=record['roleplay_dc_review']
        compare+='<br>역할극 기준 DC '+str(review['base_dc'])+' · 조정 '+format(review['delta'],'+d')+' → '+str(review['final_dc'])+' · '+esc(review['reason'])
    if record.get('adjudication_override'):
        compare='사용자 확정: '+str(record['choice'])+'번 안을 '+esc(record['grade'])+'으로 처리 · 기존 주사위는 변경 없이 이력에 보존'
    event=state['events'][record['id']]
    chosen=next(c for c in event['choices'] if c['number']==record['choice'])
    def choice_label(choice):
        person=state['people'][choice['proposer_id']]
        return f"{person['name']} {person['office']}의 {choice['number']}번 안 ‘{choice['title']}’"
    speech=record['speech']
    if record['adopted'] is None:
        speech=(choice_label(chosen)+'의 착수 여건을 갖추지 못하여 집행하지 못하였사옵니다.') if record.get('judgment_mode')=='nonopposed' else choice_label(chosen)+'을 추진하였으나, '+record['opponent_name']+'의 반대에 막혀 집행하지 못하였사옵니다.'
        adoption=''
    else:
        adopted=next(c for c in event['choices'] if c['number']==record['adopted'])
        label=choice_label(adopted)
        if record['choice']!=record['adopted']:
            speech=choice_label(chosen)+'을 선택하셨으나 정책경쟁에서 패하여, '+label+'을 집행하였사옵니다.'
        elif '공개된 집행·성과 기준으로 처리' in speech:
            speech=label+'을 선택하여 집행하였사옵니다.'
        adoption=''
    bonuses='<br>우리 보정: '+bonus_text(record['bonuses'])
    if record.get('opponent_bonuses') is not None:bonuses+='<br>상대 보정: '+bonus_text(record['opponent_bonuses'])
    if record.get('judgment_mode') in ('nonopposed','baseline_opposed'):
        compare='**판정 방식:** '+('비대항' if record['judgment_mode']=='nonopposed' else '1번과 대항')+'<br>'+compare
    # 모든 정책 대안의 저장 주사위를 노출해 최종 상대 선택을 검토할 수 있게 한다.
    if len(record['opponents'])>1:bonuses+='<br>다른 대안 판정: '+' / '.join(str(o['choice'])+'번 D10 '+str(o['die'])+'+보정'+str(o['bonus'])+'='+str(o['final']) for o in record['opponents'])
    components=[c for c in record['changes'] if c['label']=='등록 보정치']
    registration=''.join(fill('component_registration',polarity='긍정' if c['modifier']>0 else '부정',component=esc(c['name']),capacity=esc(c['field_name']),before=c['before_summary'],after=c['after_summary']) for c in components)
    if registration:registration+='<br>해당 분야 역량 누적값이며 이후 그 분야 판정에 조건 없이 자동 적용'
    return fill('result',heading=esc(record['title'])+' — '+record['grade'],speech=esc(speech),comparison='<br>'+compare,adoption=adoption,bonuses=bonuses,
                excluded='<br>'.join(esc(x.split(':',1)[0]) for x in record['bonuses']['excluded']) or '없음',operation='',registration=registration,changes=changes_text(record))


def held_events_text(s):
    rows=[]
    for slot in s.get('schedule',[]):
        hold=slot.get('player_hold',{})
        if slot.get('generation_stage')!='awaiting_player_decision' and hold.get('status')!='pending':continue
        block=slot.get('generation_block',{})
        label=slot.get('title') or slot['id']
        target=slot.get('core_target')
        if target:label+=' · '+str(target)
        reason=hold.get('player_text') if hold.get('status')=='pending' else block.get('reason')
        details=[]
        for country,review in slot.get('diplomacy_candidate_review',{}).items():
            if review.get('blocked_reason'):details.append(esc(country+'：'+review['blocked_reason']))
            for candidate in review.get('excluded',[]):
                details.append(esc(country+' · '+candidate['name']+'：'+'、'.join(candidate['reasons'])))
        rows.append(fill('held_event',title=esc(label),reason=esc(reason or '보류 사유 미기록 — 확인 필요'),details=('<br>'+'<br>'.join(details)) if details else ''))
    return ('\n\n'+fill('table',title='보류 사건',rows='\n'.join(rows))) if rows else ''


def render_report(s, event_ids=None):
    if event_ids is not None:
        wanted=set(event_ids)
        known=set(s['events'])|{d['id'] for d in s.get('event_drafts',[])}
        if not wanted or not wanted<=known:raise ValueError('보고 대상 사건ID 오류')
        s=copy.deepcopy(s)
        s['events']={k:v for k,v in s['events'].items() if k in wanted}
        s['event_drafts']=[d for d in s.get('event_drafts',[]) if d['id'] in wanted]
        s['results']=[r for r in s['results'] if r['id'] in wanted]
        s['completion_reports']=[]
        s['report_result_ids']=list(wanted)
        s['report_phase']='judgment'
    q=s['quarter_index'] if s['phase']=='open' or not s['started'] else s['quarter_index']-1
    year,quarter=1836+q//4,q%4+1
    fallback='judgment' if any(r['kind']=='event' for r in report_results(s)) else 'turn_start'
    show_turn_start=s.get('report_phase',fallback)=='turn_start'
    periodic=[]
    for r in (s['settlements'] if show_turn_start else []):
        if r['quarter']!=q:continue
        if r['kind']=='finance':content=fill('periodic',speech='올해 세입과 평시 운영비를 정산했습니다.',changes='총징세 '+g.format_score(r['gross'])+(' · 관세 순수입 '+g.format_score(r['customs_income']) if 'customs_income' in r else '')+' · 공공시설 순수익 '+g.format_score(r.get('public_facility_income',0))+' · 운영비 '+g.format_score(r['upkeep'])+' · 현금 '+g.format_score(r['before'])+' → '+g.format_score(r['after']))
        else:
            content=('“조선의 연간 국정 점수와 외국의 십년 국정 점수 정산을 마쳤사옵니다.”' if r.get('foreign_decennial') else '“직전 연도의 조선 국정 점수 정기정산을 마쳤사옵니다.”' if 'foreign_decennial' in r else '“직전 연도의 조선과 외국 국정 점수 정기정산을 마쳤사옵니다.”')
        periodic.append(fill('row',reporter='정기정산',content=content))
    periodic_text='\n\n'+fill('periodic_table',rows='\n'.join(periodic)) if periodic else ''
    result_rows=[fill('row',reporter=report_person(s,r['reporter_id']),content=result_block(r,s)) for r in report_results(s) if r['quarter']==q and r['kind']!='completion' and (not s.get('report_result_ids') or r['id'] in s['report_result_ids'])]
    completion_text='\n\n'+fill('table',title='판정·성과',rows='\n'.join(result_rows)) if result_rows else ''
    rows=[fill('row',reporter=report_person(s,e['reporter_id']),content=event_block(s,e)) for e in s['events'].values() if e['quarter']==q and e['status']=='published']
    for draft in s.get('event_drafts',[]):
        if s.get('report_result_ids') and draft['id'] not in s['report_result_ids']:continue
        if draft['quarter']!=q or draft['status'] not in ('awaiting_player_free_action','awaiting_start_modifiers','awaiting_capacity_requests'):continue
        if draft['status']=='awaiting_capacity_requests':
            rows.append(fill('row',reporter=report_person(s,draft['reporter_id']),content=event_block(s,draft)+'<br><br>**사전공개 · 사용자 추가 역량 제안 대기 · 미판정**'))
            continue
        if draft['status']=='awaiting_start_modifiers':
            rows.append(fill('row',reporter=report_person(s,draft['reporter_id']),content=event_block(s,draft)+'<br><br>**착수 사전공개 · 사용자 추가 역량 제안 대기 · 아직 주사위를 굴리지 않았습니다.**'))
            continue
        if draft.get('choices'):
            content=event_block(s,draft)
            proposer=s['people'][draft['third_choice_proposer_id']] if not draft.get('free_action') else None
            if draft.get('free_action'):
                if draft.get('free_action_version')==2:
                    content+='<br><br>**역할극 완성안 1번 · 사용자 추가 보정 확정 및 판정 지시 대기 · 아직 판정하지 않습니다.**'
                else:
                    content+='<br><br>**대신들과의 역할극 논의 대기 — 1번을 선택하거나 새로운 2번을 작성할 수 있습니다. 아직 판정하지 않습니다.**'
            else:content+='<br><br>**3. '+esc(proposer['name']+' '+proposer['office'])+'**<br>（내용 공란 — 사용자 담판·자유행동 대기）'
        else:
            content='**'+esc(event_heading(s,draft))+'**<br><br>“'+esc(draft['speech'])+'”'
            if draft.get('free_action') and draft.get('type')=='policy_competition':
                content+='<br><br>**사건 유형:** 정책경쟁형 · 완성된 1번은 비대항'+(' 상대 수행력 판정' if draft.get('quarter',s['quarter_index'])>=relative.RULE['activation_quarter'] else ' D10')+'<br>**실제 상대:** 없음'
            elif draft.get('free_action') and draft.get('type')=='actual_opposition':
                opponent=draft['opponent']
                content+='<br><br>**사건 유형:** 실제대항형 · 완성된 1번은 공개 상대와 '+('상대 수행력 대항' if draft.get('quarter',s['quarter_index'])>=relative.RULE['activation_quarter'] else 'D10 대항')
                content+='<br>**실제 상대:** '+esc(opponent['name'])
                if opponent.get('requirement',{}).get('difficulty'):
                    content+='<br>**상대 요구 수준:** 통합 난이도 **'+esc(opponent['requirement']['difficulty'])+'**'
                else:
                    content+='<br>**상대 보정:** '+esc(opponent.get('bonus_text',opponent.get('bonus','사전 공개 보정 참조')))
                if draft.get('political_alignment_review'):
                    alignment=draft['political_alignment_review']
                    content+='<br>**추진 측:** '+esc(alignment['initiator']['name'])
                    content+='<br>**대립 쟁점:** '+esc(alignment['conflict'])
                    content+='<br>**대항자 소속:** '+esc(alignment['affiliation_faction'])
                    content+='<br>**영향력 이전 상대:** '+esc(alignment.get('transfer_faction') or '없음 · 소속만으로 파벌 간 대립을 인정하지 않음')
                elif not opponent.get('country') and opponent.get('faction'):
                    content+='<br>**상대 파벌 연결:** '+esc(opponent['faction'])
                saved_bonus=draft.get('opponent_bonus') or draft.get('free_action_origin',{}).get('opponent_bonus')
                content+='<br>**상대 보정 기준:** '+(bonus_text(saved_bonus) if saved_bonus else esc(opponent.get('bonus_text','사전 공개 보정 참조')))
            else:
                content+='<br><br>**실제 상대:** '+esc(draft.get('opponent_name','미확정'))
            content+='<br>**사용자 자유행동 대기 — 선택지는 제시하지 않습니다.**'
        content+='<br><br>**논의 중 · 자유행동을 채운 뒤 전체안을 확정하며 아직 판정하지 않습니다.**'
        rows.append(fill('row',reporter=report_person(s,draft['reporter_id']),content=content))
    events='\n\n'+fill('table',title='사건·선택지',rows='\n'.join(rows)) if rows else ''
    projects=[p for p in s['projects'].values() if p['status'] in ('active','delayed','awaiting_start')]
    project_text='\n\n'+fill('project_table',rows='\n'.join('| '+esc(p['title'])+' | '+project_status(s,p)+' | '+str(1836+project_due(p)//4)+'년 '+str(project_due(p)%4+1)+'분기 |' for p in projects)) if projects else ''
    completed={r['id']:r for r in report_results(s) if show_turn_start and r['kind']=='completion'}
    for notice in (s.get('completion_reports',[]) if show_turn_start else []):
        record=notice['record']
        if record['quarter']==q:
            completed.setdefault(record['id'],record)
    if completed:
        if not project_text:project_text='\n\n'+fill('project_table',rows='| 진행 사업 없음 | — | — |')
        completed_rows=[fill('row',reporter=report_person(s,r['reporter_id']),content='**판정 시점: '+quarter_label(r['quarter'])+'**<br>'+result_block(r,s)) for r in completed.values()]
        project_text+='\n\n'+fill('table',title='사업 완료 보고',rows='\n'.join(completed_rows))
    report=fill('start',turn=q+1,year=year,quarter=quarter,cash=g.format_score(s['cash']),reserve='미정' if s['reserve'] is None else g.format_score(s['reserve']),projects=project_text,completions=completion_text,periodic=periodic_text,events=events)
    report+=held_events_text(s)
    if not s['started']:report+='\n\n준비 원장입니다. 첫 분기를 개시하거나 사건을 편성하지 않았습니다.'
    pending=[r for r in s.get('special_events',[]) if r['status']=='queued' and r['quarter']==q+1]
    if pending:
        message='<br>'.join('**'+esc(quarter_label(r['quarter']))+' · '+esc(r['title'])+'** — 건설 방안과 비용·기간을 선택할 특별사건으로 편성합니다.' for r in pending)
        report+='\n\n'+fill('notice',title='다음 분기 특별사건',message=message)
    blocked=[r for r in s.get('pending_player_choices',[]) if r.get('status')=='blocked_cash_before_roll' and s['events'].get(r['event_id'],{}).get('quarter')==q and s['events'][r['event_id']]['status']=='published']
    if blocked:
        message='<br>'.join('**'+esc(s['events'][r['event_id']]['title'])+' · '+str(r['choice'])+'번 선택 대기** — 공개된 최대 집행비를 감당할 현금이 부족하여 주사위를 굴리지 않았습니다. 선택과 추가 역량 요청은 저장되어 있습니다.' for r in blocked)
        report+='\n\n'+fill('notice',title='자금 부족으로 판정 보류',message=message)
    return report


def markdown_table(headers,rows):
    return '| '+' | '.join(headers)+' |\n|'+'---|'*len(headers)+'\n'+'\n'.join('| '+' | '.join(esc(v) for v in row)+' |' for row in rows)+'\n'


def era_comparison(state, field, value):
    if field=='현금':return '—'
    if field=='공군' or 1836+state['quarter_index']//4>1936:return '기준 미정'
    companion='재정' if field=='행정' else '행정'
    reference=workload.reference(state,{'country':'조선','fields':[field,companion]},None)
    benchmark=g.number(reference['fields'][field]['value'])
    if benchmark<=0:return '기준 미정'
    delta=(g.number(value)/benchmark-1)*100
    percent=g.format_score(abs(delta)).rstrip('0').rstrip('.')
    if percent=='0':return '동일'
    return percent+'% '+('높음' if delta>0 else '낮음')


def render_scoreboard(s):
    """정산 완료 원장의 저장합계만 사용. 불명인 편제/수치는 미정 유지."""
    q=s['quarter_index'];year,quarter=1836+q//4,q%4+1
    status='진행 중' if s['phase']=='open' else '시작 전' if not s['started'] else '다음 분기 개시 전'
    lines=[f'# 점수표 — {year}년 {quarter}분기 조선',f'\n{q+1}턴 {status}.\n','## 조선 국정표\n']
    nation=s['countries']['조선'];local=s['national_totals']['조선'];central=nation['central']
    values=[('현금',s['cash']),('왕권',central['왕권'])]+[(f,local[f]) for f in g.RULE['fields']]+[(f,central[f]) for f in ['외교','육군','해군','공군']]
    pairs=[[f,g.format_score(value),era_comparison(s,f,value)] for f,value in values]
    lines.append(markdown_table(['항목','현재','시대 기준 대비'],pairs));lines.append('비상준비금: '+('미정' if s['reserve'] is None else g.format_score(s['reserve']))+'\n')
    ref=s['finance_reference'];lines.append(markdown_table(['재정 참고 ('+str(ref['reference'])+')','금액'],[['총징세',g.format_score(ref['gross'])],*([['관세 순수입',g.format_score(ref['customs_income'])]] if 'customs_income' in ref else []),*([['공공시설 순수익',g.format_score(ref['public_facility_income'])]] if 'public_facility_income' in ref else []),['평시비',g.format_score(ref['upkeep'])],['순수입',g.format_score(ref['net'])]]))
    lines.append('### 거점별 국정점수\n');lines.append(markdown_table(['거점','인구(명)']+list(g.RULE['fields']),[[n['name'],format(n['population'],',') if 'population' in n else '미등록']+[g.format_score(n['scores'][f]) for f in g.RULE['fields']] for n in nation['nodes'].values()]))
    if s.get('population_tracking'):
        lines.append('조선 총인구: **'+format(sum(n['population'] for n in nation['nodes'].values()),',')+'명**. 1837년 자료 기반 게임용 추정값이며, 인구 성장·징세·복무 상한은 승인 기본식과 유효한 정책을 적용.\n')
    lines.append('한성은 경기와 분리, 제주는 전라도에 포함. 국가 합계는 반올림 전 값 기준.\n')
    lines.append('### 거점별 국정점수 상승도\n\n현재 분기에 유효한 기본 성장률과 성과 보정을 합한 연간 성장률이다. 점수 반영은 매년 1분기 정산한다.\n')
    lines.append(render_node_growth(s))
    leaders=json.loads((ROOT/'정치파벌.json').read_text())['leaders']
    def leader_name(faction):
        leader=leaders[faction]
        if 'person_id' not in leader:return leader['name']
        person=s['people'][leader['person_id']]
        return person['name']+' '+person['office']
    lines.append('## 정치세력\n'+markdown_table(['파벌','수장','세력'],[[p,leader_name(p),g.format_score(v)] for p,v in s['factions'].items()]))
    fields=list(g.RULE['fields'])+['육군','해군','공군','외교'];rows=[]
    for name,country in s['countries'].items():
        if name=='조선':continue
        rows.append([name]+[g.format_score(s['national_totals'][name][f] if f in g.RULE['fields'] else country['central'][f]) for f in fields])
    lines.append('## 외국 국정 — 초기 추정 및 실제 정산\n'+markdown_table(['국가']+fields,rows))
    if s.get('foreign_growth_schedule'):
        schedule=s['foreign_growth_schedule'];year=1836+s['quarter_index']//4
        next_year=schedule['anchor_year']+((year-schedule['anchor_year'])//schedule['interval_years']+1)*schedule['interval_years']
        if (year-schedule['anchor_year'])%schedule['interval_years']==0 and schedule['last_settled_year']<year-1:next_year=year
        lines.append('외국 거점·중앙 점수는 10년마다 1분기에 갱신합니다. 다음 정산: **'+str(next_year)+'년 1분기**. 중간 연도의 연간 성장률·유효기간과 연도별 복리는 보존합니다.\n')
    lines.append('### 외교·국가 상태\n'+markdown_table(['국가','왕권/중앙 통제','외교 역량','민심','대조선 태도'],[[c,'미정',g.format_score(v['central']['외교']),g.format_score(s['national_totals'][c]['민심']),g.format_score(s['attitudes'][c]) if c in s['attitudes'] else '미등록'] for c,v in s['countries'].items() if c!='조선']))
    lines.append(render_army(s))
    if s.get('military_service_pilots'):lines.append(render_service_pilots(s))
    lines.append('### 전차\n'+markdown_table(['구분','편제','수량','상태'],[['전차','미편성','0대','기술/도입 전']]))
    crew=json.loads((ROOT/'해군승조원추정.json').read_text())['crew_per_ship']
    navy_rows=[[kind,str(count)+'척',str(s['deployable_ships'][kind])+'척',format(count*crew[kind],',')+'명 (척당 '+format(crew[kind],',')+'명)'] for kind,count in s['ships'].items()]
    navy_total=sum(count*crew[kind] for kind,count in s['ships'].items())
    navy_available=sum(count*crew[kind] for kind,count in s['deployable_ships'].items())
    navy_rows.append(['합계',str(sum(s['ships'].values()))+'척',str(sum(s['deployable_ships'].values()))+'척',format(navy_total,',')+'명'])
    lines.append('## 해군 편제 — 승인 추정\n'+markdown_table(['함종','보유','가용(보유에 포함)','해군병력'],navy_rows))
    lines.append('해군병력은 보유함 기준 승조 정원 추정입니다. 가용함에 대응하는 정원은 '+format(navy_available,',')+'명이며 보유함 정원에 포함됩니다. 실제 충원·출전 인원 확정이 아니며 수영·항구·조선소의 육상 지원 인원은 제외합니다.\n')
    lines.append('조선 전통 군선의 슬루프 분류는 서양 슬루프 동등 성능을 뜻하지 않는다. 함대/배속/성능 보정 미정.\n')
    lines.append('## 공군 편제\n'+markdown_table(['기종','보유','작전편제','잉여'],[[name,'0대','미편성','—'] for name in ['전투기','폭격기','훈련기']]))
    people=[p for p in s['people'].values() if p.get('role')!='외국 인물']
    lines.append('## 정치파벌\n'+markdown_table(['이름','직책','파벌'],[[p['name'],p['office'],p['faction']] for p in people]))
    lines.append(render_growth_status(s))
    lines.append(render_diplomacy_status(s))
    return '\n'.join(lines)


def render_diplomacy_status(s):
    """현재 외교 등록부를 표시하고 미등록 항목만 초기 사실로 안내한다."""
    data=s.get('diplomacy_registry')
    if data is None:
        profiles=json.loads((ROOT/'외교설정.json').read_text())['countries']
    else:profiles=data['countries']
    relations={'unregistered':'미수교','traditional':'전통 관계','established':'수교','severed':'단교'}
    bands=[(0,'결렬'),(19,'적대'),(39,'긴장'),(59,'중립'),(79,'우호'),(100,'긴밀')]
    rows=[];details=[];unknown=[];q=s['quarter_index']
    def flag(value,yes,no):return yes if value is True else no if value is False else '미확정'
    def current(item):
        return item.get('status')=='active' and (item.get('end_quarter') is None or item['end_quarter']>=q)
    def deadline(item):
        end=item.get('end_quarter')
        return quarter_label(end)+'까지' if end is not None else '종료 분기 미지정'
    for country,profile in profiles.items():
        attitude=s['attitudes'].get(country)
        level='미등록' if attitude is None else g.format_score(attitude)+' · '+next(label for upper,label in bands if float(attitude)<=upper)
        treaties=profile.get('treaties');active=[x for x in treaties or [] if current(x)]
        names=' · '.join(x.get('name',x['id']) for x in active) or ('미확정' if treaties is None else '없음')
        if treaties is not None and profile.get('treaties_complete') is False:names+=' · 전체 목록 미확정'
        # 전쟁 실행 스키마는 미연결이다. 빈 등록부를 평화 확정으로 바꾸지 않는다.
        war='진행 전쟁 등록 없음' if s.get('active_wars')==[] else '전쟁 기록 확인 필요'
        rows.append([country,level,relations.get(profile.get('relation'),'미확정'),war,names,
            flag(profile.get('trade_active'),'진행 중','중단·없음'),
            '대표: '+flag(profile.get('representative_present'),'주재','없음')+' / 공관: '+flag(profile.get('legation_present'),'있음','없음')])
        for collection in ('treaties','cooperations'):
            records=profile.get(collection)
            for item in records or []:
                if current(item):details.append([country,item.get('name',item['id']),'유효',deadline(item),item.get('terms','미확정')])
            if records is None or profile.get(collection+'_complete') is False:
                unknown.append(country+' '+('조약' if collection=='treaties' else '협력'))
    for promise in (data or {}).get('promises',{}).values():
        if promise.get('status')=='promised':
            spec=promise['spec'];item=spec['record']
            details.append([spec['country'],item['name'],'합의·완료 대기',deadline(item),item['terms']])
    source='현재 외교 등록부 기준.' if data is not None else '외교 등록부 미생성: 관계·교역·조약은 승인 초기 설정 기준이며, 태도는 현재 원장 기준.'
    text='## 대외 관계 현황\n\n'+source+' 미확정과 없음은 구분한다.\n\n'
    text+=markdown_table(['국가','대조선 태도','외교 관계','전쟁 상태','주요 조약','교역','대표·공관'],rows)
    text+='\n### 유효 협력·약정 및 대기 합의\n\n'
    text+=markdown_table(['상대국','협력·약정','현재 단계','기한'],[row[:4] for row in details]) if details else '확인된 유효 협력·약정 및 대기 합의 없음.\n'
    if unknown:text+='\n목록 미확정: '+esc(' · '.join(unknown))+'.\n'
    return text


def render_node_growth(s):
    from decimal import Decimal as D
    q=s['quarter_index'];rows=[]
    country='조선';c=s['countries'][country]
    for node_id,node in c['nodes'].items():
        values=[]
        for field in g.RULE['fields']:
            rate=D(str(g.RULE['base_annual_rate']))
            rate+=sum((D(str(e['annual_pp']))/100 for e in s['effects'] if e.get('scope')!='central' and (e['country'],e.get('node_id'),e['field'])==(country,node_id,field) and e['start']<=q<e['end']),D(0))
            values.append(g.format_score(rate*100)+'%')
        rows.append([country,node['name']]+values)
    return markdown_table(['국가','거점']+list(g.RULE['fields']),rows)


def render_growth_status(s):
    from decimal import Decimal as D
    q=s['quarter_index'];country='조선';c=s['countries'][country]
    central_rows=[]
    for field in c['central']:
        base=D(0) if field=='왕권' or (field=='공군' and not s['aviation_introduced']) else D(g.CENTRAL_RULE['domestic_base_annual_rate'])
        bonus=sum((D(str(e['annual_pp']))/100 for e in s['effects'] if e.get('scope')=='central' and (e['country'],e['field'])==(country,field) and e['start']<=q<e['end']),D(0))
        central_rows.append([country,field,g.format_score(base*100)+'%',g.format_score(bonus*100,change=True)+'%p',g.format_score((base+bonus)*100)+'%'])
    central_table='\n### 중앙 점수 연간 성장률\n\n'+markdown_table(['국가','점수','기본','성과 보정','현재 연간 성장률'],central_rows)
    return '## 현재 연간 성장률\n\n거점별 연간 성장률은 위의 거점별 국정점수 상승도 표에 표시한다. 중앙 점수도 매년 1분기에 직전 연도 유효기간을 정산한다.\n'+central_table


def render_modifiers(s):
    fields=json.loads((ROOT/('사건분야.json' if s.get('person_field_version')==2 else '구형사건분야.json')).read_text())['fields']
    count=len(s['field_capacities']['조선'])
    lines=[f'# 역량 — {count}개 분야 현재 집계\n',f'판정은 아래 {count}개 분야 역량 합계만 조회한다. 추가 요청도 역량 단위로 처리하며 기본 출처 역량과 중복 가산하지 않는다. 개별 구성 목록은 맨 아래 사용자 확인용으로만 제공한다.\n']
    # 표시 순서만 변경한다. 판정·역량 합계와 분야 ID는 보존한다.
    score_order=['행정','재정','상업','산업','기술','교통·통신','농림수산','교육','민심','보건','외교','왕권','육군','해군','공군']
    def targets(field):return field.get('growth_recommendations',{}).get('primary',[]) or ['기타']
    fields=sorted(fields,key=lambda field:score_order.index(targets(field)[0]) if targets(field)[0] in score_order else len(score_order))
    summary=[]
    for score in dict.fromkeys(targets(field)[0] for field in fields):
        rows=[]
        for field in fields:
            if targets(field)[0]!=score:continue
            row=s['field_capacities']['조선'][str(field['id'])]
            rows.append([field['name'],' · '.join(targets(field)),row['positive'],row['negative'],f"{row['total']:+d}"])
        summary.append('### '+score+'\n\n'+markdown_table(['분야','성장 추천','긍정 구성','부정 구성','최종 보정'],rows))
    reservations=s.get('facility_modifier_reservations',[])
    if reservations:
        lines.append('## 시설 보정 예약\n\n완공 성공 후 해당 분야 판정에 자동 적용한다. 건설 중에는 합산하지 않는다.\n')
        for reservation in reservations:
            item=reservation['modifier']
            status={'pending':'완공 대기 · 미적용','activated':'활성화 완료','failed':'완공 실패 · 미적용'}[reservation['status']]
            lines.append('- '+esc(item['name'])+' · '+esc(item['field_name'])+f" +{item['modifier']} · "+status+'\n')
    lines.insert(2,'## 분야별 요약\n\n주 대상 국정점수별로 묶으며, 복수 대상은 첫 번째 점수를 기준으로 배치한다. 실제 효과는 선택안에 따른다.\n\n'+'\n'.join(summary))
    lines.append(f'## 개별 보정 목록 — 사용자 확인용\n\n아래 목록은 역량 합계의 구성 이력이다. 진행자는 사건 생성·판정 시 이 목록을 읽거나 항목별로 선별하지 않고 위의 {count}개 역량 합계만 사용한다. 시설 예약은 활성화된 뒤 이 목록에 포함된다.\n')
    grouped={field['id']:[] for field in fields}
    for item in s['modifiers']:
        kind=generation_category.label(item)
        grouped[item['field_id']].append([item.get('country','조선'),item['name'],f"{item['modifier']:+d}",kind])
    for field in fields:
        items=grouped[field['id']]
        lines.append('### '+esc(field['name'])+'\n\n주 대상 국정점수: '+' · '.join(targets(field))+'\n\n'+(markdown_table(['국가','개별 보정','값','구분'],items) if items else '등록된 개별 보정 없음.\n'))
    if not any(grouped.values()):lines.append('등록된 개별 보정 없음.\n')
    return '\n'.join(lines)


def write_views(state,folder):
    """커밋된 원장으로부터 뷰 생성. 실패하면 원장 revision으로 재생성할 수 있다."""
    import hashlib
    import os
    import tempfile
    folder=Path(folder)
    scoreboard=render_scoreboard(state)
    stamp='<!-- 원장 revision: '+str(state['revision'])+' -->\n'
    texts={'점수표.md':stamp+scoreboard,'보정치.md':stamp+render_modifiers(state)}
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
    for name in ('점수표.md','보정치.md'):
        value=(folder/name).read_bytes()
        if hashlib.sha256(value).hexdigest()!=manifest['files'].get(name):raise ValueError('출력 변경 감지·refresh 필요')
    return True


def next_region_names(state):
    """순환 순서만 미리 표시한다. 편성·추첨·턴 진행은 하지 않는다."""
    nodes=list(state['countries']['조선']['nodes'].values())
    if len(nodes)<3:raise ValueError('지역 사건 예정 거점 부족')
    start=state['rotation']
    return [nodes[(start+i)%len(nodes)]['name'] for i in range(3)]


def deliver_report(state, folder, candidate_body=None, *, event_ids=None):
    """원장에서 전달 본문을 생성한다. 보고서.md는 읽거나 쓰지 않는다."""
    verify_views(state, folder)
    try:
        backup=BACKUP.verify(ROOT.parent)
        backup_notice=fill('push_confirmation',branch=esc(backup['branch']),commit=esc(backup['commit']))
    except BACKUP.BackupIncomplete as exc:
        backup_notice='**원격 백업 미완료:** '+esc(str(exc))+' · 저장된 결과를 보고하며 판정을 재실행하지 않습니다.'
    next_regions=fill('next_regions_notice',regions=esc(' · '.join(next_region_names(state))))
    original='<!-- 원장 revision: '+str(state['revision'])+' -->\n'+render_report(state,event_ids=event_ids)+'\n\n'+next_regions+'\n\n'+backup_notice+'\n'
    if candidate_body is not None and candidate_body!=original:
        raise ValueError('전달 예정 본문이 검수 원문과 다름·요약/재작성/누락 전달 금지')
    return original


def render_army(s):
    from decimal import Decimal as D
    loader=importlib.util.spec_from_file_location('army_display',ROOT/'육군훈련.py')
    training=importlib.util.module_from_spec(loader);loader.loader.exec_module(training)
    army=s['army']
    if not army.get('training_version'):
        return '## 육군 편제\n'+markdown_table(['병력','상태'],[[format(army['personnel'],',')+'명','등급 도입 전']])
    counts=training.totals(army);deployed=training.totals(army,True);rows=[]
    for grade,rule in training.RULE['grades'].items():
        n=counts[grade]
        rows.append([grade,format(n,','),rule['multiplier']+'배',g.format_score(D(n)*D(rule['multiplier'])),format(deployed[grade],','),g.format_score(training.annual_cost({grade:n})),g.format_score(training.annual_cost({grade:deployed[grade]},war=True)/4)])
    rows.append(['합계',format(army['personnel'],','),'—',g.format_score(training.effective(counts)),format(sum(deployed.values()),','),g.format_score(training.annual_cost(counts)),g.format_score(training.annual_cost(deployed,war=True)/4)])
    text='## 육군 등급별 병력\n\n'+markdown_table(['등급','실제 인원','전투 배율','유효 병력','출전 인원','연간 평시 유지비','출전 기준 분기 전비'],rows)
    text+='\n징집병·예비군은 비상시 편성·평시 유지비 없음. 유효 병력은 전투 판정용이며 실제 인구·비용 인원과 구분한다. 전비는 실제 출전 인원의 등급별 연간 기준액÷4이며 별도 동원 유지비는 없다.\n'
    pending=[]
    for p in army['pending_recruits'].values():pending.append([p['title'],'징집 지연',format(p['choice']['army_action']['quantity'],','),quarter_label(p['due'])])
    for p in s['projects'].values():
        a=p['choice'].get('army_action')
        if a and p['status'] in ('active','delayed'):
            pending.append([p['title'],'특임군 양성·전투 불가' if a['operation']=='special' else '승급 훈련·기존 등급 유지',format(a['quantity'],','),quarter_label(p.get('auto_complete_quarter',p['due']))])
    text+='\n### 모집·훈련 중인 병력\n\n'+(markdown_table(['사업','상태','기본 대상 인원','다음 판정·인수'],pending) if pending else '없음.\n')
    text+='\n훈련 수용 한도·자동 숙련 감퇴 없음. 신규 모집·양성은 최대 2배 인구 한도를 예약하며 훈련생·예약 인원은 위 확보 병력에 포함하지 않는다.\n'
    return text


def render_service_pilots(s):
    from decimal import Decimal as D
    nodes={}
    for policy in s.get('military_service_pilots',{}).values():
        if policy.get('status')!='active' or policy['start_quarter']>s['quarter_index']:continue
        for ident in policy['node_ids']:nodes[ident]=policy['rules']
    obligation=service=0
    for ident,rule in nodes.items():
        population=D(s['countries']['조선']['nodes'][ident]['population'])
        obligation+=int(population*D(rule['obligation_ratio']))
        service+=int(population*D(rule['service_ratio']))
    def ratio_label(key):
        values={D(rule[key]) for rule in nodes.values()}
        return ' ('+format((next(iter(values))*100).normalize(),'f')+'%)' if len(values)==1 else ' (지역별 기준 합산)'
    levies={str(rule['annual_levy_per_10000']) for rule in nodes.values()}
    levy='납부 대상 1만 명당 연간 '+next(iter(levies)) if len(levies)==1 else '지역별 적용 정액'
    nationwide=set(nodes)==set(s['countries']['조선']['nodes'])
    rows=[['조선 전체','시행 중' if nationwide else '일부 지역 시행·적용분 합계',format(obligation,',')+'명'+ratio_label('obligation_ratio'),format(service,',')+'명'+ratio_label('service_ratio'),levy,'지역별 M/(M+171.132075…) 적용'] ] if nodes else []
    return '### 군역·군역세 시범 제도\n\n'+markdown_table(['지역','상태','복무 상한','정책상 확보 한도','군역세 기본 정액','민심 협조계수'],rows)+'\n상한은 적용 거점별 계산값을 합산합니다. 신규 징집 없이 제도만 적용하며, 실제 복무 이행분을 공제하고 출신 미상분은 인구 비례로 추계합니다. 기존 군포 1.20 중 적용 지역 인구 비중만 새 군역세로 대체합니다. 평시 군 유지비·전비는 기존 기준을 유지합니다.\n'
