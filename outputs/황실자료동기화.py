"""현재는 황실 고유 성장 중단. 실제 직무 변경만 색인에 반영한다."""
from 게임자료 import ROOT
import json

def award_field_experience(*args,**kwargs):
    raise ValueError('현행 규정은 황실 고유성장/새 경험 지급을 중단했습니다')

def synchronize(state,detail=None):
    data=detail or {'members':state['royal']['participation_index'],'children':state['royal']['children'],'historical_experience':None}
    path=ROOT/state['royal']['detail_file'];path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    return data
