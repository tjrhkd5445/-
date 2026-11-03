"""합의된 단일 장기사업의 D20 착수. 추첨은 resolve에서만 수행한다."""
import copy


def bonus(s,c,e):
    fid=c['component_spec']['field_id'];country=c['basis']['country']
    e.require(country=='조선','착수 역량 국가는 조선')
    fields={fid};parts={e.dependency('인물분야').capacity(s,country,fid)['name']+' 역량':e.dependency('인물분야').capacity(s,country,fid)['total']};excluded=[]
    requests={r['id']:r for r in s.get('capacity_requests',[])};seen=set()
    for review in c['basis'].get('capacity_reviews',[]):
        field=review['field_id'];request=requests.get(review.get('request_id'))
        e.require(field not in seen and field in e.LINKS.ALL_FIELDS and type(review.get('applies')) is bool,'착수 요청 역량 중복/형식 오류');seen.add(field)
        e.require(request is not None and request['field_id']==field and request['country']==country and request['policy_id']==c['policy_id'] and e.text(request.get('player_text')) and e.text(review.get('reason')),'사용자 명시 요청과 역량 검토 근거 필요')
        if field==fid:continue
        row=e.dependency('인물분야').capacity(s,country,field)
        if review['applies']:parts[row['name']+' 역량']=row['total'];fields.add(field)
        else:excluded.append(row['name']+' 역량: '+review['reason'])
    return {'parts':parts,'total':sum(parts.values()),'excluded':excluded,'source_field_id':fid,
        'applied_capacity_field_ids':sorted(fields),'automatic_modifier_ids':[],'applied_modifier_ids':[],'rule':'start-capacities'}


def state_share(c,e):
    funding=c['project_spec'].get('funding',{'state_cash_share':1,'private_cash_share':0})
    share=e.num(funding['state_cash_share'],True);private=e.num(funding['private_cash_share'],True)
    e.require(share<=1 and private<=1 and share+private==1,'국가·민간 공사비 부담률 합계는 1이어야 함')
    return share


def terms(c,grade,e):
    cost,duration=e.project_terms(c,grade if grade in e.SUCCESS else '성공')
    return cost,duration,cost*state_share(c,e)


