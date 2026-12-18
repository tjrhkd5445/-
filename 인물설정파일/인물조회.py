"""게임 인물 정본을 이름 및 용도별 조회한다. 기본은 GM 전용."""
import argparse
import json
from pathlib import Path

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('이름',nargs='*')
    ap.add_argument('--용도',choices=['역할극','판정'],default='역할극')
    ap.add_argument('--공통',action='store_true')
    ap.add_argument('--공개',action='store_true')
    a=ap.parse_args()
    if not a.이름 and not a.공통:
        ap.error('정확한 인물 이름 또는 --공통을 지정하세요.')
    if a.공개 and (a.공통 or a.용도!='역할극' or not a.이름):
        ap.error('--공개에는 알려진 인물의 정확한 이름만 지정하세요.')
    data=json.loads(Path(__file__).with_name('역할극설정.json').read_text(encoding='utf-8'))
    people={p['이름']:p for p in data['인물']}
    names=list(dict.fromkeys(a.이름))
    missing=[n for n in names if n not in people]
    if missing: ap.error('등록되지 않은 이름: '+', '.join(missing))
    out={'자료 범위':'공개용 이름·직책 추출(인지 범위 별도 확인)' if a.공개 else 'GM 전용'}
    if a.공통: out['공통']={k:v for k,v in data.items() if k!='인물'}
    if names:
        out['인물']=[]
        for name in names:
            p=people[name]
            item={k:p[k] for k in ('이름','현재직책')}
            if not a.공개:
                state=p['현재설정']
                keys=('등장 상태','능력치','특기') if a.용도=='판정' else (
                    '성별','초상화','초상화 표시 상태','초상화 공개 URL','초상화 공개 SHA',
                    '등장 상태','소속','지지기반','성향','성격','행동','말씨')
                item.update({k:state[k] for k in keys if k in state})
                for k in ('역할 구분','담당직무','임명일','제한','교육·등장계획'):
                    if k in p: item[k]=p[k]
            out['인물'].append(item)
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
