"""실제 전달 본문 검수·원장/본문 해시 고정. 채팅 응답 자체를 통제하지 않는다."""
import hashlib,json,re
from pathlib import Path
from 게임자료 import digest

def body_digest(body):return hashlib.sha256(body.encode()).hexdigest()

def validate_body(state,body,start_report=False):
    from 보고출력 import person,cell
    # 전달 모드를 누락해도 선택지가 있는 본문은 반드시 검사한다.
    headings=list(re.finditer(r'\*\*([1-3])\.\s+([^*\n]+)\*\*',body))
    if headings:
        expected={}
        for event in state.get('current_events',[]):
            for number,choice in enumerate(event['choices'],1):
                proposer=next(p for p in state['portraits'] if p['name']==choice['proposer_name'])
                title=f"**{number}. {cell(proposer['name']+' '+proposer['office_display'])} — {cell(choice['title'])}**"
                expected.setdefault(title,set()).add(choice.get('speech',''))
        for heading in headings:
            title=heading.group(0);speeches=expected.get(title,set())
            if not any(speech and body[heading.end():].startswith('<br>“'+cell(speech)+'”<br>') for speech in speeches):
                raise ValueError('선택지 이름·직책·파벌·직접 대사 누락/변경: '+title)
    names='|'.join(re.escape(p['name']) for p in state.get('portraits',[]))
    if names and re.search(r'(?m)^\s*[1-3][.)]\s+(?:'+names+r')\b',body):
        raise ValueError('선택지 고정 제목 형식 누락·직책과 대사를 포함한 원문 사용 필요')
    options_present=bool(headings)

    for alt,path in re.findall(r'!\[([^\]]*)\]\(([^)]+)\)',body):
        target=Path(path)
        if not target.is_absolute() or not target.is_file():raise ValueError('보고 초상화 파일 없음: '+path)
        matches=[p for p in state['portraits'] if p['name'] in alt]
        if not matches:raise ValueError('보고 초상화 인물 미등록: '+alt)
        expected=person(state,matches[0]['name']).split('](',1)[1].split(')',1)[0]
        if path!=expected:raise ValueError('보고 초상화 등록 경로 불일치: '+alt)
    result_turn=re.search(r'\*\*(\d+)턴 결과\*\*',body)
    if result_turn:
        for j in state['ledger'].get('turn'+result_turn.group(1),{}).get('judgments',[]):
            if f"**{j['field']}{j['choice']} —" in body and j.get('reporter'):
                expected=person(state,j['reporter']).split('<br>',1)[0]
                if expected not in body:raise ValueError('결과 보고자 초상화 누락: '+j['reporter'])
                from 보고출력 import registration_display
                heading=f"**{j['field']}{j['choice']} — {j['grade']}**"
                segment=body.split(heading,1)[1].split('\n| ',1)[0]
                required=registration_display(j)
                if required and required not in segment:raise ValueError('등록 보정치 이름·긍정부정·귀속 역량·전후 보정 또는 전훈 기록 누락/불일치: '+j['id'])
                record=j.get('capacity_component_record')
                if record:
                    polarity=1 if j['grade']=='초성공' else -1 if j['grade']=='초실패' else 0
                    if j.get('event_kind')=='war' or record['polarity']!=polarity:raise ValueError('결과 등급과 보정치 등록 불일치')
                    item=next((b for b in state.get('capacity_registry',[]) if b['keyword']==record['capacity']),None)
                    if item is None or record['component'] not in item['components' if polarity>0 else 'negative_components']:raise ValueError('보고 등록 보정치와 실제 원장 불일치')
    if start_report or options_present:
        from 보고출력 import component_registration
        for report in state['ledger'].get('turn'+str(state['period']['turn']),{}).get('automatic',[]):
            if report.get('kind')=='war_lessons':
                for row in report['evaluation']:
                    if row.get('component'):
                        expected=component_registration({'component':row['component'],'capacity':row['capacity'],'polarity':row['polarity'],'before':row['bonus_before'],'after':row['bonus_after']})
                        if expected not in body:raise ValueError('종전 전훈평가의 등록 보정치 공개 누락')
        from 선택지표시 import expected_effect
        from 보고출력 import cell
        for event in state['current_events']:
            for number,choice in enumerate(event['choices'],1):
                if cell(expected_effect(state,event,choice)) not in body:raise ValueError('선택지 예상효과와 실제 구조값 불일치: '+event['id'])
                person_record=next(p for p in state['portraits'] if p['name']==choice['proposer_name'])
                heading=f"**{number}. {cell(person_record['name']+' '+person_record['office_display'])} — {cell(choice['title'])}**<br>"
                speech=choice.get('speech','')
                if not speech or heading+'“'+cell(speech)+'”<br>' not in body:
                    raise ValueError('선택지 이름·직책·파벌·직접 대사 누락/배치 오류: '+event['id']+':'+str(number))
        for event in state['current_events']:
            expected=person(state,event['reporter']).split('<br>',1)[0]
            if expected not in body:raise ValueError('보고자 초상화 누락: '+event['reporter'])
        if any(e.get('event_kind')=='war' for e in state['current_events']):
            for marker in ['전술:','결과별 효과','전투이탈률(공격/방어)','전투기 지원','폭격기 지원']:
                if marker not in body:raise ValueError('전쟁 필수 공개 누락: '+marker)
            if 'mobilization_capacity' in state['rules']:
                for marker in ['동원·전력화 기반 추정','전선별 합류·투입 현황']:
                    if marker not in body:raise ValueError('동원 필수 공개 누락: '+marker)

def certify(processor,start_report=False,turn=None):
    state=processor.load();processor._check(state)
    body=processor.report(start_report,turn)
    if digest(processor.load())!=digest(state):raise ValueError('보고 생성 중 원장 변경·다시 생성 필요')
    validate_body(state,body,start_report)
    folder=processor.root/'보고전달';folder.mkdir(exist_ok=True)
    receipt={'status':'보고 본문 검수 완료','turn':turn or state['period']['turn'],'start_report':start_report,'report_turn_argument':turn,'state_hash':digest(state),'body_hash':body_digest(body)}
    (folder/'최종보고.txt').write_text(body,encoding='utf-8')
    (folder/'검수기록.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return verify(processor)

def verify(processor):
    folder=processor.root/'보고전달'
    receipt=json.loads((folder/'검수기록.json').read_text(encoding='utf-8'))
    body=(folder/'최종보고.txt').read_text(encoding='utf-8')
    if digest(processor.load())!=receipt['state_hash']:raise ValueError('검수 후 원장 변경·다시 생성 필요')
    if body_digest(body)!=receipt['body_hash']:raise ValueError('검수 후 보고 본문 변경·전달 중단')
    fresh=processor.report(receipt['start_report'],receipt.get('report_turn_argument'))
    if fresh!=body:raise ValueError('현재 공통 출력과 검수 본문 불일치·다시 생성 필요')
    validate_body(processor.load(),body,receipt['start_report'])
    return body


def verify_delivery(processor,candidate_body=None):
    """검수 원문만 반환한다. 전달 예정 본문이 주어지면 문자 단위 동일성을 확인한다.

    최종 채팅을 가로막는 기능은 아니며 호출자가 이후 반환문을 다시 쓰면 감지할 수 없다.
    """
    original=verify(processor)
    if candidate_body is not None and candidate_body!=original:
        raise ValueError('전달 예정 본문이 검수 원문과 다름·요약/재작성/누락 전달 금지')
    return original