def publish(state,event,e):
    slot=next((r for r in state['schedule'] if r['id']==event.get('slot_id')),None)
    for choice in event.get('choices',[]):e.dependency('성장보상배분').prepare(choice,state,slot)
    event=e.dependency('왕권정책').publication(e.dependency('효과선정').prepare(event))
    def action(s):
        e.require(s['phase']=='open','열린 분기에서 착수안 공개')
        e.require(event.get('type')=='project_start' and event.get('agreed_project') is True,'합의된 단일 장기사업만 D20 착수 가능')
        e.dependency('대사검수').validate_event(event);e.dependency('사건유형검수').validate_event(event, require_situation=True)
        slot=next((x for x in s['schedule'] if x['id']==event['slot_id']),None)
        e.require(slot is not None and slot['field_ids']==event['field_ids'],'착수 슬롯/분야 불일치')
        e.require(event['id'] not in s['events'] and not any(x['slot_id']==slot['id'] for x in s['events'].values() if x['quarter']==s['quarter_index']),'중복 공개 슬롯')
        e.require('opponent' not in event and 'faction_transfer' not in event,'합의 착수에 가상 상대·파벌 이전 금지')
        e.require(len(event['choices'])==1 and event['choices'][0]['number']==1,'합의 착수는 단일 1안')
        if not e.dependency('상대판정').active(s):e.require(type(event.get('start_dc')) is int and event['start_dc']==e.COST_POLICY['completion_dc'].get(event['difficulty']),'착수 난이도와 사전 공개 DC 불일치')
        e.require(all(e.text(event.get(k)) for k in ('title','speech')),'착수안 제목·대사 필요')
        record=copy.deepcopy(event);c=record['choices'][0]
        e.require(c['mode']=='project' and c['proposer_id']==event['reporter_id'],'장기사업·보고자 제안 필요')
        e.require(all(c['execution_by_grade'][g]=='choice' for g in e.GRADES),'실패도 같은 사업 자동 착수')
        e.require(all(not effects for effects in c['effects_by_grade'].values()),'합의 착수는 비용/기간/경험 외 직접효과 없음')
        e.require(set(record['result_speech'])==set(e.GRADES) and all(e.text(x) for x in record['result_speech'].values()),'착수 6등급 대사 필요')
        spec=c['project_spec']
        if 'scope_review_offset' in spec:e.require(type(spec['scope_review_offset']) is int and 0<spec['scope_review_offset']<=int(e.num(spec['duration']['base'])),'조사 후 재확정 시점 오류')
        e.apply_cost_profile(c);e.dependency('현금운영').validate(s,c,e);e.validate_choice(s,c,record);e.price_choice(s,c);state_share(c,e)
        if e.dependency('상대판정').active(s):e.dependency('과업보상').attach(c,e.dependency('상대판정').publication_rule())
        if e.dependency('상대판정').active(s):e.dependency('시대작업량').attach(s,c,slot.get('node_id'),e,force=e.dependency('상대판정').publication_rule()['version']=='integrated-v2')
        c['disclosure']=e.disclose_choice(s,c)
        for row in c['disclosure']['rows']:
            cost,duration,paid=terms(c,row['grade'],e)
            row.update(cash=paid,total_project_cost=cost,duration=duration,start_delay=e.COMPLETION_DELAYS.get(row['grade'],0))
        b=bonus(s,c,e);record.update(quarter=s['quarter_index'],status='published',rules_hash=e.rules_hash(),bonuses={'1':b},completion_bonuses={'1':copy.deepcopy(b)},type_validation_version=1,dialogue_validation_version=1)
        e.dependency('상대판정').publication(s,record,slot,e)
        record['disclosure_hash']=e.digest({k:v for k,v in record.items() if k not in ('status','disclosure_hash')})
        s['events'][record['id']]=record
        s['event_drafts']=[d for d in s.get('event_drafts',[]) if d['slot_id']!=record['slot_id']]
        for t in c['growth_targets']:s['offered_opportunities'].append({'event_id':record['id'],'choice':1,'quarter':s['quarter_index'],**copy.deepcopy(t)})
    return e.atomic(state,'publish:'+event['id'],action)


def prepare(state,event,e):
    # Validate on a temporary copy. This does not roll, save, spend cash or publish to actual events.
    checked=publish(state,event,e)['events'][event['id']]
    def action(s):
        old=[d for d in s.get('event_drafts',[]) if d['slot_id']==event['slot_id']]
        s.setdefault('project_start_draft_corrections',[]).append({'quarter':s['quarter_index'],'previous':copy.deepcopy(old),'reason':'사용자 지시: 통합 장기사업 D20 착수 사전공개·추가 역량 대기'})
        draft=copy.deepcopy(checked);draft['status']='awaiting_start_modifiers';draft['raw_input']=copy.deepcopy(event)
        s['event_drafts']=[d for d in s.get('event_drafts',[]) if d['slot_id']!=event['slot_id']]+[draft]
    return e.atomic(state,'prepare-project-start',action)


def reserved(s,e):return sum((e.num(p.get('reserved_cash',0)) for p in s['projects'].values() if p['status']=='awaiting_start'),e.num(0))


def start(s,p,e):
    e.require(p['status']=='awaiting_start' and p['auto_start_quarter']<=s['quarter_index'],'착수 대기 분기 오류')
    cost=e.num(p['reserved_cash']);e.require(cost==0 or p.get('automatic_deficit_authorized') or e.num(s['cash'])>=cost,'예약 착수비 부족')
    before=e.num(s['cash'])
    s['cash']=e.num(s['cash'])-cost;p['paid']=cost;p['reserved_cash']=0;p['status']='active';p['started']=s['quarter_index'];p['due']=p['started']+p['duration']
    if p.get('automatic_deficit_authorized'):e.dependency('현금운영').record(s,before,p['id']+':start',e)
    if p['choice']['project_spec'].get('facility_capacity'):
        item=copy.deepcopy(p['choice']['project_spec']['facility_capacity']);item['id']=p['id']+':facility-capacity'
        s.setdefault('facility_modifier_reservations',[]).append({'project_id':p['id'],'status':'pending','modifier':item})
    if p['choice']['project_spec'].get('scope_review_offset') is not None:
        s.setdefault('followups',[]).append({'id':p['id']+':scope-review','kind':'scope_review','title':p['title']+' 조사 후 범위·토지 비용 재확정','due':p['started']+p['choice']['project_spec']['scope_review_offset'],'status':'pending','source_event':p['source_event'],'summary':'수심·지반 검증과 토지 비용을 확인하고 본공사 범위를 사용자와 별도 확정한다.'})


