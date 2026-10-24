import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('event_links',ROOT/'새게임5/사건성장연결.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)


class EventGrowthLinkTests(unittest.TestCase):
    def test_all_32_have_recommendations_and_cover_all_scores(self):
        self.assertEqual(set(g.FIELDS),set(range(1,33)))
        linked=set()
        for event in g.FIELDS.values():
            self.assertTrue(event['growth_recommendations']['primary'])
            for scores in event['growth_recommendations'].values():linked.update(scores)
        self.assertEqual(linked,set(g.POLICY['local_scores']+g.POLICY['central_scores']))

    def test_tax_event_can_reward_only_unlisted_education(self):
        target={'score':'교육','scope':'node','node_id':'조선-한성','reason':'세무 실무자를 교육하는 학교 설치'}
        result=g.validate_growth_targets([20],[target])
        self.assertEqual(len(result),1)
        self.assertFalse(result[0]['recommended'])
        self.assertEqual(result[0]['growth_route'],'local_growth_v2')
        public={'score':'민심','scope':'node','node_id':'조선-전라','reason':'불공정한 징수 이의신청 창구 개선'}
        self.assertEqual(len(g.validate_growth_targets([20],[public])),1)

    def test_all_unlisted_score_combinations_are_permitted_with_scope(self):
        for i in g.FIELDS:
            for score in g.POLICY['local_scores']+g.POLICY['central_scores']:
                target={'score':score,'scope':'node' if score in g.POLICY['local_scores'] else 'central','reason':'사전 공개한 행동과 실제 성과의 근거'}
                if target['scope']=='node':target['node_id']='조선-한성'
                self.assertEqual(len(g.validate_growth_targets([i],[target],aviation_introduced=True)),1)

    def test_scope_reason_duplicates_and_aviation_gate(self):
        air={'score':'공군','scope':'central','reason':'항공 훈련'}
        for ids,targets in [([31],[]),([20],[air]),([0],[]),([True],[])]:
            with self.assertRaises(ValueError):g.validate_growth_targets(ids,targets)
        self.assertEqual(g.validate_growth_targets([31],[air],aviation_introduced=True)[0]['growth_route'],'central_separate_rules')
        target={'score':'재정','scope':'node','node_id':'한성','reason':'회계 체계 정비'}
        for bad in [dict(target,reason=''),dict(target,scope='central'),dict(target,score='현금')]:
            with self.assertRaises(ValueError):g.validate_growth_targets([20],[bad])
        with self.assertRaises(ValueError):g.validate_growth_targets([20],[target,target])
        self.assertEqual(g.validate_growth_targets([20],[]),[])
