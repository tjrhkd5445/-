"""통합 노드·국가 합계·영토 귀속의 중복을 방지하는 데이터 계약 검사."""
import csv
import json
from collections import defaultdict
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]/'새게임5'

def load(year):
    return json.loads(((ROOT/'참고자료/1936비교' if year==1936 else ROOT)/f'{year}열강거점추정.json').read_text())


class OverseasTests(unittest.TestCase):
    def test_one_aggregate_and_no_component_level_scores(self):
        for year,total in [(1836,68),(1936,104)]:
            d=load(year)
            self.assertEqual(sum(len(c['nodes']) for c in d['countries']),total)
            for c in d['countries']:
                nodes=[n for n in c['nodes'] if n['node_type']=='overseas_aggregate']
                self.assertEqual(len(nodes),1)
                self.assertEqual(nodes[0]['name'],'해외영토')
                self.assertFalse(nodes[0]['component_level_scores_created'])
                for part in nodes[0]['components']:
                    self.assertNotIn('scores',part)

    def test_totals_and_csv_include_aggregate_exactly_once(self):
        for year in [1836,1936]:
            d=load(year)
            with ((ROOT/'참고자료/1936비교' if year==1936 else ROOT)/f'{year}열강거점점수표.csv').open() as fp:rows=list(csv.DictReader(fp))
            for c in d['countries']:
                group=[r for r in rows if r['국가']==c['country']]
                self.assertEqual(len(group),c['node_count'])
                for field in d['fields']:
                    self.assertEqual(c['totals'][field],c['domestic_totals'][field]+c['overseas_totals'][field])
                    self.assertEqual(sum(n['scores'][field] for n in c['nodes']),c['totals'][field])
                    self.assertEqual(sum(int(r[field]) for r in group),c['totals'][field])

    def test_territorial_shares_do_not_overlap(self):
        for year in [1836,1936]:
            shares=defaultdict(float)
            for c in load(year)['countries']:
                n=c['nodes'][-1]
                self.assertEqual(len({t['territory_id'] for t in n['components']}),len(n['components']))
                for t in n['components']:shares[t['territory_id']]+=t['aggregation_share']
            self.assertTrue(all(v==1 for v in shares.values()))
            if year==1936:self.assertEqual(shares['new_hebrides_condominium'],1)

    def test_chinese_recovery_excluded_from_japan(self):
        d={c['country']:c for c in load(1936)['countries']}
        china={t['territory_id'] for t in d['중국']['nodes'][-1]['components']}
        japan={t['territory_id'] for t in d['일본']['nodes'][-1]['components']}
        self.assertEqual(china,{'manchuria_excluding_kwantung','rehe','east_hebei','kwantung','taiwan_penghu'})
        self.assertFalse(china&japan)
        self.assertEqual(japan,{'korea_1936','south_sakhalin_1936','japan_south_seas_mandate'})
        uk={t['territory_id'] for t in d['영국']['nodes'][-1]['components']}
        self.assertIn('canada_dominion',uk)
        self.assertFalse(any('ireland' in k for k in uk))

    def test_zero_nodes_do_not_duplicate_existing_territory(self):
        for year,country in [(1836,'청나라'),(1936,'독일'),(1936,'소련')]:
            c=next(c for c in load(year)['countries'] if c['country']==country)
            self.assertFalse(c['nodes'][-1]['components'])
            self.assertTrue(all(v==0 for v in c['overseas_totals'].values()))
            self.assertEqual(c['totals'],c['domestic_totals'])

    def test_reference_scenario_does_not_activate_1936_countries(self):
        s=json.loads((ROOT/'시작설정.json').read_text())
        self.assertEqual(s['start_period']['year'],1836)
        self.assertFalse(s['historical_reference_files'][0]['apply_to_initial_state'])
        self.assertFalse(s['historical_reference_files'][0]['override_deferred_country_conditions'])
        for c in load(1836)['deferred_countries']:
            self.assertIsNone(c['nodes'])
            self.assertFalse(c['estimate_now'])
