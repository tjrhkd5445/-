import copy
import json
import tempfile
import unittest
from decimal import Decimal as D, localcontext
from pathlib import Path
from test_standard_runtime import e,r,event_payload,open_planned


class CentralGrowthTests(unittest.TestCase):
    def finish(self,s,first=False):
        for i,slot in enumerate(s['schedule']):
            p=event_payload(s,slot,cost=1 if first and i==0 else 0)
            if first and i==0:p['choices'][0]['growth_targets']=[{'country':'조선','scope':'central','score':'외교','reason':'외교 인력 교육'}]
            s=e.publish_event(s,p);s=e.resolve_event(s,p['id'],1)
        return s

    def test_full_year_partial_policy_effect_and_no_country_node_double_count(self):
        s=e.fresh_state('central')
        from unittest.mock import patch
        with patch.object(e,'apply_royal_outcome'):
            for q in range(4):
                s=open_planned(s);s=self.finish(s,first=q==0);s=e.close_quarter(s)
        self.assertEqual(s['countries']['조선']['central']['외교'],160)
        pp=sum((e.num(x['annual_pp']) for x in s['effects'] if x.get('scope')=='central'),D(0))
        self.assertNotEqual(pp,0)
        s=e.begin_quarter(s)
        self.assertEqual(s['countries']['조선']['central']['외교'],D(160)*(1+D('.01')+pp/100*D('.75')))
        self.assertEqual(s['countries']['조선']['central']['왕권'],D('120'))
        self.assertEqual(s['countries']['조선']['central']['공군'],0)
        for country in ['일본','청나라','프랑스','영국']:
            initial=next(x for x in e.load('1836외교군종추정.json')['countries'] if x['country']==country)['scores']
            for f in ['외교','육군','해군']:
                expected=e.num(initial[f]) # 외국은 1846년 경계 전 성장점수 동결
                self.assertAlmostEqual(e.num(s['countries'][country]['central'][f]),expected,places=20)
            self.assertNotIn('왕권',s['countries'][country]['central'])
        self.assertIn('중앙 점수 연간 성장률',r.render_scoreboard(s))
        self.assertIn('중앙',r.render_scoreboard(s))
        with self.assertRaises(ValueError):e.begin_quarter(s)

    def test_central_grade_table_multipliers_expiry_and_zero_air_gate(self):
        s=open_planned(e.fresh_state('central-grades'))
        c=event_payload(s,s['schedule'][0],cost=1)['choices'][0]
        c['growth_targets']=[{'country':'조선','scope':'central','score':'왕권','reason':'인사권 집행 기반 정비'}]
        c['economy_multiplier']='1.25'
        for grade,pp in [('초실패','-2'),('대실패','-.5'),('실패','0'),('성공','.5'),('대성공','2'),('초성공','3.5')]:
            branch=copy.deepcopy(s);changes=[];e.apply_growth(branch,c,grade,'effect',changes,[])
            expected=D(pp)*(D('1.25') if grade in e.SUCCESS else 1)
            if expected:
                effect=branch['effects'][0]
                self.assertEqual(e.num(effect['annual_pp']),expected)
                self.assertEqual(effect['node_id'],None)
                self.assertEqual(e.central_active_rate(branch,'조선','왕권',0),D(0))
                self.assertEqual(e.central_active_rate(branch,'조선','왕권',1),D(0))
                self.assertEqual(e.central_active_rate(branch,'조선','왕권',41),D(0))
                with self.assertRaises(ValueError):e.apply_growth(branch,c,grade,'effect-again',[],[])
            else:self.assertFalse(branch['effects'])
        c['growth_targets'][0]['score']='공군'
        with self.assertRaises(ValueError):e.apply_growth(s,c,'성공','air',[],[])
        for country in s['countries']:self.assertEqual(e.central_active_rate(s,country,'공군',0),0)

    def test_foreign_calibration_reconstructs_reference(self):
        rates=e.load('외국중앙성장률.json')
        for country in rates['countries']:
            for f,value in country['fields'].items():
                if 'score1836' not in value:
                    self.assertIn('proxy_country',value);self.assertGreaterEqual(D(value['annual_rate']),0);continue
                with localcontext() as ctx:
                    ctx.prec=40
                    after=D(value['score1836'])*(1+D(value['annual_rate']))**100
                self.assertAlmostEqual(after,D(value['score1936']),places=20)
        for country,field in [('미국','외교'),('독일','육군'),('일본','공군')]:
            with self.assertRaises(ValueError):e.GROWTH.foreign_central_base_rate(country,field)

    def test_existing_published_choices_activation_preserves_values_draws_and_save(self):
        s=open_planned(e.fresh_state('legacy-activation'))
        payload=event_payload(s,s['schedule'][0]);s=e.publish_event(s,payload)
        for key in ['central_growth_version','central_growth_start','central_opening','central_growth_accrual','central_growth_audit']:s.pop(key)
        before=copy.deepcopy(s)
        s=e.activate_central_growth(s)
        for key in ['cash','countries','draws','quarter_index','quarter_opening','effects']:self.assertEqual(s[key],before[key])
        old=before['events'][payload['id']];new=s['events'][payload['id']]
        self.assertEqual(old['choices'],new['choices']);self.assertEqual(old['bonuses'],new['bonuses'])
        with self.assertRaises(ValueError):e.activate_central_growth(s)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'state.json';e.save_state(path,s);restored=e.read_state(path)
            resolved=e.resolve_event(restored,payload['id'],1)
            self.assertEqual(resolved['results'][-1]['choice'],1)

if __name__=='__main__':unittest.main()
