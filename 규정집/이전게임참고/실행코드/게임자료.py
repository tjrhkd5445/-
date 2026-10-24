"""복구된 단일 원장 접근. 미확인 수치를 조용히 0으로 대체하지 않는다."""
import copy
import hashlib
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]/'이전게임보관자료'/'outputs'
STATE=ROOT/'현재 사용 폴더'/'판정기준.json'

class RecoveryRequired(ValueError):
    pass

def load(path=STATE):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def save(state,path=STATE):
    path=Path(path);temp=path.with_suffix('.json.tmp')
    data=json.dumps(state,ensure_ascii=False,indent=2)+'\n'
    with temp.open('w',encoding='utf-8') as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(temp,path)

def require_number(value,label):
    if isinstance(value,bool) or not isinstance(value,(int,float)):
        raise RecoveryRequired(label+' 미확인: 원자료 또는 명시적인 새 기준 승인이 필요합니다')
    return value

def lookup(state,path):
    value=state
    for part in path.split('.'):
        value=value[int(part)] if isinstance(value,list) else value[part]
    return copy.deepcopy(value)

def known(value):
    return '미확인' if value is None else value
