import copy
import unittest
from types import SimpleNamespace
import test_project_types as fixture_module
module=fixture_module.module

class MilitaryAssetsTests(unittest.TestCase):
    def setUp(self):
        fixture=fixture_module.ProjectTypesTests();fixture.setUp()
        self.e=fixture.m;self.s=fixture.state;self.pid=fixture.pid
        self.m=module('군사자산');self.p=self.s['projects'][self.pid]
        c=self.p['choice'];c['effect_review']={'primary':'military_asset'}
        c['effects_by_grade']={g:[] for g in self.e.GRADES}
        c['project_spec']['military_asset']={
            'origin_node_id':next(iter(self.s['countries']['조선']['nodes'])),'kind':'personnel','operation':'new','quantity':100,'model':'기존 보병',
            'technology_basis':'기존 병종','budget_basis':'최대 200명 훈련 비용 포함',
            'service_basis':'편제와 장비 확보','service_ready':True,
            'unit_annual_upkeep':self.e.FINANCE.military_annual_cost(1,{}),
            'resources':[{'id':k,'kind':k,'capacity':200,'per_unit':1,'reusable':k=='production','basis':'확인된 가용량'} for k in ('labor','material','production')]}
        self.ns=SimpleNamespace(**vars(self.e))
        self.m.reserve(self.s,self.p,self.ns)

    def complete(self,die):
        self.e.roll=lambda s,k,sides:die
        return self.e.complete_project(self.s,self.pid,condition_met=True,reason='훈련·편제 검수 완료')

    def test_completion_grade_quantity_and_upkeep(self):
        for die,qty in ((11,100),(16,200),(20,200)):
            with self.subTest(die=die):
                state=self.complete(die)
                self.assertEqual(state['army']['personnel']-self.s['army']['personnel'],qty)
                self.assertEqual(state['military_assets'][self.pid]['quantity'],qty)
                self.assertEqual(state['military_resource_pools']['labor']['used'],qty)
                self.assertEqual(state['military_resource_pools']['labor']['reserved'],0)
                text=module('표준출력').changes_text(state['results'][-1])
                self.assertIn(str(qty)+' 인수',text)
                with self.assertRaises(ValueError):self.m.deliver(state,state['projects'][self.pid],'성공',[])

    def test_failure_delays_then_delivers_base_quantity_once(self):
        state=self.complete(6)
        self.assertNotIn('military_assets',state)
        state['quarter_index']=state['projects'][self.pid]['auto_complete_quarter']
        self.e.finish_delayed_projects(state)
        self.assertEqual(state['military_assets'][self.pid]['quantity'],100)
        self.e.finish_delayed_projects(state)
        self.assertEqual(state['army']['personnel']-self.s['army']['personnel'],100)

    def test_reservation_prevents_concurrent_overcommit(self):
        other=copy.deepcopy(self.p);other['id']='other';other.pop('military_reservation')
        with self.assertRaisesRegex(ValueError,'중복 예약'):self.m.reserve(self.s,other,self.ns)

    def test_repair_and_early_aircraft_rejected(self):
        state=copy.deepcopy(self.s)
        for change in ({'operation':'repair'},{'kind':'aircraft'}):
            c=copy.deepcopy(self.p['choice']);c['project_spec']['military_asset'].update(change)
            with self.assertRaises(ValueError):self.m.validate(state,c,self.ns)

    def test_ship_delivery_and_crew_validation(self):
        state=copy.deepcopy(self.s);state['military_resource_pools']={};c=copy.deepcopy(self.p['choice']);spec=c['project_spec']['military_asset']
        spec.update(kind='ship',model=next(iter(state['ships'])),quantity=1)
        spec['unit_annual_upkeep']=self.e.FINANCE.military_annual_cost(0,{spec['model']:1})
        with self.assertRaisesRegex(ValueError,'승조'):self.m.validate(state,c,self.ns)
        spec['resources'].append({'id':'crew','kind':'crew','capacity':200,'per_unit':1,'reusable':False,'basis':'기존 승조인력'})
        p={'id':'ship','choice':c,'status':'completed'}
        self.m.reserve(state,p,self.ns);before=state['ships'][spec['model']]
        self.m.deliver(state,p,'대성공',[])
        self.assertEqual(state['ships'][spec['model']],before+2)

if __name__=='__main__':unittest.main()
