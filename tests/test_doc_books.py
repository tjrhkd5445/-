"""통합 문서의 절 조회·호환 링크·인물 누락과 정본 수치 보존 경계를 확인한다."""
import importlib.util
import json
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
            for key in ('성격','강경사안','협력조건','저항방식'):
                self.assertIn(profile[key],row)
        result=subprocess.run([sys.executable,str(ROOT/'문서조회.py'),'settings','people','--person','민서하'],capture_output=True,text=True,check=True)
        self.assertIn('| 민서하 |',result.stdout)
        self.assertNotIn('| 김서령 |',result.stdout)

    def test_unknown_section_and_person_fail_without_dumping_book(self):
        for args in [('rules','unknown'),('settings','people','--person','없는인물')]:
            result=subprocess.run([sys.executable,str(ROOT/'문서조회.py'),*args],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0);self.assertEqual(result.stdout,'')

    def test_compatibility_guides_reach_real_chapters_and_archives(self):
        for name in ('새게임규정','운영안내','성장률규칙','중앙성장규칙','비용난이도기준','통합선택지규정','효과선정규정','외국성장률','외국중앙성장률','1836거점추정','1836열강거점추정','1836왕권외교추정','1836정부파벌추정','1836조선군사추정','1836조선재정추정'):
            path=ROOT/'새게임5'/f'{name}.md';text=path.read_text()
            self.assertLess(len(text.splitlines()),12)
            target,anchor=re.search(r'\]\((\.\./(?:규정집|설정집)/[^)#]+)#([a-z_]+)\)',text).groups()
            destination=(path.parent/target).resolve()
            self.assertIn(f'<a id="{anchor}"></a>',destination.read_text())
            self.assertTrue((ROOT/'문서보관/통합전-c24e296/새게임5'/f'{name}.md').is_file())

    def test_slim_agent_has_no_turn_log_or_archived_active_agent(self):
        text=(ROOT/'AGENTS.md').read_text()
        self.assertLess(len(text.splitlines()),55)
        self.assertNotIn('最新',text);self.assertNotIn('最新進行',text)
        self.assertNotIn('最新 진행',text);self.assertNotIn('최신 진행:',text)
        archive=ROOT/'문서보관/통합전-c24e296'
        self.assertTrue((archive/'AGENTS.md.txt').is_file())
        self.assertFalse((archive/'AGENTS.md').exists())

    def test_active_document_links_and_section_anchors_resolve(self):
        for file in [*query.BOOKS.values(),ROOT/'작업색인.md',ROOT/'README.md']:
            for target in re.findall(r'!?\[[^\]\n]*\]\(([^)\s]+)\)',file.read_text()):
                if target.startswith(('https:','http:','mailto:')):continue
                path,_,anchor=target.partition('#')
                destination=file.parent/path if path else file
                if destination.name=='왕실.md':continue
                self.assertTrue(destination.exists(),f'{file.name}: {target}')
                if anchor and destination.suffix=='.md':
                    self.assertIn(f'<a id="{anchor}"></a>',destination.read_text())

    def test_latest_completion_and_generation_rules_are_unambiguous(self):
        rules=query.chapters('rules')
        self.assertIn('고정 스냅샷',rules['projects']['text'])
        self.assertNotIn('실제 완료 시점의 등록 역량을 계산',query.BOOKS['rules'].read_text())
        self.assertIn('효과 선정',rules['generation']['text'])
        self.assertIn('플레이어에게 꼭 물어본다',rules['integration']['text'])
        self.assertIn('단독',query.BOOKS['rules'].read_text())


if __name__=='__main__':unittest.main()
