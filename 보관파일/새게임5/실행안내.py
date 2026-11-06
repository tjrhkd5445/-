"""현재 단계의 입력 안내와 사전검사. 추첨·판정·저장은 하지 않는다."""
import copy


DRAFT_STAGES={'awaiting_situation','awaiting_responses','awaiting_political_action','awaiting_diplomatic_action'}


def issue(path,message,next_action,**extra):
    return dict(path=path,message=message,next_action=next_action,**extra)


def effect_template(slot,e):
    generation=e.dependency('사건생성절차')
    if slot.get('choice_opportunity_version')==2:
        weights=e.dependency('공통사건생성').weights_for(slot,generation.OPPORTUNITY)
    else:
        weights=generation.OPPORTUNITY['weights']
    # 가능 여부·근거·대상은 진행자가 작성한다. 키와 가중치만 현행 정본에서 제공한다.
    return dict(command='draw-core-opportunity',weights=copy.deepcopy(weights),
                input=dict(slot_id=None,reviews={key:dict(eligible=None,reason=None,
                    **({} if key=='growth' else {'target':None})) for key in weights}),
                notice='null 판단란을 작성한다. 효과 키를 바꾸거나 새 추첨을 자동 실행하지 않는다.')


def next_steps(state,e):
    actions=[];templates={}
    if state['phase']!='open':
        actions.append(dict(stage='prepare',command='begin',input=None,
                            reason='사용자가 턴 시작을 지시한 경우에만 분기를 개시한다.'))
        candidates=e.history_candidates(state)
        templates['history_review']=dict(command='plan',input=[dict(history_id=row['id'],eligible=None,reason=None) for row in candidates])
        actions.append(dict(stage='prepare',command='plan',after='begin',template_ref='history_review',
                            reason='역사 후보 검토를 먼저 작성하고 begin 다음 단계로 요청한다.'))
    elif not state['schedule']:
        candidates=e.history_candidates(state)
        templates['history_review']=dict(command='plan',input=[dict(history_id=row['id'],eligible=None,reason=None) for row in candidates])
        actions.append(dict(stage='prepare',command='plan',template_ref='history_review',
                            reason='역사 후보 전부의 적용 여부와 근거를 검토한 뒤 편성한다.'))
    else:
        published={row['slot_id'] for row in state.get('events',{}).values() if row.get('quarter')==state['quarter_index']}
        drafts={row['slot_id'] for row in state.get('event_drafts',[]) if row.get('quarter')==state['quarter_index']}
        for slot in state['schedule']:
            sid=slot['id'];status=slot.get('generation_stage')
            if sid in published:continue
            if sid in drafts:
                actions.append(dict(slot_id=sid,stage=None,command=None,reason='자유행동 논의·사용자 결정 대기. 자동 판정하지 않는다.'));continue
            command=None;stage=None;body=dict(slot_id=sid)
            if status=='awaiting_opportunity':
                template=effect_template(slot,e);ref='core_effect_'+e.digest(template)[:12];templates[ref]=template
                actions.append(dict(slot_id=sid,stage='prepare',command='draw-core-opportunity',
                                    input=body,template_ref=ref,reason='현행 효과 키의 검토란을 작성해 최초 추첨한다.'));continue
            if status=='awaiting_diplomacy':command='draw-diplomatic-event';stage='prepare'
            elif status=='awaiting_situation':
                command='review-event-concept' if slot.get('concept_review_required')==1 and not slot.get('concept_review') else 'freeze-situation';stage='concept'
            elif status=='awaiting_responses':command='publish';stage='publish'
            elif status in ('awaiting_political_action','awaiting_diplomatic_action') or slot.get('free_action'):
                command='prepare-free-action';stage='publish'
            elif status=='situation_fixed':command='draw-response-fields';stage='concept'
            actions.append(dict(slot_id=sid,stage=stage,command=command,input=body,
                                reason='반환된 입력틀을 작성한다.' if command else '보류 사유 또는 전용 사건의 선행조건을 확인한다.'))
    return dict(next_actions=actions,input_templates=templates,
                request_template=dict(id=None,expected_revision=state['revision'],steps=[]))


def drafts_for(state,ids,e):
    drafts=[];deferred=[];errors=[]
    for index,sid in enumerate(ids):
        slot=next((row for row in state['schedule'] if row['id']==sid),None)
        if slot is None:
            errors.append(issue(f'draft_slots[{index}]','현재 편성에 없는 슬롯ID','next_actions의 slot_id를 사용한다.'));continue
        published=any(row['slot_id']==sid and row.get('quarter')==state['quarter_index'] for row in state.get('events',{}).values())
        waiting=any(row['slot_id']==sid and row.get('quarter')==state['quarter_index'] for row in state.get('event_drafts',[]))
        if published or waiting or slot.get('person_field_version')!=2 or slot.get('generation_stage') not in DRAFT_STAGES:
            deferred.append(dict(slot_id=sid,generation_stage=slot.get('generation_stage'),
                                 reason='현재 단계에는 작성 입력틀이 없다. next_actions의 선행 작업을 따른다.'));continue
        drafts.append(e.dependency('사건입력틀').build(state,sid,e))
    return drafts,deferred,errors


