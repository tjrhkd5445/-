"""고정 템플릿 치환만 수행한다. 게임 판단·추첨·원장 저장은 하지 않는다."""
import json
from pathlib import Path
from string import Template

TEMPLATE_FILE=Path(__file__).resolve().parents[1]/'문서'/'현재 사용 폴더'/'출력틀.json'
TEMPLATES=json.loads(TEMPLATE_FILE.read_text(encoding='utf-8'))['templates']

def fill(template_name,**values):
    """값은 호출자가 표시용 이스케이프 후 전달한다. 필수 자리표시자 누락 시 실패."""
    return Template(TEMPLATES[template_name]).substitute(values)
