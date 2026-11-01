"""플레이어가 명시한 특별사건 예약. 사건/사업/기술을 자동 집행하지 않는다."""
import copy


def reserve(state,request):
    required=('id','quarter','node_id','title','field_ids','player_text')
    if any(k not in request for k in required):raise ValueError('특별사건 예약 항목 누락')
    if type(request['quarter']) is not int or request['quarter']<=state['quarter_index']:
        raise ValueError('특별사건은 미래 분기로 예약')
    if request['node_id'] is not None and request['node_id'] not in state['countries']['조선']['nodes']:raise ValueError('특별사건 거점 미등록')
    if not request['player_text'].strip() or not request['title'].strip():raise ValueError('실제 플레이어 요청과 제목 필요')
    ids=request['field_ids']
    if len(ids)!=3 or len(set(ids))!=3 or any(type(i) is not int or not (1<=i<=32 or 101<=i<=143) for i in ids):raise ValueError('특별사건 관련3분야 필요')
    if (31 in ids or 142 in ids) and not state['aviation_introduced']:raise ValueError('항공 도입 전 항공 특별사건 금지')
    queue=state.setdefault('special_events',[])
    if any(r['id']==request['id'] for r in queue):raise ValueError('특별사건 예약ID 중복')
    queue.append(dict(copy.deepcopy(request),status='queued',requested_at=state['quarter_index'],source='player_request'))


def attach_slots(state,slots):
    for request in state.get('special_events',[]):
        if request['quarter']==state['quarter_index'] and request['status']=='queued':
            slots.append({'id':f"q{state['quarter_index']}-special-{request['id']}",'kind':'special','node_id':request['node_id'],
                          'field_ids':copy.deepcopy(request['field_ids']),'history_id':None,'special_request_id':request['id'],'requested_title':request['title']})
            for key in ('free_action','requested_type','requested_opponent','context_summary'):
                if key in request:slots[-1][key]=copy.deepcopy(request[key])
            request['status']='scheduled'
            for draft in state.get('event_drafts',[]):
                if draft.get('status')=='deferred' and draft['slot_id']==slots[-1]['id']:
                    draft['status']='awaiting_player_free_action'
    return slots


def expected_slots(state):
    slots=state['schedule'];ordinary=[r for r in slots if r['kind'] in ('regional','central')]
    policy=state.get('schedule_policy',{'regional':3,'central':1})
    total=policy['regional']+policy['central']
    if len(ordinary)!=total or sum(r['kind']=='regional' for r in ordinary)!=policy['regional'] or sum(r['kind']=='central' for r in ordinary)!=policy['central']:
        raise ValueError('저장된 일반 지역/중앙 편성 수와 불일치')
    extras=[r for r in slots if r['kind']=='special' and not r.get('disposition')]
    slots=[r for r in slots if not r.get('disposition')]
    requests={r['id']:r for r in state.get('special_events',[]) if r['quarter']==state['quarter_index'] and r['status']=='scheduled'}
    if len(slots)!=total+len(extras) or len(extras)!=len(requests):raise ValueError('특별 슬롯/예약 불일치')
    seen=set()
    for slot in extras:
        key=slot.get('special_request_id');request=requests.get(key)
        if request is None or key in seen or slot['node_id']!=request['node_id'] or slot['field_ids']!=request['field_ids']:
            raise ValueError('플레이어 예약 없는 특별 슬롯/중복/내용 변경')
        seen.add(key)
    return len(slots)


def finish_quarter(state):
    for request in state.get('special_events',[]):
        if request['quarter']==state['quarter_index'] and request['status']=='scheduled':request['status']='completed'
