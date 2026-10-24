"""2cd66cb의246턴 백업 기반 고정 시험 원장. 규칙은 명시적으로 갱신한다.

실제 게임 저장본을 읽거나 덮어쓰지 않는다. 호출마다 독립적인 복사본을 반환한다.
"""
import json
from pathlib import Path

BASELINE_FILE=Path(__file__).parent/'fixtures/turn246-baseline.json'

def baseline_state():
    return json.loads(BASELINE_FILE.read_text(encoding='utf-8'))
