"""명시 요청의 해석·판단을 기록하는 읽기 전용 보조. 의미 해석과 관련성 판단은 사람이 한다."""
import copy

VERSION=1


def target(state,event_id,number,events,e):
    event=state['events'].get(event_id)
    if event is None:
        draft=next((d for d in state.get('event_drafts',[]) if d['id']==event_id),None)
        event=(draft.get('raw_input') or draft) if draft else None
    if event is None:event=next((v for v in events if v.get('id')==event_id),None)
    e.require(isinstance(event,dict),'대상 사건 미확정/없음')
    e.require(event.get('status') not in ('resolved','cancelled') and not any(r.get('id')==event_id for r in state['results']),'종료된 사건 요청 금지')
    e.require(any(s['id']==event.get('slot_id') for s in state['schedule']),'현재 편성 슬롯 필요')
    choices=[c for c in event.get('choices',[]) if c.get('number')==number]
    e.require(type(number) is int and len(choices)==1,'대상 선택지 미확정/없음')
    choice=choices[0]
    e.require(e.text(choice.get('policy_id')),'대상 정책ID 필요')
    country=choice.get('basis',{}).get('country');source=choice.get('component_spec',{}).get('field_id')
    e.require(country in state['field_capacities'] and source in e.LINKS.ALL_FIELDS,'대상 국가/출처 역량 오류')
    return event,choice,country,source


def review(state,payload,e,*,final=False):
    e.require(isinstance(payload,dict) and state['phase']=='open','열린 분기·검토 입력 객체 필요')
    out=copy.deepcopy(payload)
    if final:
        e.require(type(out.get('review_version')) is int and out['review_version']==VERSION,'검토표 버전 오류')
        e.require(type(out.get('expected_revision')) is int and out['expected_revision']==state['revision'],'검토표 revision 변경·다시 검토 필요')
    e.require(e.text(out.get('player_text')),'사용자 원문 필요')
    events=out.get('events',[])
    e.require(isinstance(events,list) and all(isinstance(x,dict) for x in events),'미등록 사건 목록 오류')
    event_ids=[x.get('id') for x in events]
    e.require(all(e.text(x) for x in event_ids) and len(set(event_ids))==len(event_ids),'미등록 사건ID 중복/누락')
    items=out.setdefault('items',[{'event_id':None,'choice':None,'field_id':None,'quote':out['player_text'],'action':None,'decision':'pending','reason':None}])
    e.require(isinstance(items,list) and bool(items),'요청 항목 목록 필요')
    rows=[];groups={};issues=[]
    for index,item in enumerate(items,1):
        e.require(isinstance(item,dict),f'항목 {index}: 객체 필요')
        item.setdefault('decision','pending');item.setdefault('reason',None)
        row={'index':index,'event_id':item.get('event_id'),'choice':item.get('choice'),'field_id':item.get('field_id')}
        errors=[]
        if not e.text(item.get('quote')) or item['quote'] not in out['player_text']:errors.append('인용구가 사용자 원문에 없음')
        if not e.text(item.get('action')):errors.append('행동 미확정')
        if item['decision'] not in ('pending','apply','exclude'):errors.append('판단은 pending/apply/exclude')
        elif item['decision']=='pending':errors.append('관련성 판단 대기')
        elif not e.text(item['reason']):errors.append('적용/미적용 사유 필요')
        try:
            event,choice,country,source=target(state,item.get('event_id'),item.get('choice'),events,e)
            fid=item.get('field_id')
            e.require(type(fid) is int and fid in e.LINKS.ALL_FIELDS,'역량ID 미확정/오류')
            cap=e.dependency('인물분야').capacity(state,country,fid)
            row.update(policy_id=choice['policy_id'],country=country,field_name=cap['name'],source_duplicate=fid==source)
            key=(event['id'],choice['number'],country,fid)
            row['duplicate_of']=groups[key][0][0] if key in groups else None
            groups.setdefault(key,[]).append((index,item,event,choice,row))
        except (ValueError,KeyError,TypeError) as exc:errors.append(str(exc))
        row['issues']=errors;rows.append(row)
        issues.extend(f'항목 {index}: {error}' for error in errors)
    exports=[]
    for key,entries in groups.items():
        index,item,event,choice,row=entries[0]
        decisions={entry[1]['decision'] for entry in entries}
        if len(decisions)>1:issues.append(f'항목 {index}: 중복 요청의 판단 충돌')
        fid=key[-1];country=key[-2]
        ident='capacity-review-'+e.digest([state['quarter_index'],event['id'],choice['policy_id'],country,fid,out['player_text']])[:24]
        evidence=[{'quote':r.get('quote'),'action':r.get('action'),'decision':r['decision'],'reason':r['reason']} for _,r,*_ in entries]
        request={'id':ident,'policy_id':choice['policy_id'],'country':country,'field_id':fid,'player_text':out['player_text'],'event_id':event['id'],'choice':choice['number'],'evidence':evidence,'review_version':VERSION}
        existing=next((r for r in state.get('capacity_requests',[]) if r['id']==ident),None)
        if existing and any(existing.get(k)!=request[k] for k in request):issues.append(f'항목 {index}: 저장된 요청과 충돌')
        old=next((r for r in choice['basis'].get('capacity_reviews',[]) if r['field_id']==fid),None)
        reason=' / '.join(r['reason'] for _,r,*_ in entries if e.text(r['reason']))
        result={'field_id':fid,'request_id':ident,'applies':item['decision']=='apply','reason':reason}
        if old and old!=result:issues.append(f'항목 {index}: 기존 선택지 검토와 충돌·수동 병합 필요')
        exports.append({'event_id':event['id'],'choice':choice['number'],'policy_id':choice['policy_id'],'source_duplicate':row['source_duplicate'],
            'requires_revalidation':event['id'] in state['events'],'request_registered':existing is not None,'request':request,'capacity_review':result})
    if final:e.require(not issues,'검토 미완료: '+'; '.join(issues))
    return {'review_version':VERSION,'expected_revision':state['revision'],'player_text':out['player_text'],'events':copy.deepcopy(events),'items':items,
        'rows':rows,'issues':issues,'ready':not issues,'exports':exports if final else [],'state_changed':False,
        'notice':'읽기 전용·관련성은 진행자 판단. 공개 사건은 기존 별도 재검수 필요. 왕권·추가예산은 별도 처리.'}
