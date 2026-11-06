"""턴 시작 만기 판정·동일 턴 보고·지연 자동 완료·다음 턴 재표시 금지."""
import copy
import tempfile
import unittest
from unittest.mock import patch
from test_standard_runtime import e, r
import test_completion_conditions as fixture
import test_integrated_judgment as integrated_fixture


class CompletionTimingTests(unittest.TestCase):
    def ready(self, kind='objective'):
        s,pid,_=fixture.CompletionConditions().project(kind)
        s.update(phase='ready',quarter_index=2)
        p=s['projects'][pid];p['due']=2;p['completion_dc']=11;p['completion_bonus']['parts']={};p['completion_bonus']['total']=0
        return s,pid

    def test_success_is_resolved_once_at_start_before_events_and_snapshot(self):
        s,pid=self.ready();before=copy.deepcopy(s)
        with patch.object(e,'roll',side_effect=lambda state,key,sides:min(11,sides)) as roll:
            out=e.begin_quarter(s)
        self.assertEqual(s,before)
        self.assertEqual(out['projects'][pid]['status'],'completed')
        self.assertEqual(out['report_phase'],'turn_start')
        self.assertEqual(out['schedule'],[])
        self.assertEqual(sum(call.args[1].endswith(':completion') for call in roll.call_args_list),1)
        self.assertEqual(out['results'][-1]['quarter'],2)
        self.assertIn('완료판정 성공',r.render_report(out))
        count=len(out['results'])
        with patch.object(e,'roll',side_effect=AssertionError('중복 판정 금지')):e.complete_due_projects(out)
        self.assertEqual(len(out['results']),count)
        with self.assertRaisesRegex(ValueError,'이미 개시'):e.begin_quarter(out)
        with self.assertRaisesRegex(ValueError,'이미정산'):e.complete_project(out,pid)

    def test_failure_and_automatic_completion_are_reported_in_their_own_turns(self):
        for kind in ['objective','construction']:
            with self.subTest(kind=kind):
                s,pid=self.ready(kind)
                with patch.object(e,'roll',return_value=10):out=e.begin_quarter(s)
                self.assertEqual(out['projects'][pid]['status'],'delayed')
                self.assertIn('완료판정 실패',r.render_report(out))
                out.update(phase='ready',quarter_index=3)
                with patch.object(e,'roll',side_effect=AssertionError('자동 완료 재추첨 금지')):out=e.begin_quarter(out)
                text=r.render_report(out)
                self.assertEqual(out['projects'][pid]['status'],'completed')
                self.assertIn('보완 후 자동 완료' if kind=='objective' else '지연 후 자동 완공',text)
                self.assertNotIn('— 완료판정 실패',text)
                self.assertIn('판정 시점: 1836년 4분기',text)

    def test_not_due_project_is_left_unchanged(self):
        s,pid=self.ready();s['projects'][pid]['due']=3;before=copy.deepcopy(s['projects'][pid])
        with patch.object(e,'roll',side_effect=AssertionError('미만기 판정 금지')):out=e.begin_quarter(s)
        self.assertEqual(out['projects'][pid],before)

    def test_all_due_projects_run_in_stable_order(self):
        s,pid=self.ready();p=copy.deepcopy(s['projects'][pid]);p.update(id='aaa:project',due=1)
        p['choice']['policy_id']='other-project-policy'
        s['projects'][p['id']]=p
        with patch.object(e,'roll',side_effect=lambda state,key,sides:min(11,sides)):out=e.begin_quarter(s)
        ids=[x['id'] for x in out['results'] if x['kind']=='completion']
        self.assertEqual(ids,['aaa:project',pid])

    def test_failure_during_start_does_not_partially_commit_any_project(self):
        s,pid=self.ready();p=copy.deepcopy(s['projects'][pid]);p.update(id='zzz:project')
        p['rules_hash']='invalid';s['projects'][p['id']]=p;before=copy.deepcopy(s)
        with patch.object(e,'roll',side_effect=lambda state,key,sides:min(11,sides)):
            with self.assertRaisesRegex(ValueError,'완료 규정 변경'):e.begin_quarter(s)
        self.assertEqual(s,before)

    def test_old_next_quarter_delivery_flag_is_ignored_and_archived(self):
        s,pid=self.ready()
        with patch.object(e,'roll',side_effect=lambda state,key,sides:min(11,sides)):s=e.begin_quarter(s)
        record=copy.deepcopy(s['results'][-1])
        s.update(quarter_index=3,report_phase='turn_start')
        s['completion_reports']=[{'record':record,'report_through_quarter':3}]
        self.assertNotIn('완료판정 성공',r.render_report(s))
        with tempfile.TemporaryDirectory() as folder:
            out=e.dependency('기록보관').compact(s,folder)
        self.assertFalse(out['completion_reports'])

    def test_automatic_result_and_current_record_are_not_duplicated(self):
        s,pid=self.ready()
        with patch.object(e,'roll',side_effect=lambda state,key,sides:min(11,sides)):s=e.begin_quarter(s)
        s['completion_reports']=[{'record':copy.deepcopy(s['results'][-1]),'report_through_quarter':2}]
        self.assertEqual(r.render_report(s).count('— 완료판정 성공'),1)

    def test_integrated_snapshot_also_completes_at_turn_start(self):
        with patch.object(e,'dependency',e._production_dependency):
            setup=integrated_fixture.IntegratedJudgmentTests()
            s,ident=setup.publish(project=True)
            with patch.object(e,'roll',side_effect=setup.high):s=e.resolve_event(s,ident,1)
            pid=ident+':project';s.update(phase='ready',quarter_index=18);s['projects'][pid]['due']=18
            with patch.object(e,'roll',side_effect=setup.high):out=e.begin_quarter(s)
            result=out['results'][-1]
            self.assertEqual(result['relative_result']['version'],'integrated-v2')
            self.assertEqual(result['quarter'],18)
            self.assertEqual(out['projects'][pid]['status'],'completed')
            self.assertIn('완료판정',r.render_report(out))


if __name__=='__main__':unittest.main()