def difficulty_issues(owner,path):
    errors=[];review=owner.get('difficulty_review')
    if not isinstance(review,dict):
        return [issue(path+'.difficulty_review','상대 난이도 검토 누락',
            'actual_obstacle·required_change·adjacent_comparison·self_strength_excluded를 작성한다.',
            template=dict(requirement=copy.deepcopy(owner.get('requirement')),actual_obstacle=None,
                          required_change=None,adjacent_comparison=None,self_strength_excluded=None,
                          situation_hash=None,action_text=None))]
    for key in ('actual_obstacle','required_change','adjacent_comparison'):
        if not isinstance(review.get(key),str) or not review[key].strip():
            errors.append(issue(path+'.difficulty_review.'+key,'난이도 판단 근거 누락','해당 근거를 작성한다.'))
    if review.get('self_strength_excluded') is not True:
        errors.append(issue(path+'.difficulty_review.self_strength_excluded','자국 수행력 배제 검토 필요','자국 역량·국정·왕권을 난이도 근거에서 제외했는지 판단한다.'))
    return errors


def concept_issues(state,request):
    errors=[]
    for index,raw in enumerate(request.get('items',[])):
        if not isinstance(raw,dict):continue
        slot=next((s for s in state['schedule'] if s['id']==raw.get('slot_id')),None)
        design=raw.get('design',{})
        if slot and slot.get('difficulty_review_version')==1 and isinstance(design,dict) and isinstance(design.get('opponent'),dict):
            errors.extend(difficulty_issues(design['opponent'],f'items[{index}].design.opponent'))
    return errors


def step_issues(state,step,path,e):
    errors=[];body=step.get('input');command=step.get('command')
    if command=='plan':
        candidates=e.history_candidates(state);ids=[row['id'] for row in candidates]
        reviews=body if isinstance(body,list) else []
        supplied=[row.get('history_id') for row in reviews if isinstance(row,dict)]
        missing=[ident for ident in ids if ident not in supplied]
        if not isinstance(body,list) or missing or len(supplied)!=len(set(supplied)) or set(supplied)!=set(ids):
            errors.append(issue(path+'.input','해당 분기 역사 후보 검토 누락/중복',
                'history_candidates를 검토해 후보별 eligible·reason을 작성한 뒤 plan을 요청한다.',
                history_candidates=candidates,template=[dict(history_id=ident,eligible=None,reason=None) for ident in ids]))
        for index,row in enumerate(reviews):
            if not isinstance(row,dict) or type(row.get('eligible')) is not bool or not isinstance(row.get('reason'),str) or not row['reason'].strip():
                errors.append(issue(f'{path}.input[{index}]','역사 조건 판정/근거 필요','eligible은 bool, reason은 검토 근거로 작성한다.'))
    if command=='draw-core-opportunity' and isinstance(body,dict):
        slot=next((s for s in state['schedule'] if s['id']==body.get('slot_id')),None)
        if slot:
            template=effect_template(slot,e);expected=set(template['weights']);actual=set(body.get('reviews',{}))
            if expected!=actual:
                errors.append(issue(path+'.input.reviews','공통 효과 후보 키 불일치',
                    '현행 입력틀의 키로 수정한다. 기존 요청ID의 내용을 바꾸지 말고 새 ID를 사용한다.',
                    missing_keys=sorted(expected-actual),unexpected_keys=sorted(actual-expected),template=template['input']))
    return errors


def publication_issues(state, body, path, e):
    """Collect independent structural errors before any publication is applied."""
    errors=[]
    if not isinstance(body,dict):
        return [issue(path,'공개 입력 객체 필요','현재 입력틀을 사용한다.')]
    slot=next((s for s in state['schedule'] if s['id']==body.get('slot_id')),None)
    if slot is None:return errors
    def add(key,message):errors.append(issue(path+'.'+key,message,'고정 상황과 현재 입력틀에 맞춰 보완한다.'))
    if not isinstance(body.get('type_reason'),str) or not body['type_reason'].strip():add('type_reason','유형 판단 근거 필요')
    if not e.dependency('상대판정').active(state) and body.get('difficulty') not in e.POLICY['judgment']['difficulty']:
        add('difficulty','사건 난이도 누락')
    opponent=body.get('opponent')
    if slot.get('drawn_type')=='actual_opposition':
        if not isinstance(opponent,dict):add('opponent','실제 상대 지정 필요')
        else:
            actors=slot.get('situation',{}).get('stakeholders',[])
            actor=next((a for a in actors if a['actor']==opponent.get('name')),None)
            if actor is None:add('opponent.name','고정 이해관계자 중 상대 지정 필요')
            elif opponent.get('action')!=actor['action']:add('opponent.action','고정 상대 행동 변경 금지')
            for key in ('failure_effect',):
                if not isinstance(opponent.get(key),str) or not opponent[key].strip():add('opponent.'+key,'상대 실패 효과 필요')
    owners=[(c,f'choices[{i}]') for i,c in enumerate(body.get('choices',[]))]
    if isinstance(opponent,dict):owners.append((opponent,'opponent'))
    for owner,key in owners:
        requirement=owner.get('requirement')
        if e.dependency('상대판정').active(state):
            try:e.dependency('통합판정').level(requirement if isinstance(requirement,dict) else {})
            except (ValueError,KeyError,TypeError) as exc:add(key+'.requirement',str(exc))
        if slot.get('difficulty_review_version')==1 and body.get('choices'):
            errors.extend(difficulty_issues(owner,path+'.'+key))
            review=owner.get('difficulty_review',{})
            if isinstance(review,dict) and review.get('requirement')!=requirement:add(key+'.difficulty_review.requirement','요구 수준 변경 후 난이도 재검토 필요')
    return errors
