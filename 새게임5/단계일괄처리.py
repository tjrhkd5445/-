"""같은 생성 단계만 순서대로 실행한다. 저장은 호출자가 성공 후 한 번 수행한다."""
import copy

COMMANDS=('freeze-situation','draw-response-fields','publish')


def run(state,payload,e):
    e.require(isinstance(payload,dict),'일괄 입력 객체 필요')
    command=payload.get('command')
    e.require(command in COMMANDS,'일괄 지원 단계: '+', '.join(COMMANDS))
    e.require(type(payload.get('expected_revision')) is int and payload['expected_revision']==state['revision'],'일괄 입력 revision 불일치')
    items=payload.get('items')
    e.require(isinstance(items,list) and bool(items),'비어 있지 않은 items 목록 필요')
    seen=set()
    for i,item in enumerate(items,1):
        e.require(isinstance(item,dict),f'항목 {i}: 객체 필요')
        body=item.get('payload',{}) if 'draft_version' in item else item
        sid=body.get('slot_id')
        e.require(isinstance(sid,str) and sid and sid not in seen,f'항목 {i}: 슬롯 누락/중복')
        seen.add(sid)
    result=copy.deepcopy(state)
    for i,item in enumerate(items,1):
        sid=(item.get('payload',{}) if 'draft_version' in item else item)['slot_id']
        try:
            prepared=copy.deepcopy(item)
            if command in ('freeze-situation','publish'):
                prepared=e.dependency('사건입력틀').unwrap(result,prepared,command,e)
            if command=='publish':result=e.publish_event(result,prepared)
            else:
                method='freeze' if command=='freeze-situation' else 'draw_responses'
                result=getattr(e.dependency('사건생성절차'),method)(result,prepared,e)
        except (ValueError,KeyError,TypeError) as exc:
            raise ValueError(f'일괄 {command} 항목 {i} ({sid}) 실패·전체 저장 안 함: {exc}') from exc
    return result
