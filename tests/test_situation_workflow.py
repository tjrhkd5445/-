import copy
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('situation_validator',Path(__file__).resolve().parents[1]/'새게임5/사건유형검수.py')
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

class SituationWorkflow(unittest.TestCase):
    def event(self):
        actor={'actor':'인수 담당자','interest':'인수 책임 확인','demand':'공동 검수','action':'인수 보류'}
        situation={'problem':'납품 견본과 규격의 해석 분쟁','context_basis':'기존 공방과 관청 인수 업무','fact_status':'검증용 가상 상황','stakes':'대금 지급 지연','stakeholders':[actor]}
        return dict(v.prepare_situation(situation),type='actual_opposition',type_reason='인수 보류 해소',stakeholder_review=[actor],opponent={'name':'인수 담당자','action':'인수 보류','failure_effect':'보류 지속'},choices=[{'response':{'action':'공동 재검수','burden':'양측 확인 시간','observable_result':'품목별 인수표'}}])
    def test_valid_new_and_legacy(self):
        event=self.event();self.assertTrue(v.validate_event(event,require_situation=True))
        for key in ('situation','situation_hash'):event.pop(key)
        self.assertTrue(v.validate_event(event))
        with self.assertRaises(ValueError):v.validate_event(event,require_situation=True)
    def test_type_or_choices_cannot_enter_first_stage(self):
        for key in ('type','choices'):
            situation=copy.deepcopy(self.event()['situation']);situation[key]='premature'
            with self.assertRaises(ValueError):v.prepare_situation(situation)
    def test_changed_situation_or_added_opponent_blocked(self):
        for mutate in (lambda e:e['situation'].update(problem='変更'),lambda e:e['opponent'].update(action='新たな阻止')):
            event=self.event();mutate(event)
            with self.assertRaises(ValueError):v.validate_event(event,require_situation=True)
    def test_response_requires_observable_result(self):
        event=self.event();event['choices'][0]['response'].pop('observable_result')
        with self.assertRaises(ValueError):v.validate_event(event,require_situation=True)
    def test_new_version_checked_on_render(self):
        event=self.event();event['type_validation_version']=2;event['situation_hash']='changed'
        with self.assertRaises(ValueError):v.validate_event(event)
