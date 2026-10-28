"""통합 규정집·설정집의 목차, 지정 절, 특정 인물만 읽기 전용으로 출력한다."""
import argparse
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent
BOOKS={'rules':ROOT/'규정집/통합규정집.md','settings':ROOT/'설정집/통합설정집.md'}


def chapters(book):
    text=BOOKS[book].read_text(encoding='utf-8')
    matches=list(re.finditer(r'^<a id="([a-z_]+)"></a>\n\n## \1 — (.+)$',text,re.M))
    if not matches:raise ValueError('통합 문서 절 색인이 없습니다.')
    return {m[1]:{'title':m[2],'text':text[m.end():matches[i+1].start() if i+1<len(matches) else len(text)].strip()} for i,m in enumerate(matches)}


def person_rows(body,names):
    lines=body.splitlines()
    headers=[line for line in lines if line.startswith('| 인물 |') or line.startswith('|---')]
    rows={line.split('|')[1].strip():line for line in lines if line.startswith('| ') and not line.startswith('| 인물 |')}
    missing=[name for name in names if name not in rows]
    if missing:raise ValueError('등록된 인물 없음: '+', '.join(missing))
    return '직책·소속은 승인 초기 배치다. 장면에서는 최신 사용자 확정·현재 원장 변경을 우선한다.\n\n'+'\n'.join(headers+[rows[name] for name in names])


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('book',choices=BOOKS)
    parser.add_argument('sections',nargs='*',help='목차에 표시된 절ID, 지정 순서로 출력')
    parser.add_argument('--list',action='store_true',help='목차만 출력')
    parser.add_argument('--person',action='append',help='settings people에서 이름으로 필터, 반복 지정 가능')
    args=parser.parse_args(argv)
    try:
        book=chapters(args.book)
        requested=args.sections or (['people'] if args.person else [])
        if args.person and (args.book!='settings' or 'people' not in requested or args.list):
            raise ValueError('--person은 settings people 조회에서만 사용합니다.')
        unknown=[key for key in requested if key not in book]
        if unknown:raise ValueError('없는 절ID: '+', '.join(unknown))
        if args.list or not requested:
            print('\n'.join(key+' — '+value['title'] for key,value in book.items()))
            return
        output=[]
        for key in requested:
            body=person_rows(book[key]['text'],args.person) if key=='people' and args.person else book[key]['text']
            output.append('## '+key+' — '+book[key]['title']+'\n\n'+body)
        print('\n\n'.join(output))
    except ValueError as error:parser.error(str(error))


if __name__=='__main__':main()
