"""인물 대사의 내부 운영 용어 검사. 표·효과·검수 근거는 검사하지 않는다."""
import re

VERSION=1
FORBIDDEN=(
    r'사전\s*역사\s*후보',r'역사\s*후보',r'슬롯',r'실행\s*원장',
    r'게임\s*(?:규칙|설정|내)',r'국정\s*점수',r'역량\s*보정',
    r'공개된\s*집행[·ㆍ\s]*성과\s*기준',r'(?<![A-Za-z0-9])D(?:10|20)(?![0-9])',
    r'(?<![A-Za-z])DC(?![A-Za-z])',r'Q[1-4](?![0-9])',
)
PATTERNS=tuple(re.compile(p,re.IGNORECASE) for p in FORBIDDEN)


def validate_text(value, path='speech'):
    if not isinstance(value,str):raise ValueError('인물 대사는 문자열이어야 함: '+path)
    for pattern in PATTERNS:
        match=pattern.search(value)
        if match:raise ValueError('인물 대사의 내부 운영 용어 금지: '+path+' ['+match.group()+']')


def validate_event(event):
    """신규 공개 입력의 사건/선택지/등급별 결과/장기 완료 대사만 확인한다."""
    validate_text(event.get('speech',''),'speech')
    for grade,value in event.get('result_speech',{}).items():validate_text(value,'result_speech.'+grade)
    for choice in event.get('choices',[]):
        path='choices.'+str(choice.get('number'))
        validate_text(choice.get('speech',''),path+'.speech')
        for grade,value in choice.get('project_spec',{}).get('result_speech',{}).items():
            validate_text(value,path+'.project_spec.result_speech.'+grade)
    return True
