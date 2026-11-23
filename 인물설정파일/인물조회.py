"""인물 정본에서 이름·용도별 항목만 조회한다. 기본은 GM용이며 저장·캐시 파일 없음."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('이름', nargs='*')
    parser.add_argument('--용도', choices=['역할극', '판정'], default='역할극')
    parser.add_argument('--공통', action='store_true', help='공통 규칙만 조회')
    parser.add_argument('--해설', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--공개', action='store_true', help='이름을 지정한 플레이어 전달용 추출')
    parser.add_argument('--미등록', action='store_true', help='허용된 미등록 인물의 등록용 카드 선택')
    args = parser.parse_args()
    if args.공개 and (args.미등록 or args.해설 or args.공통 or args.용도 != '역할극'):
        parser.error('--공개는 미등록·해설·공통·판정 조회와 함께 사용할 수 없습니다.')
    if args.공개 and not args.이름:
        parser.error('--공개에는 플레이어에게 알려진 인물의 정확한 이름을 하나 이상 지정하세요.')
    if args.해설 and (args.공통 or args.용도 == '판정'):
        parser.error('--해설은 이름을 지정한 역할극 조회에서만 사용합니다.')
    if not args.이름 and not args.공통:
        parser.error('정확한 인물 이름 또는 --공통을 지정하세요.')
    root = Path(__file__).resolve().parent
    source_root = root.parent / '미등록인물' if args.미등록 else root
    data = json.loads((source_root / '역할극설정.json').read_text(encoding='utf-8'))
    people = {p['이름']: p for p in data['인물']}
    unknown = [name for name in args.이름 if name not in people]
    if unknown:
        parser.error('등록되지 않은 이름: ' + ', '.join(unknown))
    result = {}
    if args.미등록:
        result['자료 범위'] = '수료·귀국·배치 뒤에 쓸 등록용 초안. 실제 임명·등장 상태는 게임 정본을 따른다.'
        plans = {plan['이름']: plan for plan in data['교육·등장계획']}
    elif not args.공개:
        result['자료 범위'] = 'GM용 조회. 성향은 플레이어용 전달 자료에 포함하지 않는다.'
    if args.공통:
        result['공통'] = {k: v for k, v in data.items() if k != '인물'}
    names = list(dict.fromkeys(args.이름))
    if names:
        result['인물'] = []
        for name in names:
            person = people[name]
            state = person['현재설정']
            item = {'이름': name, '현재직책': person['현재직책']}
            if args.용도 == '역할극':
                item['역할 구분'] = person['역할 구분']
                if '성별' in state:
                    item['성별'] = state['성별']
            if args.공개:
                keys = ['초상화', '능력치', '특기', '소속', '지지기반', '성격·대응 방식']
            elif args.용도 == '판정':
                keys = ['등장 상태', '능력치', '특기']
            else:
                keys = ['초상화', '등장 상태', '소속', '지지기반', '성향', '성격·대응 방식']
            item.update({key: state[key] for key in keys})
            if args.미등록:
                plan = plans[name]
                item['등장 상태'] = f"등록용 초안. 현재 진행 적용: {plan['현재진행적용']}"
                item['등록용 등장 상태'] = state['등장 상태']
                if args.용도 == '역할극':
                    item['초상화'] = plan['초상화 원본']
                    item['등록용 초상화'] = state['초상화']
            if args.용도 == '역할극':
                말씨키 = '말씨' if '말씨' in state else '말씨·감정'
                item[말씨키] = state[말씨키]
                if '담당직무' in person:
                    item['담당직무'] = person['담당직무']
            if not args.공개 and args.용도 == '역할극':
                for key in ['담당 업무·현재 쟁점', '왕에 대한 태도']:
                    if key in state:
                        item[key] = state[key]
            if not args.공개 and '제한' in person:
                item['제한'] = person['제한']
            result['인물'].append(item)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
