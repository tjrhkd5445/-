"""모델에 전달하는 조회 출력. 원장·사건 원문/감사 이력은 반환하지 않는다."""


def pick(record,keys):return {key:record[key] for key in keys if key in record}


def changes_view(changes):
    keys=('label','name','before','after','annual_pp','start','end','reward_die','project_id','paid','duration','due','from','to','amount','faction_before','faction_after','modifier','field_name')
    return [pick(change,keys) for change in changes]


def context(state):
    q=state['quarter_index']
    return dict(pick(state,('revision','phase','cash','royal_used')),year=1836+q//4,quarter=q%4+1)


def bonus_view(state,bonus,country='조선'):
    if bonus is None:return None
    parts=dict(bonus['parts']);automatic=set(bonus.get('automatic_modifier_ids',[]))
    keys=[key for key in parts if any(key.endswith(' ['+ident+']') for ident in automatic)]
    if keys:
        fid=bonus['source_field_id'];name=(state['field_capacities'][country].get(str(fid)) or state['legacy_field_capacities'][country][str(fid)])['name']+' 역량'
        total=sum(parts.pop(key) for key in keys);parts[name]=parts.get(name,0)+total
    return dict(parts=parts,total=bonus['total'],excluded=bonus.get('excluded',[]))


def plan_view(state):
    nodes=list(state['countries']['조선']['nodes'].values())
    return dict(context(state),growth_target_allocations=state.get('growth_target_allocations',{}),aviation_introduced=state['aviation_introduced'],
        next_regional_nodes=[nodes[(state['rotation']+i)%len(nodes)]['name'] for i in range(2)],
        schedule=[dict(pick(r,('id','kind','node_id','field_ids','history_id','requested_title','generation_version','primary_field_id','drawn_type','generation_stage','political_event_version','political_coordination_version','political_category','situation','situation_hash','reporter_id','generation_block','core_effect','core_target','opportunity_weights','opportunity_review','response_allocation_version','response_growth_targets','response_allocation_audit','growth_target_selection','choice_opportunity_version','choice_opportunities','opponent_faction','choice_factions','diplomacy_review_available','generation_hold_report_required')),**({'diplomacy_selection':pick(r['diplomacy_selection'],('country','candidate_id','name','attitude','band'))} if 'diplomacy_selection' in r else {})) for r in state['schedule']],
        events=[pick(e,('id','title','type','status')) for e in state['events'].values()],
        projects=[dict(pick(p,('id','title','status','due','auto_complete_quarter','auto_start_quarter','duration','reserved_cash','completion_dc')),project_type=p['choice']['project_spec'].get('project_type')) for p in state['projects'].values() if p['status'] in ('active','delayed','awaiting_start')],
        followups=[pick(r,('id','kind','title','due','status','summary','source_event','source_action')) for r in state.get('followups',[]) if r.get('status')=='pending'],
        commitments=[pick(r,('id','title','status','summary','due','source_event')) for r in state.get('active_commitments',[])],
        special_requests=[pick(r,('id','quarter','node_id','title','status','field_ids')) for r in state.get('special_events',[]) if r['status'] in ('queued','scheduled')],
        investigations=[pick(r,('unit_id','name','status','head_id','local_investigator_id')) for r in state.get('investigation_units',{}).values() if r.get('status')=='active'])


def choice_view(state,event,choice):
    person=state['people'][choice['proposer_id']]
    rows=[pick(r,('grade','cash','duration','execution','growth','direct','start_direct')) for r in choice.get('disclosure',{}).get('rows',[])]
    out=dict(pick(choice,('number','title','mode','cash_cost','expected_effect_short','effect_review','effect_selection_version')),
        proposer=pick(person,('id','name','office','faction')),field_id=choice['component_spec']['field_id'],
        national_fields=choice['basis']['fields'],bonus=bonus_view(state,event['bonuses'][str(choice['number'])]),outcomes=rows)
    if choice.get('growth_distribution'):out['growth_distribution']=choice['growth_distribution']
    if choice['mode']=='project':out['completion']=pick(choice['project_spec'],('project_type','cash','duration','completion_dc','completion_field_ids','completion_requirement','completion_level'))
    if event['type']=='project_start':
        out.pop('national_fields',None)
        out['funding']=pick(choice['project_spec'].get('funding',{}),('state_cash_share','private_cash_share'))
    if event.get('relative_rule'):out.update(relative_forecast=choice['relative_forecast'],requirement=choice['requirement'])
    return out


def event_view(state,event_id,choice_number=None):
    if not event_id:raise ValueError('inspect-event에는 --event 필요')
    event=state['events'].get(event_id) or next((d for d in state.get('event_drafts',[]) if d['id']==event_id and d['status'] in ('awaiting_start_modifiers','awaiting_capacity_requests')),None)
    if event is None:
        draft=next((d for d in state.get('event_drafts',[]) if d['id']==event_id and d['status']=='awaiting_player_free_action'),None)
        if draft is None:raise ValueError('현재 사건 없음·과거는 연도/분기/사건ID를 지정해 조회')
        if choice_number is not None:raise ValueError('자유행동 실행안 미확정·선택지 없음')
        return dict(context(state),event=pick(draft,('id','title','speech','type','status','field_ids','political_issue_id','political_alignment_review')),choices=[],
                    opponent=pick(draft.get('opponent',{}),('name','action','failure_effect','faction','bonus_text','relative_power')))
    if choice_number is not None and choice_number not in [c['number'] for c in event['choices']]:raise ValueError('선택 번호 오류')
    selected=[c for c in event['choices'] if choice_number is None or c['number']==choice_number]
    out=dict(context(state),event=pick(event,('id','title','type','status','difficulty','field_ids','type_reason','start_dc','agreed_project')),choices=[choice_view(state,event,c) for c in selected])
    if event.get('political_alignment_review'):out['political_alignment_review']=event['political_alignment_review']
    if event_id in state.get('roleplay_dc_reviews',{}):out['roleplay_dc_review']=state['roleplay_dc_reviews'][event_id]
    if 'stakeholder_review' in event:
        out['stakeholder_review']=[pick(r,('actor','interest','demand','action')) for r in event['stakeholder_review']]
    if choice_number is not None:
        out['alternatives']=[dict(pick(c,('number','title','mode','cash_cost')),bonus=bonus_view(state,event['bonuses'][str(c['number'])])) for c in event['choices'] if c['number']!=choice_number]
    if event['type']=='actual_opposition':
        out['opponent']=dict(pick(event['opponent'],('name','faction','action','failure_effect')),bonus=bonus_view(state,event['opponent_bonus'],event['opponent'].get('country') or '조선'))
    return out


def result_record(state,record):
    out=pick(record,('id','title','kind','quarter','choice','adopted','grade','player_die','player_bonus','player_final','adjustment','opponent','opponents','opponent_name','margin','cash_before','cash_after','die','final','dc','status','condition_met','auto_start_quarter','total_project_cost','duration','automatic','project_id','project_type','auto_complete_quarter'))
    if record.get('relative_result'):out['relative_result']=record['relative_result']
    out['changes']=changes_view(record.get('changes',[]))
    out['deferred']=[pick(r,('kind','reason')) for r in record.get('deferred',[])]
    for key in ('bonuses','opponent_bonuses','bonus'):
        if key in record:out[key]=bonus_view(state,record[key])
    if record.get('adjudication_override'):
        out['user_override']=pick(record['adjudication_override'],('reason','previous_grade','previous_adopted','dice_preserved'))
    return out


def result_view(state,event_id):
    if not event_id:raise ValueError('inspect-result에는 --event 필요')
    record=next((r for r in state['results'] if r['id']==event_id),None)
    if record is None:raise ValueError('현재 결과 없음·과거는 연도/분기/사건ID를 지정해 조회')
    return dict(context(state),result=result_record(state,record))


def capacities_view(state,country='조선',field_ids=None):
    if country not in state['field_capacities']:raise ValueError('역량 국가 미등록')
    if field_ids is not None:
        if not isinstance(field_ids,list) or any(type(fid) is not int or str(fid) not in state['field_capacities'][country] for fid in field_ids):
            raise ValueError('조회 역량ID 목록 오류')
        field_ids=set(field_ids)
    return {'country':country,'capacities':[dict(field_id=int(fid),name=row['name'],total=row['total']) for fid,row in state['field_capacities'][country].items() if field_ids is None or int(fid) in field_ids]}


def history_view(segments,event_id):
    """요청한 사건만 추출한다. 분기 전체·이관 감사 스냅샷은 출력하지 않는다."""
    if not event_id:raise ValueError('history-query에는 --year/--quarter/--event 필요·분기 전체 출력 금지')
    events=[];results=[]
    for segment in segments:
        for block in (segment,segment.get('closed_quarter',{})):
            event=block.get('events',{}).get(event_id)
            if event:events.append(event)
            results.extend(r for r in block.get('results',[]) if r['id']==event_id)
    if not events and not results:raise ValueError('지정 분기에 해당 사건/결과 없음')
    # 보관본의 당시 역량 이름은 parts에 이미 기록되어 있다. 집계표를 임의 복원하지 않는다.
    out={'event_id':event_id}
    if events:
        e=events[-1];out['event']=pick(e,('id','title','type','status','difficulty','quarter'))
        out['choices']=[pick(c,('number','title','proposer_id','mode','cash_cost','expected_effect_short')) for c in e['choices']]
    if results:
        r=results[-1];out['result']=pick(r,('id','title','kind','quarter','choice','adopted','grade','player_die','player_bonus','player_final','opponent','margin','cash_before','cash_after','die','final','dc','status'))
        out['result']['changes']=changes_view(r.get('changes',[]))
    return out
