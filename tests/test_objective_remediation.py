"""목표형 완료 실패의 지연·자동 목표 달성·중복 지급 방지."""
import copy
import unittest
from unittest.mock import patch
from test_standard_runtime import e, r
import test_completion_conditions as fixtures
try:
    import test_initial_treaty_relation as treaty_fixtures
except ModuleNotFoundError as exc:
    if exc.name != 'test_initial_treaty_relation':raise
    treaty_fixtures = None


class ObjectiveRemediationTests(unittest.TestCase):
    def project(self):
        s, pid, _ = fixtures.CompletionConditions().project('objective')
        p=s['projects'][pid]
        p['choice']['project_spec']['completion_effects_by_grade']['성공']=[
            {'kind':'retire_negative_modifier','modifier_id':'joseon1836-modifier-11',
             'delta':0,'reason':'장부 누락의 지연 보완 완료'}]
        return s, pid

    def test_all_failure_grades_finish_once_after_delay_without_draw_or_rewards(self):
        for grade, delay in (('실패',1),('대실패',2),('초실패',3)):
            with self.subTest(grade=grade):
                s,pid=self.project()
                with patch.object(e,'grade',return_value=grade):out=e.complete_project(s,pid)
                p=out['projects'][pid]
                self.assertEqual(p['status'],'delayed')
                self.assertEqual(p['auto_complete_quarter'],s['quarter_index']+delay)
                self.assertTrue(any(m['id']=='joseon1836-modifier-11' for m in out['modifiers']))
                self.assertIn('보완 후 자동 완료 예정',r.result_block(out['results'][-1],out))
                if grade!='실패':self.assertTrue(any(float(x['annual_pp'])<0 for x in out['effects']))
                snapshot={k:copy.deepcopy(out[k]) for k in ('cash','draws','effects','opportunities')}
                out['quarter_index']=p['auto_complete_quarter']-1
                e.finish_delayed_projects(out)
                self.assertEqual(p['status'],'delayed')
                out['quarter_index']+=1
                count=len(out['results'])
                with patch.object(e,'roll',side_effect=AssertionError('재추첨 금지')),patch.object(e,'apply_growth',side_effect=AssertionError('추가 성장 금지')),patch.object(e,'register_component',side_effect=AssertionError('추가 역량 금지')):
                    e.finish_delayed_projects(out)
                    e.finish_delayed_projects(out)
                self.assertEqual(p['status'],'completed')
                self.assertEqual(p['completion_grade'],grade)
                self.assertFalse(any(m['id']=='joseon1836-modifier-11' for m in out['modifiers']))
                self.assertEqual(len(out['results']),count+1)
                for key,value in snapshot.items():self.assertEqual(out[key],value)
                self.assertIn('보완 후 자동 완료',r.result_block(out['results'][-1],out))

    def test_already_failed_project_is_not_restored(self):
        s,pid=self.project();s['projects'][pid]['status']='failed'
        before=copy.deepcopy(s);e.finish_delayed_projects(s)
        self.assertEqual(s,before)

    def test_delayed_objective_does_not_pay_success_cash_or_attitude_rewards(self):
        s,pid=self.project()
        s['projects'][pid]['choice']['project_spec']['completion_effects_by_grade']['성공'].extend([
            {'kind':'cash','delta':5,'reason':'성공 보상'},
            {'kind':'attitude','country':'일본','delta':1,'reason':'성공 태도 보상'}])
        with patch.object(e,'grade',return_value='실패'):out=e.complete_project(s,pid)
        cash,attitudes=out['cash'],copy.deepcopy(out['attitudes'])
        out['quarter_index']=out['projects'][pid]['auto_complete_quarter'];e.finish_delayed_projects(out)
        self.assertEqual(out['cash'],cash);self.assertEqual(out['attitudes'],attitudes)

    @unittest.skipIf(treaty_fixtures is None, '최초 수교 연동이 설치되지 않은 브랜치')
    def test_initial_treaty_forms_after_objective_remediation_without_new_attitude(self):
        s,c=treaty_fixtures.InitialTreatyRelation().setup_choice();c['number']=1;c['growth_targets']=[]
        p={'id':'project','source_event':'event','choice':c,'status':'delayed',
           'auto_complete_quarter':1,'completion_grade':'대실패','title':'조약 비준',
           'reporter_id':next(iter(s['people']))}
        s['projects']={'project':p}
        e.dependency('외교협력').on_resolution(s,{'id':'event','choices':[c]},{'adopted':1,'changes':[]},treaty_fixtures.api)
        e.dependency('외교협력').on_completion(s,p,'대실패',[],treaty_fixtures.api)
        self.assertEqual(s['diplomacy_registry']['promises']['project']['status'],'promised')
        s['quarter_index']=1
        e.finish_delayed_projects(s)
        self.assertEqual(s['diplomacy_registry']['countries']['영국']['relation'],'established')
        self.assertNotIn('영국',s['attitudes'])
        self.assertEqual(s['diplomacy_registry']['promises']['project']['status'],'formed')


if __name__=='__main__':unittest.main()
