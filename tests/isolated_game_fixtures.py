"""현재 게임 원장을 읽지 않는 독립 실행 검증 데이터."""
import copy
import json
from unittest.mock import patch
import test_standard_runtime as fixture


def published(engine, *, project=False, single=False):
    fixture.install_v1(engine)
    state=engine.begin_quarter(engine.fresh_state('isolated-tests'))
    slot={'id':'isolated-slot','kind':'regional','node_id':next(iter(state['countries']['조선']['nodes'])),'field_ids':[22,17,21]}
    state['schedule']=[slot];state['cash']=100
    event=fixture.event_payload(state,slot,project=project,cost=2 if project else 0)
    if single:event['choices']=event['choices'][:1]
    state=engine.publish_event(state,event)
    state=json.loads(json.dumps(state,ensure_ascii=False,default=str))
    return state,copy.deepcopy(state['events'][event['id']])


def active_project(engine):
    state,event=published(engine,project=True)
    with patch.object(engine,'grade',return_value='성공'):
        state=engine.resolve_event(state,event['id'],1)
    project=next(iter(state['projects'].values()));state['quarter_index']=project['due']
    return state,project


def end_of_year(engine):
    fixture.install_v1(engine)
    state=engine.fresh_state('isolated-year')
    for quarter in range(4):
        state=engine.begin_quarter(state)
        # 기존 공개 3분야 사건을 모사하며 신규 일반 추첨은 전용 테스트에서 검증한다.
        state=fixture.legacy_plan(state)
        for slot in state['schedule']:
            event=fixture.event_payload(state,slot)
            state=engine.publish_event(state,event)
            state=engine.resolve_event(state,event['id'],1)
        if quarter<3:state=engine.close_quarter(state)
    return json.loads(json.dumps(state,ensure_ascii=False,default=str))
