import copy
import unittest
from types import SimpleNamespace
from test_standard_runtime import e

api=SimpleNamespace(**vars(e))
m=e.dependency('외교협력')

class InitialTreatyRelation(unittest.TestCase):
    def setup_choice(self):
        s=e.fresh_state('initial-treaty')
        s=e.dependency('외교사건').update(s,{'country':'영국','facts':{'appeared':True,'contact':True},'player_text':'영국 전권대표와 교섭'},api)
        s['schedule']=[{'id':'special','kind':'special'}]
        spec={'country':'영국','collection':'treaties','operation':'create','initial_relation':True,'initial_basis':'완료 성공 이후 수교','facts':{'relation':'established'},'record':{'id':'uk-treaty','name':'조영 조약','type':'수교·통상','terms':'협의한 조약','end_quarter':None}}
        choice={'mode':'project','project_spec':{'project_type':'objective','completion_effects_by_grade':{g:[] for g in e.GRADES}},'effects_by_grade':{g:[] for g in e.GRADES},'effect_review':{'primary':'growth'},'cooperation_spec':spec}
        m.prepare_choice(s,choice,{'slot_id':'special'},api)
        return s,choice
    def test_start_only_promises_and_success_establishes_without_attitude(self):
        s,c=self.setup_choice();p={'id':'project','source_event':'event','choice':c};s['projects']={'project':p}
        c['number']=1;event={'id':'event','choices':[c]};result={'adopted':1,'changes':[]}
        m.on_resolution(s,event,result,api)
        self.assertNotEqual(s['diplomacy_registry']['countries']['영국']['relation'],'established')
        m.on_completion(s,p,'성공',[],api)
        self.assertEqual(s['diplomacy_registry']['countries']['영국']['relation'],'established')
        self.assertNotIn('영국',s['attitudes'])
        self.assertEqual(s['diplomacy_registry']['promises']['project']['status'],'formed')
    def test_failure_does_not_establish(self):
        s,c=self.setup_choice();c['number']=1;p={'id':'project','source_event':'event','choice':c};s['projects']={'project':p}
        m.on_resolution(s,{'id':'event','choices':[c]},{'adopted':1,'changes':[]},api)
        m.on_completion(s,p,'실패',[],api)
        self.assertNotEqual(s['diplomacy_registry']['countries']['영국']['relation'],'established')
        self.assertNotIn('영국',s['attitudes'])
    def test_reject_immediate_ordinary_and_extra_facts(self):
        s,c=self.setup_choice()
        bad=copy.deepcopy(c);bad['mode']='immediate'
        with self.assertRaises(ValueError):m.prepare_choice(s,bad,{'slot_id':'special'},api)
        with self.assertRaises(ValueError):m.prepare_choice(s,c,{'slot_id':'ordinary'},api)
        bad=copy.deepcopy(c);bad['cooperation_spec']['facts']['trade_active']=True
        with self.assertRaises(ValueError):m.prepare_choice(s,bad,{'slot_id':'special'},api)