def start_waiting(s,e):
    for p in s['projects'].values():
        if p['status']!='awaiting_start' or p['auto_start_quarter']>s['quarter_index']:continue
        retry=p.get('player_start_retry')
        if retry and retry.get('status')=='scheduled':
            e.require(e.text(retry.get('authorization')) and retry['quarter']==p['auto_start_quarter'], '재착수 판정의 명시 승인·예약 분기 필요')
            e.require(s['quarter_index']>=retry['quarter'], '예약 전 재착수 판정 금지')
            choice=copy.deepcopy(p['choice'])
            choice['basis']['capacity_reviews']=copy.deepcopy(retry['capacity_reviews'])
            b=bonus(s,choice,e)
            event={'id':retry['id'],'type':'project_start','relative_rule':copy.deepcopy(p['relative_rule'])}
            rr=e.dependency('상대판정').integrated().start(s,event,choice,b,e)
            grade=rr['grade'];cost,duration,paid=terms(choice,grade,e)
            e.require(e.num(s['cash'])-reserved(s,e)+e.num(p['reserved_cash'])>=paid,'재착수 예약 재원 부족')
            retry.update(status='resolved',resolved_quarter=s['quarter_index'],grade=grade,previous_completion_bonus=copy.deepcopy(p['completion_bonus']))
            p.update(choice=choice,completion_bonus=copy.deepcopy(b),start_grade=grade,duration=duration,total_project_cost=cost,reserved_cash=paid,auto_start_quarter=s['quarter_index']+e.COMPLETION_DELAYS.get(grade,0))
            changes=[]
            if grade in e.SUCCESS:
                start(s,p,e)
                changes.append({'label':'장기 착수','project_id':p['id'],'paid':p['paid'],'duration':p['duration'],'due':p['due']})
            else:changes.append({'label':'착수 지연·재판정 없음','due':p['auto_start_quarter']})
            e.register_component(s,choice,grade,retry['id'],changes)
            e.apply_royal_outcome(s,grade,changes,basis=e.num(s['countries']['조선']['central']['왕권']),event=event)
            s['results'].append({'id':retry['id'],'kind':'project_start','quarter':s['quarter_index'],'title':p['title']+' 재착수','reporter_id':p['reporter_id'],'speech':'전하, 재가하신 조문으로 다시 착수 준비를 갖추어 아뢰옵니다.','grade':grade,'bonus':b,'relative_result':rr,'status':p['status'],'changes':changes,'deferred':[]})
            continue
        start(s,p,e)
        s['results'].append({'id':p['id']+':automatic-start','kind':'project_start','quarter':s['quarter_index'],
            'title':p['title'],'reporter_id':p['reporter_id'],'automatic':True,'grade':p['start_grade'],
            'speech':'약정한 준비를 마치고 사업을 시작하였사옵니다.','status':'active',
            'changes':[{'label':'장기 착수','project_id':p['id'],'paid':p['paid'],'duration':p['duration'],'due':p['due']}],'deferred':[]})


