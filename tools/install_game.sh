#!/usr/bin/env bash
set -euo pipefail
task_repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$task_repo"
python3 - <<'PY'
import sys
assert sys.version_info >= (3, 10), 'Python 3.10 이상이 필요합니다.'
import argparse,copy,fcntl,hashlib,json,pathlib,random,secrets,unittest
print('게임 실행 필수 모듈 확인 완료: Python 표준 라이브러리·별도 서버 없음')
PY
python3 tools/resume_game.py
