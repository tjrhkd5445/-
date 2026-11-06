import copy
import unittest
from types import SimpleNamespace
from test_standard_runtime import e

api=SimpleNamespace(**vars(e));m=e.dependency('인구정착보상')

class PopulationSettlementRewards(unittest.TestCase):
    def state(self):return e.fresh_state('population-standard')
    def event(self,s,mode='immediate',ids=None):
        ids=ids or [next(iter(s['countries']['조선']['nodes']))]
        c=dict(number=1,mode=mode,policy_id='settle-1',effect_review=dict(primary='population_inflow',reason='외부 귀환민 정착'),population_settlement=dict(node_ids=ids,source_country='청나라',source_basis='귀환 의사 확인',settlement_basis='확보된 거처'),growth_targets=[],effects_by_grade={g:[] for g in e.GRADES})
        if mode=='project':c['project_spec']=dict(project_type='objective',completion_effects_by_grade={g:[] for g in e.GRADES},result_speech={g:'정착 결과를 아뢰옵니다.' for g in e.GRADES},completion_dc=11,completion_field_ids=[1])
        return dict(id='settlement-event',choices=[c])
    def test_unspecified_foreign_source_and_no_capacity_cap(self):
        s=self.state();ev=self.event(s)
        ev['choices'][0]['population_settlement']={'node_ids':ev['choices'][0]['population_settlement']['node_ids']}
        c=m.prepare(s,ev,None,api)['choices'][0]
        self.assertEqual(c['population_reward']['source_country'],'국외')
        # 경로·수용 상한을 이후 지급 조건으로 추가하지 않는다.
        changed=copy.deepcopy(s);changed['diplomacy_registry']={'countries':{}}
        self.assertEqual(c,m.prepare(changed,{'id':ev['id'],'choices':[c]},None,api)['choices'][0])

    def test_immediate_percent_and_failure_zero(self):
        s=self.state();event=self.event(s);c=m.prepare(s,event,None,api)['choices'][0];pop=next(iter(s['countries']['조선']['nodes'].values()))['population']
        for grade,mult in [('성공',1),('대성공',2),('초성공',3)]:self.assertEqual(sum(x['delta'] for x in c['effects_by_grade'][grade]),pop*mult//1000)
        for grade in e.GRADES[:3]:self.assertEqual(c['effects_by_grade'][grade],[])
        self.assertEqual(c['cash_cost'],0)
    def test_multiple_nodes_use_mean_then_preserve_total(self):
        s=self.state();ids=list(s['countries']['조선']['nodes'])[:3]
        for i,nid in enumerate(ids):s['countries']['조선']['nodes'][nid]['population']=1000000+i
        c=m.prepare(s,self.event(s,ids=ids),None,api)['choices'][0]
        rows=c['effects_by_grade']['성공'];self.assertEqual([x['delta'] for x in rows],[333,333,334]);self.assertEqual(sum(x['delta'] for x in rows),1000)
    def test_project_terms_and_no_start_population(self):
        s=self.state();c=m.prepare(s,self.event(s,'project'),None,api)['choices'][0]
        self.assertEqual(c['cash_cost'],4);self.assertEqual(c['cost_profile'],'통합사업');self.assertEqual(c['project_spec']['duration'],dict(min=3,base=4,max=6));self.assertFalse(any(c['effects_by_grade'].values()))
        pop=next(iter(s['countries']['조선']['nodes'].values()))['population']
        for grade,mult in [('성공',1),('대성공',2),('초성공',3)]:self.assertEqual(sum(x['delta'] for x in c['project_spec']['completion_effects_by_grade'][grade]),pop*3*mult//1000)
    def test_economy_scales_cash_only(self):
        from decimal import Decimal
        s=self.state();s['economy']={'stage':2}
        c=m.prepare(s,self.event(s,'project'),None,api)['choices'][0]
        rows=copy.deepcopy(c['project_spec']['completion_effects_by_grade']);e.apply_cost_profile(c);e.price_choice(s,c)
        self.assertEqual(c['cash_cost'],Decimal(6));self.assertEqual(c['project_spec']['duration']['base'],4)
        self.assertEqual(c['project_spec']['completion_effects_by_grade'],rows)

    def test_snapshot_does_not_change_with_population(self):
        s=self.state();out=m.prepare(s,self.event(s),None,api)
        for n in s['countries']['조선']['nodes'].values():n['population']*=2
        self.assertEqual(out,m.prepare(s,out,None,api))
        bad=copy.deepcopy(out);bad['choices'][0]['effects_by_grade']['성공'][0]['delta']+=1
        with self.assertRaises(ValueError):m.prepare(s,bad,None,api)
    def test_construction_and_arbitrary_manual_rewards_rejected(self):
        s=self.state();ev=self.event(s,'project');ev['choices'][0]['project_spec']['project_type']='construction'
        with self.assertRaises(ValueError):m.prepare(s,ev,None,api)
        ev=self.event(s);ev['choices'][0]['effects_by_grade']['성공']=[dict(kind='population_inflow',delta=999)]
        with self.assertRaises(ValueError):m.prepare(s,ev,None,api)
    def test_delayed_completion_uses_frozen_success_once(self):
        s=self.state();ev=self.event(s,'project');c=m.prepare(s,ev,None,api)['choices'][0]
        p=dict(id='settle-project',title='귀환민 정착',status='delayed',auto_complete_quarter=s['quarter_index'],choice=c,completion_grade='실패',reporter_id=next(iter(s['people'])))
        # 자동 완료 경로의 비인구 후속 처리는 격리하여 인구 지급·중복을 검증한다.
        from unittest.mock import patch
        s['projects']={p['id']:p};before=sum(n['population'] for n in s['countries']['조선']['nodes'].values())
        original=e.dependency
        dummy=SimpleNamespace(deliver=lambda *a,**k:None,receive=lambda *a,**k:None,complete=lambda *a,**k:None)
        with patch.object(e,'dependency',side_effect=lambda name:dummy if name in ('군사자산','육군훈련','군역시범') else original(name)):
            e.finish_delayed_projects(s)
            after=sum(n['population'] for n in s['countries']['조선']['nodes'].values())
            e.finish_delayed_projects(s)
        self.assertEqual(after-before,c['population_reward']['success_total']);self.assertEqual(sum(n['population'] for n in s['countries']['조선']['nodes'].values()),after)

if __name__=='__main__':unittest.main()
