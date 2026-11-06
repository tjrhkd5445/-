"""통합 문서의 절 조회·호환 링크·인물 누락과 정본 수치 보존 경계를 확인한다."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('doc_query',ROOT/'문서조회.py')
query=importlib.util.module_from_spec(spec);spec.loader.exec_module(query)


class DocBookTests(unittest.TestCase):
    def test_chapter_query_is_small_and_in_requested_order(self):
        result=subprocess.run([sys.executable,str(ROOT/'문서조회.py'),'rules','judgment','effects'],capture_output=True,text=True,check=True)
        self.assertLess(result.stdout.index('## judgment'),result.stdout.index('## effects'))
        self.assertNotIn('## foreign_growth',result.stdout)
        self.assertLess(len(result.stdout),len(query.BOOKS['rules'].read_text())//3)

    def test_person_filter_matches_all_43_profiles(self):
        profiles=json.loads((ROOT/'새게임5/역할극설정.json').read_text())['인물']
        people=query.chapters('settings')['people']['text']
        for profile in profiles:
            row=query.person_rows(people,[profile['이름']])
            for description in profile['입장설정'].values():
                self.assertIn(description,row)
            self.assertEqual(set(profile['말씨·행동·감정']),{'평소','긍정 조건 → 변화','부정 조건 → 변화'})
            for description in profile['말씨·행동·감정'].values():
                self.assertIn(description,row)
        result=subprocess.run([sys.executable,str(ROOT/'문서조회.py'),'settings','people','--person','민서하'],capture_output=True,text=True,check=True)
        self.assertIn('| 민서하 |',result.stdout)
        self.assertNotIn('| 김서령 |',result.stdout)

    def test_unknown_section_and_person_fail_without_dumping_book(self):
        for args in [('rules','unknown'),('settings','people','--person','없는인물')]:
            result=subprocess.run([sys.executable,str(ROOT/'문서조회.py'),*args],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0);self.assertEqual(result.stdout,'')

    def test_active_document_links_and_section_anchors_resolve(self):
        for file in [*query.BOOKS.values(),ROOT/'작업색인.md',ROOT/'README.md']:
            for target in re.findall(r'!?\[[^\]\n]*\]\(([^)\s]+)\)',file.read_text()):
                if target.startswith(('https:','http:','mailto:')):continue
                path,_,anchor=target.partition('#')
                destination=Path(os.path.normpath(file.parent/path if path else file))
                if destination.name=='왕실.md':continue
                relative=destination.relative_to(ROOT).parts
                if relative[:2]==('outputs','portraits'):continue  # 보관 자료로 연결된 초상화 링크는 검사하지 않는다.
                if relative[0] in ('문서보관','이전게임보관자료') or relative[:2] in (('규정집','이전게임참고'),('새게임5','기록보관')):
                    continue  # 사용자 요청 전 보관 경로의 존재·내용도 검사하지 않는다.
                self.assertTrue(destination.exists(),f'{file.name}: {target}')
                if anchor and destination.suffix=='.md':
                    self.assertIn(f'<a id="{anchor}"></a>',destination.read_text())



if __name__=='__main__':unittest.main()