def resolve(state,event_id,choice_number,extra_budget,royal,e):
    def action(s):
        royal_basis=e.num(s['countries']['조선']['central']['왕권'])
        event=s['events'][event_id]
        e.require(s['phase']=='open' and event['quarter']==s['quarter_index'] and event['status']=='published','착수안 미공개/이미 판정/다른 분기')
        e.require(e.compatible_rules_hash(event['rules_hash']) and event['disclosure_hash']==e.digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')}),'공개 착수안 변경·재검수 필요')
        e.require(type(choice_number) is int and choice_number==1 and type(extra_budget) is int and extra_budget==0 and type(royal) is bool,'D20 착수는 단일안·역량과 요청한 왕권만 적용(추가예산 없음)')
        c=copy.deepcopy(event['choices'][0])
        if event.get('workload_rule'):e.dependency('시대작업량').freeze_duration(s,c,event['relative_node_id'],e)
        max_cash=max(terms(c,g,e)[2] for g in e.GRADES)
        allow_auto=e.dependency('현금운영').preflight(s,[c],e)
        e.require(allow_auto or max_cash==0 or e.num(s['cash'])-reserved(s,e)>=max_cash,'기본 착수비 예약 재원 부족')
        e.require(not royal or not s['royal_used'],'왕권 턴당1회')
        capacity_bonus=bonus(s,c,e) if event.get('relative_rule') else copy.deepcopy(event['bonuses']['1']);b=copy.deepcopy(capacity_bonus)
        if royal:
            royal_bonus=e.tier(s['countries']['조선']['central']['왕권'])
            b['parts']['왕권보정']=royal_bonus;b['total']+=royal_bonus;s['royal_used']=True
        relative_result=None
        if event.get('relative_rule'):
            rel=e.dependency('상대판정')
            if rel.is_integrated(event):
                relative_result=rel.integrated().start(s,event,c,capacity_bonus,e,royal=e.tier(s['countries']['조선']['central']['왕권']) if royal else 0)
            else:
                e.require(event['relative_rule']==rel.RULE,'공개 상대판정 버전 변경')
                cpower=rel.power(s,c['basis'],capacity_bonus,event['relative_node_id'],e,royal=e.tier(s['countries']['조선']['central']['왕권']) if royal else 0,capacity_only=False)
                preview=rel.forecast(event,c,cpower)
                relative_result=rel.sample(preview['log_ratio'],e.roll(s,event_id+':relative-start',rel.RULE['draw_sides']));relative_result.update(preview)
            die=relative_result['draw'];final=margin=relative_result['z'];grade=relative_result['grade']
        else:
            die=e.roll(s,event_id+':start',20);final=die+b['total'];margin=final-event['start_dc'];grade=e.grade(margin,False)
        cost,duration,state_cash=terms(c,grade,e);delay=e.COMPLETION_DELAYS.get(grade,0);pid=event_id+':project'
        stored=copy.deepcopy(c);stored['reward_duration']=e.project_reward_duration(c,grade if grade in e.SUCCESS else '성공')
        p={'id':pid,'source_event':event_id,'title':c['title'],'choice':stored,'reporter_id':event['reporter_id'],
            'started':None,'due':None,'status':'awaiting_start','paid':0,'reserved_cash':state_cash,'duration':duration,'total_project_cost':cost,
            'auto_start_quarter':s['quarter_index']+delay,'completion_dc':c['project_spec']['completion_dc'],
            'completion_bonus':capacity_bonus,'start_grade':grade,'rules_hash':event['rules_hash']}
        if allow_auto:p['automatic_deficit_authorized']=True
        if event.get('relative_rule'):p['relative_rule']=copy.deepcopy(event['relative_rule'])
        s['projects'][pid]=p;changes=[]
        e.dependency('군사자산').reserve(s,p,e)
        e.dependency('육군훈련').reserve(s,p,e)
        e.dependency('군역시범').start(s,p)
        if delay:changes.append({'label':'착수 지연·재판정 없음','due':p['auto_start_quarter']})
        else:start(s,p,e);changes.append({'label':'장기 착수','project_id':pid,'paid':p['paid'],'duration':p['duration'],'due':p['due']})
        e.register_component(s,c,grade,event_id,changes)
        e.apply_royal_outcome(s,grade,changes,basis=royal_basis,event=event)
        s['selected_opportunities'].append({'event_id':event_id,'quarter':s['quarter_index'],'stage':'start','targets':copy.deepcopy(c['growth_targets'])})
        s['results'].append({'id':event_id,'kind':'project_start','quarter':s['quarter_index'],'title':event['title'],
            'reporter_id':event['reporter_id'],'speech':event['result_speech'][grade],'grade':grade,'die':die,'bonus':b,'final':final,'dc':event.get('start_dc'),'margin':margin,
            'status':p['status'],'auto_start_quarter':p['auto_start_quarter'],'total_project_cost':cost,'duration':duration,'changes':changes,'deferred':[]})
        if relative_result is not None:s['results'][-1]['relative_result']=relative_result
        event['status']='resolved'
    return e.atomic(state,'resolve:'+event_id,action)
