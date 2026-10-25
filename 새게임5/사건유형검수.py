"""유형 판단의 필수 근거를 검수한다. 서술의 의미·시대 적합성은 진행자가 판단한다."""
import copy
import hashlib
import json

VERSION=2


def nonempty(value):return isinstance(value,str) and bool(value.strip())


def validate_event(event, *, require_situation=False):
    kind=event.get('type')
    if kind not in ('policy_competition','actual_opposition','project_start'):
        raise ValueError('사건 유형은 정책경쟁/실제대항/합의 장기착수만 지원')
    if not nonempty(event.get('type_reason')):
        raise ValueError('사건 유형 판단 근거(type_reason) 필요')
    review=event.get('stakeholder_review')
    if not isinstance(review,list):
        raise ValueError('이해관계자 검토(stakeholder_review) 목록 필요')
    for actor in review:
        if not isinstance(actor,dict) or not all(nonempty(actor.get(k)) for k in ('actor','interest','demand','action')):
            raise ValueError('이해관계자 주체·이익·요구·실제 행동을 짧게 명시해야 함')
    if kind=='project_start' and event.get('agreed_project') is not True:
        raise ValueError('장기 착수는 합의된 사업만 허용')
    if kind=='actual_opposition':
        opponent=event.get('opponent')
        if not isinstance(opponent,dict) or not all(nonempty(opponent.get(k)) for k in ('name','action','failure_effect')):
            raise ValueError('실제대항 상대·실제 행동·실패 효과 필요')
        if not any(actor['actor']==opponent['name'] for actor in review):
            raise ValueError('실제대항 상대가 이해관계자 검토에 있어야 함')
    if require_situation or event.get("type_validation_version", 0)>=2:
        validate_situation_link(event)
    return True


def situation_hash(situation):
    return hashlib.sha256(json.dumps(situation,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def prepare_situation(situation):
    """1단계: 유형·선택지 없이 상황만 고정. 게임 상태는 변경하지 않는다."""
    if not isinstance(situation,dict):
        raise ValueError('상황 초안은 객체여야 함')
    allowed={'problem','context_basis','fact_status','stakes','stakeholders'}
    if set(situation)!=allowed:
        raise ValueError('상황 초안은 문제·현재상태 근거·사실구분·영향·이해관계자만 작성; 유형·선택지 금지')
    if not all(nonempty(situation.get(k)) for k in allowed-{'stakeholders'}):
        raise ValueError('구체 문제·현재상태 근거·확정사실/가상설정 구분·영향 필요')
    actors=situation['stakeholders']
    if not isinstance(actors,list) or not actors:
        raise ValueError('상황의 이해관계자 필요')
    for actor in actors:
        if not isinstance(actor,dict) or not all(nonempty(actor.get(k)) for k in ('actor','interest','demand','action')):
            raise ValueError('상황의 주체·이익·요구·실제 행동 필요')
    if len({a['actor'] for a in actors})!=len(actors):
        raise ValueError('상황 주체 중복')
    return {'situation':copy.deepcopy(situation),'situation_hash':situation_hash(situation)}


def validate_situation_link(event):
    prepared=prepare_situation(event.get('situation'))
    if event.get('situation_hash')!=prepared['situation_hash']:
        raise ValueError('상황 초안 누락/변경: 유형 판단 전에 상황을 다시 고정해야 함')
    actors=prepared['situation']['stakeholders']
    if event['stakeholder_review']!=actors:
        raise ValueError('유형 판단 단계에서 상황의 이해관계자·행동 변경 금지')
    if event['type']=='actual_opposition':
        opponent=event['opponent']
        if not any(a['actor']==opponent['name'] and a['action']==opponent['action'] for a in actors):
            raise ValueError('상대와 저지 행동은 유형 판단 전 상황에 있어야 함')
    for choice in event.get('choices',[]):
        response=choice.get('response')
        if not isinstance(response,dict) or not all(nonempty(response.get(k)) for k in ('action','burden','observable_result')):
            raise ValueError('각 대응안의 구체 조치·부담/절충·확인할 결과 필요')
    if not event.get('choices'):
        raise ValueError('상황에 대응할 선택지 필요')
