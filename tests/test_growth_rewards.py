import importlib.util
import json
from pathlib import Path
from decimal import Decimal as D, localcontext
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('reward_growth',ROOT/'새게임5/성장률계산.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)


class RewardTests(unittest.TestCase):
    def test_long_minimum_exceeds_short_maximum_and_means(self):
        self.assertGreater(g.reward_multiplier('성공','장기4~6',1),g.reward_multiplier('성공','장기1~3',4))
        self.assertGreater(g.reward_multiplier('성공','장기7이상',1),g.reward_multiplier('성공','장기4~6',6))
        for kind,n,mean in [('장기1~3',4,'1.125'),('장기4~6',6,'1.375'),('장기7이상',8,'1.725')]:
            self.assertEqual(sum(g.reward_multiplier('대성공',kind,i) for i in range(1,n+1))/n,D(mean))

    def test_failure_unscaled_and_effect_integrated(self):
        for grade in ['실패','대실패','초실패']:
            effect=g.make_effect('x','a','산업',grade,0,reward_kind='장기7이상',extra_burden='1.5')
            self.assertEqual(D(effect['annual_pp']),D(g.RULE['fields']['산업'][grade]))
        effect=g.make_effect('x','a','산업','대성공',0,reward_kind='장기7이상',die_result=1)
        self.assertEqual(D(effect['annual_pp']),D('4.588'))
        self.assertEqual(g.grow_quarter(100,'a','산업',1,[effect])['annual_rate'],D('.05588'))
        with self.assertRaises(ValueError):g.reward_multiplier('성공','장기1~3',0)
        with self.assertRaises(ValueError):g.reward_multiplier('성공','장기1~3')
        with self.assertRaises(ValueError):g.reward_multiplier('성공','무료즉시',extra_burden=2)

    def test_opportunity_failure_and_duplicate_targets(self):
        target={'node_id':'a','field':'산업'}
        record={'opportunity_id':'p-complete','grade':'실패','targets':[target,target]}
        self.assertEqual(g.opportunity_counts([record])[('a','산업')],{'opportunities':1,'successes':0})
        with self.assertRaises(ValueError):g.opportunity_counts([record,record])
        priorities=g.opportunity_priorities(['a','b'],[record])
        self.assertEqual(len(priorities),20)
        self.assertEqual(priorities[0]['opportunities'],0)
        self.assertEqual(priorities[-1]['opportunities'],1)

    def test_foreign_rate_reconstructs_common_sample_not_territory_acquisition(self):
        foreign=json.loads((ROOT/'새게임5/외국성장률.json').read_text())
        for country in foreign['countries']:
            for field,values in country['fields'].items():
                rate=g.foreign_base_rate(country['country'],field)
                with localcontext() as ctx:
                    ctx.prec=40
                    reconstructed=D(values['sample1836'])*(1+rate)**100
                self.assertAlmostEqual(reconstructed,D(values['sample1936']),places=20)
        for country in ['미국','독일','소련']:
            with self.assertRaises(ValueError):g.foreign_base_rate(country,'산업')
        self.assertTrue(all('해외' not in ident for c in foreign['countries'] for ident in c['sample1836']))
