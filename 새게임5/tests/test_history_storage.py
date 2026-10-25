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
        self.state=self.engine.read_state(ROOT/'실행원장.json')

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
        if self.state['quarter_index']!=3:self.skipTest('1836Q4 fixture')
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

    def test_report_does_not_reconstruct_past_factions(self):
        renderer=module('표준출력');s=copy.deepcopy(self.state)
        past={'id':'past-unusable','quarter':-1,'changes':None}
        s['results']=[past]+s['results']
        self.assertNotIn(past,renderer.report_results(s))
        text=renderer.render_report(s)
        self.assertNotIn('성장 기회 검토',text)


if __name__=='__main__':unittest.main()
