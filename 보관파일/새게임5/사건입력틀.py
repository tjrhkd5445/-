"""읽기 전용 사건 작성 초안. 추첨·공개·판정은 기존 명령만 수행한다."""
import copy

VERSION=1


def missing(value,path='payload'):
    if value is None or isinstance(value,str) and not value.strip():return [path]
    if isinstance(value,dict):return [p for k,v in value.items() for p in missing(v,path+'.'+str(k))]
    if isinstance(value,list):return [p for i,v in enumerate(value) for p in missing(v,f'{path}[{i}]')]
    return []


def build(state,slot_id,e):
    slot=e.dependency('사건생성절차').slot_for(state,slot_id,e)
    e.require(slot.get('person_field_version')==2,'입력틀은 신규43분야 일반 슬롯 지원·기존/지정 사건은 기존 입력 사용')
    if e.dependency('외교사건').is_free_action(slot) and slot['generation_stage']=='awaiting_diplomatic_action':
        payload=e.dependency('외교사건').hydrate_free_action(
            {'id':slot_id+'-event','slot_id':slot_id,'title':None,'type_reason':None,'choices':[],
             'opponent':{'country':slot['diplomacy_selection']['country'],'name':None,'action':None,
                         'failure_effect':None,'bonus_text':None,
                         'basis':{'country':slot['diplomacy_selection']['country'],'fields':[None,None]}}},slot)
        return {'draft_version':VERSION,'command':'prepare-free-action',
                'context':{'notice':'상황만 공개·선택지 없음·실행안 논의 후 단일1번 판정·실제 결과 처리는 판정 뒤 구현하며 재판정 금지'},
                'payload':payload,'missing':missing(payload)}
    if e.dependency('정치사건').is_political(slot) and slot['generation_stage']=='awaiting_political_action':
        payload={'id':slot_id+'-event','slot_id':slot_id,'title':None,'type_reason':None,
                 'political_issue':{k:None for k in ('id','title','basis','participants','demands','conflict','current_action','resolution_condition','visibility','execution_basis','status')}}
        if slot.get('diplomacy_selection'):payload['diplomacy_selection']=copy.deepcopy(slot['diplomacy_selection'])
        if slot['drawn_type']=='actual_opposition':
            payload['political_alignment_review']={'version':1,'initiator':{k:None for k in ('name','interest','position','action')},'opponent_interest':None,'conflict':None,'affiliation_faction':None,'affiliation_basis':None,'transfer_faction':None,'faction_interest':None,'transfer_basis':None}
        if e.dependency('사건반복검수').linkage_required(slot):
            context['approved_field_linkage']=copy.deepcopy(slot['concept_review'])
            for choice in payload['choices']:
                choice['field_linkage_review']=dict(number=choice['number'],field_id=choice['component_spec']['field_id'],field_action=None,problem_resolution=None,direct_effect=None,concept_review_hash=e.dependency('사건반복검수').digest(slot['concept_review']),action_text=None,speech_text=None)
        if slot['drawn_type']=='actual_opposition':
            payload['opponent']={k:None for k in ('name','action','failure_effect','faction','faction_basis_reason','bonus_text')}
            payload['opponent'].update(basis={'country':'조선','fields':[None,None]},capacity_field_ids=[],requirement={'difficulty':None,'reason':None})
        return {'draft_version':VERSION,'command':'prepare-free-action','context':{'politics':copy.deepcopy(slot['political_context']),
                'notice':'정치 쟁점은 내부 기록·공개 대사는 고정 상황만 사용·실행안/효과는 역할극 후 확정',
                'opponent_selection':'opponent.actor_ref에 고정 이해관계자의 actor를 지정하면 이름·행동을 자동 조립한다.'},'payload':payload,'missing':missing(payload)}
    stage=slot['generation_stage']
    e.require(stage in ('awaiting_situation','awaiting_responses'),'핵심효과 추첨 후 상황 또는 추가분야 추출 후 대응안 작성 단계 필요')
    context={k:copy.deepcopy(slot[k]) for k in ('id','kind','node_id','core_effect','core_target','primary_field_id','reporter_id','drawn_type')}
    if slot.get('political_category'):
        context['political_category']=slot['political_category']
    if e.dependency('정치사건').is_political(slot):
        context['politics']=copy.deepcopy(slot['political_context'])
        context['notice']='추첨 유형을 유지해 정치 상황 생성·기존 쟁점이 없으면 새 쟁점 생성·상황 고정 뒤 선택지 없는 자유행동 공개'
    context['bonus_notice']='작성 시점 참고값·실제 판정은 기존 등록/판정 규칙으로 계산'
    if stage=='awaiting_situation' and slot.get('concept_review_required')==1 and not slot.get('concept_review'):
        view=e.dependency('사건반복검수').context(state)
        payload={'slot_id':slot_id,'reference_hash':view['reference_hash'],'comparison_hash':view['comparison_hash'],
                 'concept':{k:None for k in ('actor','issue','obstruction','resolution')},'repeated_ids':[],'distinct_reason':None}
        if e.dependency('사건반복검수').linkage_required(slot):
            payload['field_linkage_reviews']=[dict(number=n,field_id=fid,field_action=None,problem_resolution=None,direct_effect=None) for n,fid in enumerate(slot['field_ids'],1)]
            context['field_definitions']=[copy.deepcopy(e.dependency('인물분야').FIELDS[fid]) for fid in slot['field_ids']]
        if slot.get('difficulty_review_version')==1:
            payload['challenge_review']={k:None for k in e.dependency('사건반복검수').CHALLENGE_KEYS}
        return {'draft_version':VERSION,'command':'review-event-concept','context':dict(context,generation_context=view),
                'payload':payload,'missing':missing(payload)}
    if stage=='awaiting_situation':
        payload={'slot_id':slot_id,'reporter_id':slot['reporter_id'],'situation':{k:None for k in ('problem','context_basis','fact_status','stakes')}}
        payload['situation']['stakeholders']=[{k:None for k in ('actor','interest','demand','action')}]
        command='freeze-situation'
    else:
        payload={'id':slot_id+'-event','slot_id':slot_id,'title':None,'difficulty':None,'type_reason':None,
                 'result_speech':{g:None for g in e.GRADES},'choices':[]}
        for k,v in {'type':slot['drawn_type'],'field_ids':slot['field_ids'],'reporter_id':slot['reporter_id'],
                    'situation':slot['situation'],'situation_hash':slot['situation_hash'],
                    'speech':slot['situation']['problem'],'stakeholder_review':slot['situation']['stakeholders']}.items():payload[k]=copy.deepcopy(v)
        context['choices']=[]
        registry=e.dependency('인물분야')
        for n,fid in enumerate(slot['field_ids'],1):
            field=registry.FIELDS[fid];pid=field['person_id']
            context['choices'].append({'number':n,'field_id':fid,'field_name':field['name'],'person':copy.deepcopy(e.person(state,pid)),
                'faction':registry.proposer_faction(state,pid),'capacity':copy.deepcopy(registry.capacity(state,'조선',fid)),
                **({} if slot.get('choice_opportunity_version')==2 else {'growth_recommendations':field['growth_recommendations'],'effect_types':field['effect_types']})})
            review={'primary':slot['core_effect'] if n==1 else None,'direct_result':None,'reason':None,'nonduplication':None}
            if n==1 and slot['core_effect']!='growth':review['country' if slot['core_effect']=='diplomatic_attitude' else 'target']=slot['core_target']
            assigned=slot.get('response_growth_targets',[])[n-2] if n>1 and slot.get('response_growth_targets') else None
            if assigned:review['primary']='growth'
            foreign_exception=slot.get('choice_opportunity_version')==2 and slot['drawn_type']=='actual_opposition' and bool(slot.get('diplomacy_selection'))
            if foreign_exception:review={'primary':None,'direct_result':None,'reason':None,'nonduplication':None};assigned=None
            if slot.get('choice_opportunities') and not foreign_exception:
                opportunity=slot['choice_opportunities'][n-1]
                review['primary']=opportunity['effect']
                assigned=opportunity['target'] if opportunity['effect']=='growth' else None
                if opportunity['effect']!='growth':
                    review['country' if opportunity['effect']=='diplomatic_attitude' else 'target']=opportunity['target']
            payload['choices'].append({'number':n,'proposer_id':pid,'policy_id':payload['id']+'-'+str(n),
                'title':None,'speech':None,'expected_effect':None,'response':{k:None for k in ('action','burden','observable_result')},
                'mode':None,'cash_cost':None,'reward_kind':None,'extra_burden':None,'burden_reason':None,
                'basis':{'country':'조선','fields':[None,None],'attitude_countries':[],'modifier_reviews':[]},
                'effect_review':review,'growth_targets':([{'country':'조선','reason':None,'scope':'node' if assigned in e.dependency('사건생성절차').OPPORTUNITY['local_scores'] else 'central','node_id':slot['node_id'] if slot['kind']=='regional' else None,'score':assigned}] if assigned else []),
                'effects_by_grade':{g:[] for g in e.GRADES},
                'execution_by_grade':{g:'choice' if slot['drawn_type']=='actual_opposition' or n==1 or g not in e.GRADES[:3] else 'winner' for g in e.GRADES},
                'component_spec':{'field_id':fid,'success_name':None,'failure_name':None}})
        if e.dependency('사건반복검수').linkage_required(slot):
            context['approved_field_linkage']=copy.deepcopy(slot['concept_review'])
            for choice in payload['choices']:
                choice['field_linkage_review']=dict(number=choice['number'],field_id=choice['component_spec']['field_id'],field_action=None,problem_resolution=None,direct_effect=None,concept_review_hash=e.dependency('사건반복검수').digest(slot['concept_review']),action_text=None,speech_text=None)
        if slot['drawn_type']=='actual_opposition':
            payload['opponent']={k:None for k in ('name','action','failure_effect','faction','faction_basis_reason')}
            payload['opponent']['basis']={'country':'조선','fields':[None,None],'attitude_countries':[],'modifier_reviews':[]}
            payload['opponent']['capacity_field_ids']=[]
            if slot.get('opponent_faction'):payload['opponent']['faction']=slot['opponent_faction']
            if slot.get('diplomacy_selection'):
                payload['opponent']['country']=slot['diplomacy_selection']['country']
                for choice,action in zip(payload['choices'],('강경','협상','회피')):choice['foreign_action']=action
        if e.dependency('상대판정').active(state):
            payload.pop('difficulty', None)  # 신규 판정은 선택지별 requirement 사용
            context['relative_rule_version']=e.dependency('상대판정').publication_rule()['version']
            if slot['drawn_type']=='actual_opposition':
                payload['opponent']['requirement']={key:None for key in ('difficulty','reason')}
            for choice in payload['choices']:
                choice['requirement']={key:None for key in ('difficulty','reason')}
        if slot.get('difficulty_review_version')==1:
            context['challenge_review']=copy.deepcopy(slot['concept_review'].get('challenge_review'))
            context['difficulty_notice']='실제 장애와 필요한 변화로 판정. 인접 단계와 비교하고 자국 역량·국정·왕권 제외. 장기는 project_spec에도 완료 difficulty_review 필요. 상대 요구 수준도 개별 검토.'
            for owner in payload['choices']+([payload['opponent']] if payload.get('opponent') else []):
                owner['difficulty_review']=e.dependency('사건반복검수').difficulty_review_template(owner.get('requirement'))
        for choice in payload['choices']:
            if choice['effect_review']['primary']=='population_inflow':
                choice['population_settlement']={'node_ids':[slot['node_id']] if slot['kind']=='regional' else list(state['countries']['조선']['nodes'])}
        if slot.get('core_effect')=='political_influence' and slot['drawn_type']=='actual_opposition':
            payload['political_alignment_review']={'version':1,'initiator':{k:None for k in ('name','interest','position','action')},'opponent_interest':None,'conflict':None,'affiliation_faction':slot.get('opponent_faction'),'affiliation_basis':None,'transfer_faction':slot.get('opponent_faction'),'faction_interest':None,'transfer_basis':None}
        context['design_review']={'command':'check-event-design','input':'같은 payload를 사용한다. 대사·제목·등급별 효과표는 아직 비워도 된다.',
            'order':'행동·효과·대상·비용·사업 유형 설계 → 설계 검수 → 대사·성과표 작성 → check-event-draft → publish',
            'notice':'설계 통과는 최종 공개 검수를 대체하지 않는다. 실패한 경로만 수정하고 고정 상황·추첨은 보존한다.'}
        command='publish'
    if payload.get('opponent') is not None:
        context['opponent_selection'] = '고정 이해관계자의 actor를 opponent.actor_ref로 지정하면 이름·행동을 자동 조립한다. 명시한 불일치는 거부한다.'
    return {'draft_version':VERSION,'command':command,'context':context,'payload':payload,
            'missing':missing(payload)}


