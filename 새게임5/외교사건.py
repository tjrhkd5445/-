"""태도 구간·명시 사실에 따른 외교 사건 후보 검사. 서술·관계·보상을 추론하지 않는다."""
import copy
import hashlib
import json
from decimal import Decimal
from pathlib import Path
import random

ROOT=Path(__file__).resolve().parent
RULE=json.loads((ROOT/'외교사건규칙.json').read_text())
SETTINGS=json.loads((ROOT/'외교설정.json').read_text())
RELATIONS={'traditional','established','unregistered','severed'}
FACTS={'resident_presence','representative_present','legation_present','trade_active','contact','appeared'}


def require(ok,message):
    if not ok:raise ValueError(message)


def signature(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()


def band(value):
    if value is None:return 'unregistered'
    require(not isinstance(value,bool),'태도는 0~100 숫자 필요')
    n=Decimal(str(value));require(n.is_finite() and 0<=n<=100,'태도 범위 오류')
    if n==0:return 'rupture'
    return next(row['id'] for row in RULE['bands'][1:] if n<Decimal(str(row['max']))+1)


def initial_registry(state):
    """초기 정본과 현재 등록 태도만 사용한다. 미확정 사실은 채우지 않는다."""
    return {'version':1,'activated_quarter':state['quarter_index'],'enabled':False,
            'countries':copy.deepcopy(SETTINGS['countries']),'history':[],'active':{}}


def registry(state):
    return state.get('diplomacy_registry') or initial_registry(state)


def validate(state):
    data=state.get('diplomacy_registry')
    if data is None:return
    require(data.get('version')==1 and type(data.get('enabled')) is bool,'외교 등록부 버전/활성 오류')
    require(set(data['countries'])==set(SETTINGS['countries']),'외교 국가 누락/임의 생성 금지')
    for country,profile in data['countries'].items():
        require(profile.get('relation') in RELATIONS or profile.get('relation') is None,'외교 관계 상태 오류')
        for key in FACTS:require(profile.get(key) is None or type(profile[key]) is bool,'외교 사실은 true/false/null 필요')
        require(profile.get('supporting_faction') in state['factions'],'외국 제안 국내 지지 파벌 미등록')
        require(profile.get('representative_id') in state['people'],'외국 대표 미등록')
        for key in ('treaties','cooperations','disputes','crises'):
            rows=profile.get(key);require(rows is None or isinstance(rows,list),'약정·사건 목록은 목록 또는 미확정 필요')
            if rows is not None:
                require(all(isinstance(x,dict) and isinstance(x.get('id'),str) and x['id'] for x in rows),'외교 기록 ID 필요')
                require(len({x['id'] for x in rows})==len(rows),'외교 기록 ID 중복')
                require(all(x.get('status') in ('active','ended') for x in rows),'외교 기록의 현재 유효 상태 필요')
                require(all(x.get('end_quarter') is None or type(x['end_quarter']) is int for x in rows),'외교 기록 만료 분기 오류')
        require(set(profile['capabilities'])==set(SETTINGS['countries'][country]['capabilities']),'지원 능력 항목 누락/임의 생성 금지')
        for value in profile['capabilities'].values():require(value is None or type(value) is bool,'지원 능력은 true/false/null 필요')


def update(state,payload,e):
    """명시된 확정 사실만 등록. 원점수·관계 변경 효과를 우회하지 않는다."""
    def action(s):
        require(isinstance(payload.get('player_text'),str) and payload['player_text'].strip(),'국가 설정 확정의 사용자 원문 필요')
        country=payload['country'];require(country in SETTINGS['countries'],'등록 국가 필요')
        data=s.setdefault('diplomacy_registry',initial_registry(s))
        require(data['enabled'] is False,'활성 후 외교 사실은 사건 결과 경로로 변경해야 함')
        current=data['countries'][country];changes=copy.deepcopy(payload['facts'])
        allowed=FACTS|{'relation','treaties','cooperations','disputes','crises','capabilities'}
        require(bool(changes) and set(changes)<=allowed,'외교 사실 설정 항목 오류')
        before=copy.deepcopy(current);current.update(changes)
        for key in ('treaties','cooperations','disputes','crises'):
            if key in changes:current[key+'_complete']=changes[key] is not None
        data['history'].append({'kind':'profile_confirmation','country':country,'quarter':s['quarter_index'],
                                'before':before,'facts':changes,'player_text':payload['player_text']})
    return e.atomic(state,'confirm-diplomacy-profile:'+payload['country'],action)


def is_free_action(slot):
    return slot.get('diplomacy_selection',{}).get('rule',{}).get('free_action_discussion') is True


def hydrate_free_action(event,slot):
    require(is_free_action(slot) and slot['generation_stage']=='awaiting_diplomatic_action','외교 자유행동 상황 고정 필요')
    out=copy.deepcopy(event)
    fixed={'type':slot['drawn_type'],'field_ids':slot['field_ids'],'reporter_id':slot['reporter_id'],
           'situation':slot['situation'],'situation_hash':slot['situation_hash'],
           'speech':slot['situation']['problem'],'stakeholder_review':slot['situation']['stakeholders'],
           'diplomacy_selection':slot['diplomacy_selection']}
    for key,value in fixed.items():
        require(key not in out or out[key]==value,'외교 자유행동 고정 입력 변경 금지: '+key)
        out[key]=copy.deepcopy(value)
    return out


def runtime_reasons(row):
    """명시 규칙과 실제 연결을 함께 검사한다. confirmed 표식만으로 실행하지 않는다."""
    reasons=[]
    if row.get('resolution_status')!='confirmed':reasons.append('후보 결과 규칙 미확정')
    if row.get('judgment_type') not in ('policy_competition','actual_opposition'):reasons.append('판정 유형 미확정')
    if row.get('choice_attitude_effects')!={}:reasons.append('후보별 태도 효과 실행 연결 미완료')
    effects=row.get('state_effects')
    if row.get('withdrawal_outcome_rule'):
        rule=row['withdrawal_outcome_rule']
        if rule.get('status')!='confirmed' or rule.get('runtime_status')!='connected' or rule.get('reward_profile')!=RULE['withdrawal_reward_profile']['id'] or not isinstance(effects,dict) or set(effects)!={'withdrawal'}:
            reasons.append('철회 결과·성과표 실행 연결 미완료')
    elif row.get('cooperation_lifecycle_rule'):
        lifecycle=RULE['cooperation_lifecycle']
        if row['cooperation_lifecycle_rule']!=lifecycle['id'] or row['id'] not in lifecycle['candidate_ids'] or lifecycle.get('status')!='confirmed' or lifecycle.get('runtime_status')!='connected_actual_adopted_choice_and_successful_completion' or effects!={'cooperation':'published_actual_executed_spec'}:
            reasons.append('협력 실제 집행·완료 실행 연결 미완료')
    elif effects!={}:reasons.append('관계 변경·전쟁 등 전용 실행 연결 미완료')
    return reasons


def activate(state,payload,e):
    def action(s):
        require(isinstance(payload.get('player_text'),str) and payload['player_text'].strip(),'외교 자동 사건 활성화 사용자 원문 필요')
        data=s.setdefault('diplomacy_registry',initial_registry(s))
        require(not data['enabled'],'외교 자동 사건 이미 활성화')
        ready=[c['id'] for c in RULE['candidates'] if not runtime_reasons(c)]
        require(bool(ready),'실행 연결을 마친 외교 후보 없음')
        data['selection_policy']='implemented-candidates-v1'
        data['enabled']=True
        data['history'].append({'kind':'activation','quarter':s['quarter_index'],'player_text':payload['player_text'],'selection_policy':'implemented-candidates-v1','ready_candidates':ready,'excluded_candidates':[c['id'] for c in RULE['candidates'] if runtime_reasons(c)]})
    return e.atomic(state,'activate-diplomacy-events',action)


def fact(profile,path):
    value=profile
    for key in path.split('.'):
        if not isinstance(value,dict) or key not in value:return None
        value=value[key]
    return value


def condition(profile,rule):
    value=fact(profile,rule['path']);op=rule['op']
    if value is None:return False,'미확정: '+rule['path']
    if op=='true':ok=value is True
    elif op=='eq':ok=value==rule['value'] and type(value)==type(rule['value'])
    elif op=='in':ok=value in rule['value']
    elif op=='nonempty':ok=isinstance(value,list) and any(row.get('status')=='active' for row in value)
    elif op=='any_true':ok=isinstance(value,dict) and any(value.get(key) is True for key in rule['value'])
    elif op in ('active_type','no_active_type'):
        if op=='no_active_type' and profile.get(rule['path']+'_complete') is False:return False,'기존 약정 전체 목록 미확정'
        require(isinstance(value,list),'협정 목록 형식 오류')
        exists=any(row.get('type')==rule['value'] and row.get('status')=='active' for row in value)
        ok=exists if op=='active_type' else not exists
    else:raise ValueError('미지원 외교 조건 연산: '+str(op))
    return ok,'' if ok else '조건 불충족: '+rule['path']


def candidates(state,country,core_effect=None, *, event_type=None, modern=False):
    require(country in SETTINGS['countries'],'등록 국가 필요')
    data=registry(state);profile=copy.deepcopy(data['countries'][country]);q=state['quarter_index']
    for key in ('treaties','cooperations','disputes','crises'):
        for entry in profile.get(key) or []:
            if type(entry.get('end_quarter')) is int and entry['end_quarter']<q:entry['status']='ended'
    # 만료 대상과 국내 재난/제3국 쟁점도 명시 등록된 현재 기록만 사용한다.
    treaties=profile.get('treaties')
    profile['renewable_treaties']=None if treaties is None else [t for t in treaties if t.get('status')=='active' and type(t.get('end_quarter')) is int and q<=t['end_quarter']<=q+1]
    profile['joseon_disasters']=state.get('diplomacy_context',{}).get('joseon_disasters')
    profile['third_country_issues']=state.get('diplomacy_context',{}).get('third_country_issues')
    level=band(state['attitudes'].get(country));eligible=[];excluded=[]
    if level=='unregistered':
        return {'country':country,'attitude':None,'band':level,'eligible':[],'excluded':[],
                'blocked_reason':'대조선태도 미등록: 최초 수교·개항·조약은 특별사건으로 처리하고 태도 확정 후 일반 후보 검토'}
    for row in RULE['event_candidates_v2'] if modern else RULE['candidates']:
        if event_type and event_type not in row.get('allowed_types',[row['judgment_type']]):continue
        if level not in row['bands']:continue
        reasons=runtime_reasons(row)
        for check in ({'path':'appeared','op':'true'},{'path':'contact','op':'true'},*row['requires']):
            ok,reason=condition(profile,check)
            if not ok:reasons.append(reason)
        if core_effect and core_effect not in row['core_effects']:reasons.append('핵심 효과와 연결 불가')
        key=country+':'+row['id']
        if key in data['active']:reasons.append('동일 국가·안건 진행 중')
        if reasons:excluded.append({'id':row['id'],'name':row['name'],'reasons':reasons})
        else:eligible.append({'id':row['id'],'name':row['name'],'weight':row['weight'],'resolution_status':row['resolution_status']})
    return {'country':country,'attitude':state['attitudes'].get(country),'band':level,'eligible':eligible,'excluded':excluded}


def preview(state,country=None):
    countries=[country] if country else list(SETTINGS['countries'])
    data=registry(state)
    return {'version':1,'activated':data['enabled'],'source':'현재 등록부' if 'diplomacy_registry' in state else '초기 정본 미리보기·현재 사실 이관 전',
            'countries':[candidates(state,c) for c in countries],
            'pending_candidates':[{'id':c['id'],'name':c['name'],'reasons':runtime_reasons(c)} for c in RULE['candidates'] if runtime_reasons(c)]}


def is_diplomatic(slot):
    field=slot.get('primary_field_id')
    return field in RULE['legacy_diplomatic_field_ids'] or field==104 or str(field) in RULE['new_country_field_ids']


def prepare_slot(state,slot):
    if not is_diplomatic(slot):return
    if registry(state)['enabled']:
        require(slot['kind']=='central','자동 외교 사건은 중앙 최초 분야 전용')
        slot['generation_stage']='awaiting_diplomacy'
    elif slot.get('person_field_version')==2:
        slot['generation_stage']='awaiting_player_decision'
        slot['generation_block']={'reason':'외교 자동편성의 명시 활성화 필요','alternatives':'구현 완료 후보만 쓰는 활성화를 승인받고 고정 추첨을 보존하여 재개'}


def draw(state,payload,e):
    def action(s):
        require(registry(s)['enabled'],'구현 완료 후보의 외교 자동편성 명시 활성화 필요')
        slot=e.dependency('사건생성절차').slot_for(s,payload['slot_id'],e)
        modern=slot.get('choice_opportunity_version')==2
        require((slot['generation_stage'] in ('awaiting_diplomacy','awaiting_situation') and 'diplomacy_selection' not in slot) if modern else (slot['generation_stage']=='awaiting_diplomacy' and slot['kind']=='central' and is_diplomatic(slot)),'상황 작성 전 외교 후보 최초1회 추첨')
        if modern:require(slot.get('core_effect')!='political_influence','정치 영향력은 국내 실제대항 전용')
        require(slot.get('player_hold',{}).get('status')!='pending','사용자 명시 보류는 별도 해제 전 추첨 금지')
        require(set(payload)=={'slot_id'},'상대국·후보 임의 지정/재추첨 금지')
        fixed=None if modern else RULE['new_country_field_ids'].get(str(slot['primary_field_id']))
        if slot.get('core_effect')=='diplomatic_attitude':
            require(fixed is None or fixed==slot['core_target'],'핵심 효과 상대국과 국가별 분야 불일치')
            fixed=slot['core_target']
        effect=None if modern and slot['drawn_type']=='actual_opposition' else slot.get('core_effect')
        pool={c:candidates(s,c,effect,event_type=slot['drawn_type'] if modern else None,modern=modern) for c in ([fixed] if fixed else SETTINGS['countries'])}
        available={c:r for c,r in pool.items() if r['eligible']}
        slot['diplomacy_candidate_review']=copy.deepcopy(pool)
        if not available:
            slot.update(generation_stage='awaiting_player_decision',generation_block={'reason':'실행 연결·태도·명시 조건·핵심 효과를 모두 충족하는 외교 후보 없음','alternatives':'국가별 미확정 사실 또는 후보 결과 규칙을 사용자와 확인'})
            return
        rng=random.Random(f'{s["seed"]}:diplomacy-v1:{s["quarter_index"]}:{slot["id"]}')
        country=rng.choice(list(available));selected=rng.choice(available[country]['eligible'])
        row=next(x for x in (RULE['event_candidates_v2'] if modern else RULE['candidates']) if x['id']==selected['id'])
        snapshot={'country':country,'candidate_id':row['id'],'name':row['name'],'attitude':s['attitudes'].get(country),
                  'band':available[country]['band'],'rule':copy.deepcopy(row),'profile':copy.deepcopy(registry(s)['countries'][country])}
        if row.get('withdrawal_outcome_rule'):snapshot['reward_profile']=copy.deepcopy(RULE['withdrawal_reward_profile'])
        slot['diplomacy_selection']=snapshot;slot['diplomacy_selection_hash']=signature(snapshot)
        require(not runtime_reasons(row),'미구현 외교 후보 추첨 차단')
        if modern:
            require(slot['drawn_type'] in row['allowed_types'],'최초 유형 변경 금지')
            slot['generation_stage']='awaiting_situation'
            slot.pop('concept_review',None)
        else:slot.update(drawn_type=row['judgment_type'],generation_stage='awaiting_situation')
    return e.atomic(state,'draw-diplomatic-event:'+payload['slot_id'],action)


def validate_publication(state,event):
    slot=next((x for x in state['schedule'] if x['id']==event['slot_id']),None)
    if not slot or 'diplomacy_selection' not in slot:
        require(not event.get('diplomacy_selection') and not event.get('withdrawal_transition') and not any(c.get('withdrawal_reward_profile') for c in event.get('choices',[])),'추첨 슬롯 없이 외교 관계·성과표 주입 금지')
        return
    selected=slot['diplomacy_selection']
    require(signature(selected)==slot['diplomacy_selection_hash'],'외교 추첨 결과 변경 금지')
    require(event.get('diplomacy_selection')==selected,'외교 후보·상대국 스냅샷 누락/변경')
    require(not runtime_reasons(selected['rule']) and event['type']==selected['rule']['judgment_type'],'외교 후보 판정·실행 연결 확정 필요')
    if selected['rule'].get('free_action_discussion'):
        require(event.get('free_action_version')==2 and event.get('free_action') is True,'외교 위기 후보는 선택지 없는 자유행동 선공개 필요')
        require([c['number'] for c in event.get('choices',[])]==[1],'논의 후 단일 실행안만 공개')
        require(event.get('opponent',{}).get('country')==selected['country'],'외교 자유행동 상대국 보존')
    require(selected['rule'].get('free_action_discussion') or selected['rule'].get('generation_basis_required') or selected['rule'].get('cooperation_lifecycle_rule') or not any(c['mode']=='project' for c in event['choices']),'장기 외교 후보의 완료·관계 갱신 규칙 확정 전 공개 금지')
    if selected['rule'].get('withdrawal_outcome_rule'):
        prepare_withdrawal(state,event,selected)
    elif selected['rule'].get('cooperation_lifecycle_rule'):
        require(any(c.get('cooperation_spec') for c in event['choices']),'협력 후보의 구체 약정 내용 공개 필요')
        require(all(c.get('cooperation_spec',{}).get('country',selected['country'])==selected['country'] for c in event['choices']),'추첨 협력 상대국 변경 금지')
    else:
        # 지원되지 않는 전쟁·조약 집행을 일반 정책의 성공으로 우회하지 않는다.
        require(selected['rule']['state_effects']=={},'관계·전쟁 전용 결과 경로 확정 및 구현 전 집행 금지')
    require(selected['rule']['choice_attitude_effects']=={},'후보별 태도 효과 연결 확정 전 집행 금지')


def prepare_withdrawal(state,event,selected):
    """공개 전에 관계 변경의 정확한 대상·전후값과 성과표를 고정한다."""
    require(registry(state)['enabled'],'명시 활성화 전 외교 자동 사건 공개 금지')
    require(event['type']=='actual_opposition' and event['opponent'].get('country')==selected['country'],'철회류는 추첨 상대국 실제대항만 허용')
    profile=selected.get('reward_profile')
    require(isinstance(profile,dict) and profile['id']==selected['rule']['withdrawal_outcome_rule']['reward_profile'],'외교 성과표 스냅샷 필요')
    require(selected['candidate_id'] in profile['candidate_ids'] and selected['rule']['withdrawal_outcome_rule']['runtime_status']=='connected','철회류 실행 연결 미완료')
    for choice in event['choices']:
        require(not choice.get('basis',{}).get('attitude_countries'),'새 외교 후보의 태도 판정보정 금지')
        require(choice['mode']=='immediate' and len(choice.get('growth_targets',[]))==1,'철회류 성과는 즉시안·국정 한 분야 필요')
        require(choice['effect_review']['primary']=='growth' and not choice['effect_review'].get('secondary'),'철회류 성장 성과에 다른 보상 중복 금지')
        require(all(v=='choice' for v in choice['execution_by_grade'].values()),'철회류 6등급 성과 집행 누락 금지')
        require(all(not effects for effects in choice['effects_by_grade'].values()),'철회류 성장·태도·경험 중복 직접효과 금지')
        require('withdrawal_reward_profile' not in choice or choice['withdrawal_reward_profile']==profile,'외교 고정 성과표 변경 금지')
        choice['withdrawal_reward_profile']=copy.deepcopy(profile)
    country=selected['country'];current=registry(state)['countries'][country]
    operation=selected['rule']['state_effects']['withdrawal'];field=operation['field']
    if field=='cooperations':
        ident=event.get('withdrawal_cooperation_id');require(isinstance(ident,str) and ident,'철회 대상 협력 ID 사전 지정 필요')
        item=next((x for x in current.get('cooperations') or [] if x['id']==ident),None)
        require(item is not None and item.get('status')=='active' and (item.get('end_quarter') is None or item['end_quarter']>=state['quarter_index']),'현재 유효한 철회 대상 협력 필요')
        before=item['status']
    else:
        ident=None;before=current.get(field)
        require(before in ('traditional','established') if field=='relation' else before is True,'철회할 현재 관계 사실 확인 필요')
    transition={'country':country,'candidate_id':selected['candidate_id'],'field':field,'before':before,'after':operation['after'],'cooperation_id':ident}
    require('withdrawal_transition' not in event or event['withdrawal_transition']==transition,'공개 관계 변경 대상/전후값 변경 금지')
    event['withdrawal_transition']=transition


def apply_withdrawal(state,event,record):
    transition=event.get('withdrawal_transition')
    if not transition:return
    current=state['diplomacy_registry']['countries'][transition['country']]
    if transition['field']=='cooperations':
        item=next((x for x in current.get('cooperations') or [] if x['id']==transition['cooperation_id']),None)
        require(item is not None and item.get('status')==transition['before'],'철회 대상 협력의 현재 상태 변경·재검수 필요')
    else:
        require(current.get(transition['field'])==transition['before'],'현재 외교 관계가 공개 조건과 다름·재검수 필요')
    if record['grade'] in ('성공','대성공','초성공'):
        record['changes'].append({'label':'외교 통보 집행 저지','country':transition['country'],'candidate_id':transition['candidate_id']})
        return
    if transition['field']=='cooperations':item['status']=transition['after']
    else:current[transition['field']]=transition['after']
    record['changes'].append({'label':'외교 통보 집행',**copy.deepcopy(transition)})


def on_publish(state,event):
    selected=event.get('diplomacy_selection')
    if not selected:return
    data=state['diplomacy_registry'];key=selected['country']+':'+selected['candidate_id']
    require(key not in data['active'],'동일 국가·외교 안건 중복 공개 금지')
    data['active'][key]={'event_id':event['id'],'quarter':state['quarter_index']}


def on_resolution(state,event,record):
    selected=event.get('diplomacy_selection')
    if not selected:return
    # 장기 협력의 완료·파기는 별도 결과 규칙이 필요하므로 미확정 경로를 우회하지 않는다.
    require(selected['rule'].get('free_action_discussion') or selected['rule'].get('generation_basis_required') or selected['rule'].get('cooperation_lifecycle_rule') or not any(c['mode']=='project' for c in event['choices']),'장기 외교 후보의 완료·관계 갱신 규칙 확정 전 판정 금지')
    data=state['diplomacy_registry'];key=selected['country']+':'+selected['candidate_id']
    require(data['active'].get(key,{}).get('event_id')==event['id'],'외교 안건 등록 불일치')
    if selected['rule'].get('free_action_discussion'):
        record['diplomatic_result_implementation']={'status':'pending','policy':'after_judgment_without_reroll','country':selected['country'],'candidate_id':selected['candidate_id']}
    apply_withdrawal(state,event,record)
    del data['active'][key]
    data['history'].append({'kind':'outcome','country':selected['country'],'candidate_id':selected['candidate_id'],
                            'event_id':event['id'],'quarter':state['quarter_index'],'grade':record['grade']})
