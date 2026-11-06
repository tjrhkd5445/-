import copy
import importlib.util
import sys
import unittest
from decimal import Decimal
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def module(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

class RoyalPolicyTests(unittest.TestCase):
    def setUp(self):
        self.e=module('표준운영');self.policy=module('왕권정책')
    def test_all_grades_including_nonopposed_failure(self):
        for grade,rate in {**self.policy.RULE['success_by_grade'],**self.policy.RULE['failure_by_grade']}.items():
            for opposed in (False,True):
                state={'countries':{'조선':{'central':{'왕권':Decimal(200)}}}}
                changes=[]
                self.e.apply_royal_outcome(state,grade,changes,opposed=opposed,basis=200,event={'royal_outcome_rule':self.policy.RULE})
                self.assertEqual(state['countries']['조선']['central']['왕권'],Decimal(200)*(1+Decimal(rate)/100))
                self.assertEqual(len(changes),1)
    def test_existing_publication_keeps_previous_rates(self):
        s={'countries':{'조선':{'central':{'왕권':Decimal(200)}}}}
        self.e.apply_royal_outcome(s,'대성공',[],event={})
        rule=self.e.load('중앙성장규칙.json')['royal_outcome']
        delta=Decimal(str(rule.get('success_by_grade',{}).get('대성공',rule.get('success',1))))
        expected=Decimal(200)+(Decimal(200)*delta/100 if rule.get('mode')=='percent' else delta)
        self.assertEqual(s['countries']['조선']['central']['왕권'],expected)
        self.e.apply_royal_outcome(s,'실패',[],event={})
        self.assertEqual(s['countries']['조선']['central']['왕권'],expected)
    def test_publication_rejects_royal_inputs_and_growth(self):
        event={'choices':[{'basis':{'fields':['행정','교육']},'growth_targets':[]}]}
        out=self.policy.publication(event)
        self.assertNotIn('royal_outcome_rule',event)
        self.assertEqual(out['royal_outcome_rule']['version'],3)
        for key,value in [('basis',{'fields':['행정','왕권']}),('growth_targets',[{'score':'왕권'}]),('project_spec',{'completion_effects_by_grade':{'성공':[{'field':'왕권'}]}})]:
            bad=copy.deepcopy(event);bad['choices'][0][key]=value
            with self.assertRaises(ValueError):self.policy.publication(bad)
        bad=copy.deepcopy(event);bad['opponent']={'basis':{'fields':['행정','왕권']}}
        with self.assertRaises(ValueError):self.policy.publication(bad)
    def test_activation_stops_growth_and_preserves_score_and_publication(self):
        from types import SimpleNamespace
        state=self.e.fresh_state('royal-activation')
        state['effects'].append({'source_id':'royal-old','node_id':None,'field':'왕권','scope':'central','annual_pp':'2','start':0,'end':40,'country':'조선'})
        state['central_growth_accrual']['[1836,"조선","왕권"]']={'quarters':[0],'delta':Decimal(3)}
        before=copy.deepcopy(state)
        out=self.policy.activate(state,SimpleNamespace(**vars(self.e)))
        self.assertEqual(out['countries']['조선']['central']['왕권'],before['countries']['조선']['central']['왕권'])
        self.assertEqual(out['events'],before['events'])
        self.assertEqual(out['central_growth_accrual']['[1836,"조선","왕권"]']['delta'],0)
        self.assertEqual(len(out['royal_policy_activation']['stopped_effects']),1)
        self.assertEqual(state,before)
        with self.assertRaises(ValueError):self.policy.activate(out,SimpleNamespace(**vars(self.e)))

    def test_royal_growth_removed_but_palace_field_retained(self):
        self.assertNotIn('왕권',module('사건생성절차').growth_scores({'aviation_introduced':False},'central'))
        self.assertEqual(self.e.central_active_rate({},'조선','왕권',0),0)
        field=module('인물분야').FIELDS[109]
        self.assertEqual(field['growth_recommendations']['primary'],['행정'])
        self.assertEqual(field['name'],'궁정·의례·왕실사무')

if __name__=='__main__':unittest.main()