def unwrap(state,draft,command,e):
    if 'draft_version' not in draft:return draft
    e.require(draft['draft_version']==VERSION and draft['command']==command,'입력틀 버전/단계 불일치')
    if 'generation_context_ref' in draft.get('context',{}):
        e.dependency('사건반복검수').validate_context_ref(state,draft['context']['generation_context_ref'],e)
    payload=copy.deepcopy(draft['payload']);current=build(state,payload['slot_id'],e)
    e.require(current['command']==command,'슬롯 작성 단계 변경·입력틀 다시 생성 필요')
    # null은 작성란, 나머지 고정 자동값은 현재 원장과 대조한다.
    def check(template,value,path):
        if template is None:return
        if isinstance(template,dict):
            e.require(isinstance(value,dict) and set(template)<=set(value),'입력 항목 누락: '+path)
            for k,v in template.items():check(v,value[k],path+'.'+k)
        elif isinstance(template,list):
            if not template:return
            e.require(isinstance(value,list) and (len(value)>=1 if path=='payload.situation.stakeholders' and command=='freeze-situation' else len(template)==len(value)),'입력 목록 변경: '+path)
            for i,v in enumerate(template):check(v,value[i],path+f'[{i}]')
        else:e.require(template==value,'자동 입력 변경 금지: '+path)
    check(current['payload'],payload,'payload')
    if command=='publish':payload=e.dependency('표준성과표').expand(payload,e,state)
    gaps=missing(payload)
    e.require(not gaps,'미작성 항목: '+', '.join(gaps))
    return payload
