"""인물 대사의 명백한 진행자 표현만 검사. 사실·시대 적합성은 작성자가 검토한다."""
import re

META = re.compile(r'게임|플레이어|시스템상|역사\s*(?:후보|경보자료)|우리\s*게임|게임\s*(?:내|속|상태|에서는)|실제역사|실제\s*역사와|자동\s*(?:확정|발생)|재판정|주사위|국정\s*성장.*반영|(?:판정|완료검증)은.*(?:성공|실패)|점수.*반영')

def dialogue_errors(speech):
    if isinstance(speech, str) and META.search(speech):
        return ['인물 대사에 진행자 관점 표현 혼입']
    return []
