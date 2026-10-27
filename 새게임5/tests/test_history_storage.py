import sys
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'tests'))
import isolated_game_fixtures as isolated
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
def module(name):
    spec=importlib.util.spec_from_file_location('test_'+name,ROOT/(name+'.py'))
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result


class HistoryStorageTests(unittest.TestCase):
    def setUp(self):
        self.engine=module('표준운영');self.storage=module('기록보관')
        self.state=isolated.end_of_year(self.engine)

    def test_roundtrip_no_mechanical_changes_and_no_archive_reads(self):
        with tempfile.TemporaryDirectory() as td:
            before=copy.deepcopy(self.state)
            self.storage.read_quarter=lambda *a: self.fail('일상 처리에서 과거 조회')
            compacted=self.storage.compact(before,td)
            for key in ('countries','national_totals','cash','factions','field_capacities','modifiers','projects','effects','growth_accrual','central_growth_accrual','royal_used'):
                self.assertEqual(self.state[key],compacted[key],key)
            for record in compacted['results']:
                self.assertEqual(record['quarter'],self.state['quarter_index'])
            self.assertEqual(self.engine.opportunity_review(self.state),self.engine.opportunity_review(compacted))
            again=self.storage.compact(compacted,td)
            self.assertEqual(compacted,again)
            self.assertEqual(self.engine.opportunity_review(compacted),self.engine.opportunity_review(again))

    def test_partition_preserves_every_result_event_and_die(self):
        with tempfile.TemporaryDirectory() as td:
            compacted=self.storage.compact(self.state,td)
            results={r['id']:r for r in compacted['results']};events=dict(compacted['events']);draws=dict(compacted['draws'])
            for path in (Path(td)/'기록보관').glob('*.json'):
                data=json.loads(path.read_text())
                results.update({r['id']:r for r in data.get('results',[])})
                events.update(data.get('events',{}));draws.update(data.get('draws',{}))
            self.assertEqual({r['id']:r for r in self.state['results']},results)
            self.assertEqual(self.state['events'],events)
            self.assertEqual(self.state['draws'],draws)
            self.assertTrue(self.storage.read_quarter(td,1836,1) or self.state.get('history_storage_version') or not self.state['results'])

    def test_yearly_growth_identical_after_compaction(self):
        # 현재 Q4를 닫는 검증용 복사본이며 실제 게임은 진행하지 않는다.
        self.assertEqual(self.state['quarter_index'],3)
        a=copy.deepcopy(self.state)
        # 예약 변경 후 남은 구 슬롯 위치는 복제한 검증 상태에서 정합화한다.
        reservations={r['id']:r for r in a.get('special_events',[])}
        for slot in a['schedule']:
            if slot.get('special_request_id') in reservations:slot['node_id']=reservations[slot['special_request_id']]['node_id']
        for p in a['projects'].values():
            if p['status']=='active':p['due']=100
        with tempfile.TemporaryDirectory() as td:
            b=self.storage.compact(a,td)
            a=self.engine.close_quarter(a);b=self.engine.close_quarter(b)
            b=self.storage.compact(b,td)
            self.assertTrue(list((Path(td)/'기록보관').glob('1836Q4-*.json')))
            a=self.engine.begin_quarter(a);b=self.engine.begin_quarter(b)
            b=self.storage.compact(b,td)
            for key in ('countries','cash','factions','effects','modifiers','field_capacities','projects'):
                self.assertEqual(a[key],b[key],key)
            archived_draws=dict(b['draws'])
            for file in (Path(td)/'기록보관').glob('*.json'):
                data=json.loads(file.read_text());archived_draws.update(data.get('draws',{}))
                archived_draws.update(data.get('closed_quarter',{}).get('draws',{}))
            self.assertEqual(a['draws'],archived_draws)
            self.assertFalse(b['growth_accrual']);self.assertFalse(b['central_growth_accrual'])
            self.assertEqual(self.engine.opportunity_review(a),self.engine.opportunity_review(b))
            self.assertTrue(all(r['quarter']==4 for r in b['results']))

    def test_failed_save_keeps_old_state_and_retry_is_safe(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'실행원장.json';p.write_text(json.dumps(self.state,ensure_ascii=False))
            old=p.read_bytes();state=copy.deepcopy(self.state);state['revision']+=1
            original=self.engine.os.replace
            def fail_current(src,dst):
                if Path(dst)==p:raise OSError('test write failure')
                return original(src,dst)
            self.engine.os.replace=fail_current
            try:
                with self.assertRaises(OSError):self.engine.save_state(p,state,self.state['revision'])
            finally:self.engine.os.replace=original
            self.assertEqual(old,p.read_bytes())
            self.engine.save_state(p,state,self.state['revision'])
            self.assertEqual(state,self.engine.read_state(p))

    def test_completion_notice_survives_one_transition_without_archive_reads(self):
        renderer=module('표준출력')
        state=copy.deepcopy(self.state);q=state['quarter_index']
        person_id=next(iter(state['people']))
        record={'id':'test-completed-project','title':'검증 완료 사업','kind':'completion','quarter':q,'reporter_id':person_id,'speech':'완료 결과',
                'grade':'성공','die':12,'bonus':{'parts':{'검증 역량':0},'total':0},'final':12,'dc':11,'margin':1,
                'condition_met':True,'condition_reason':'검증 조건','status':'completed','changes':[],'deferred':[]}
        state['results']=[record];state['completion_reports']=[];state['settlements']=[];state['report_phase']='turn_start'
        with tempfile.TemporaryDirectory() as td:
            self.storage.read_quarter=lambda *args:self.fail('보고 중 과거 조회 금지')
            state=self.storage.compact(state,td)
            text=renderer.render_report(state)
            self.assertEqual(text.count('검증 완료 사업 — 완료판정'),1)
            self.assertLess(text.index('| 사업 | 상태 |'),text.index('사업 완료 보고'))
            state['quarter_index']=q+1;state['phase']='open'
            state=self.storage.compact(state,td)
            self.assertFalse(state['results'])
            text=renderer.render_report(state)
            self.assertEqual(text.count('검증 완료 사업 — 완료판정'),1)
            self.assertIn(renderer.quarter_label(q),text)
            state['quarter_index']=q+2
            state=self.storage.compact(state,td)
            self.assertFalse(state['completion_reports'])
            self.assertNotIn('검증 완료 사업 — 완료판정',renderer.render_report(state))

    def test_turn_start_sections_are_hidden_during_judgment(self):
        renderer=module('표준출력');state=copy.deepcopy(self.state)
        state['report_phase']='turn_start'
        # 정기정산은 턴 개시 모드에서만 보여야 한다.
        state['settlements']=[{'kind':'growth','quarter':state['quarter_index']}]
        self.assertIn('정기정산',renderer.render_report(state))
        state['report_phase']='judgment'
        text=renderer.render_report(state)
        self.assertNotIn('| 정기정산 |',text)
        self.assertNotIn('사업 완료 보고',text)
        # 표시 모드는 실제 판정 경로에서도 자동으로 전환된다.
        updated=self.engine.atomic(state,'resolve:test',lambda s:None)
        self.assertEqual(updated['report_phase'],'judgment')
        updated=self.engine.atomic(state,'begin',lambda s:None)
        self.assertEqual(updated['report_phase'],'turn_start')

    def test_push_footer_uses_verified_remote_commit_only(self):
        renderer=module('표준출력');commit='0123456789abcdef0123456789abcdef01234567'
        with tempfile.TemporaryDirectory() as td:
            renderer.write_views(self.state,td)
            renderer.BACKUP.verify=lambda repo:{'branch':'검증브랜치','commit':commit,'remote_head_matches':True}
            text=renderer.deliver_report(self.state,td)
            self.assertTrue(text.endswith('원격 push 확인: **검증브랜치** · 커밋 `'+commit+'`\n'))
            self.assertNotIn('원격 push 확인:',renderer.render_report(self.state))
            self.assertEqual(text,renderer.deliver_report(self.state,td,text))
            with self.assertRaises(ValueError):renderer.deliver_report(self.state,td,'본문 누락')
            def rejected(repo):raise ValueError('원격 불일치')
            renderer.BACKUP.verify=rejected
            with self.assertRaises(ValueError):renderer.deliver_report(self.state,td)

    def test_next_regions_are_read_only_and_precede_push_footer(self):
        renderer=module('표준출력');state=copy.deepcopy(self.state)
        state['rotation']=8;before=copy.deepcopy(state)
        self.assertEqual(renderer.next_region_names(state),['함경도','한성','경기도'])
        with tempfile.TemporaryDirectory() as td:
            renderer.write_views(state,td)
            renderer.BACKUP.verify=lambda repo:{'branch':'검증','commit':'abc1234'}
            text=renderer.deliver_report(state,td)
            self.assertIn('다음 턴 일반 지역 사건 예정: **함경도 · 한성 · 경기도**',text)
            self.assertLess(text.index('다음 턴 일반 지역 사건 예정:'),text.index('원격 push 확인:'))
        self.assertEqual(state,before)

    def test_report_does_not_reconstruct_past_factions(self):
        renderer=module('표준출력');s=copy.deepcopy(self.state)
        past={'id':'past-unusable','quarter':-1,'changes':None}
        s['results']=[past]+s['results']
        self.assertNotIn(past,renderer.report_results(s))
        text=renderer.render_report(s)
        self.assertNotIn('성장 기회 검토',text)


if __name__=='__main__':unittest.main()
