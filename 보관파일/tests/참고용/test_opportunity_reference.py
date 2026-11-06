import importlib.util
from pathlib import Path
import unittest
p=Path(__file__).resolve().parents[2]/'새게임5/참고자료/구규칙/성장참고계산.py'
spec=importlib.util.spec_from_file_location('old_opportunities',p)
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)

class OpportunityReferenceTests(unittest.TestCase):
    def test_opportunity_failure_and_duplicate_targets(self):
        target={'node_id':'a','field':'산업'}
        record={'opportunity_id':'p-complete','grade':'실패','targets':[target,target]}
        self.assertEqual(g.opportunity_counts([record])[('a','산업')],{'opportunities':1,'successes':0})
        with self.assertRaises(ValueError):g.opportunity_counts([record,record])
        priorities=g.opportunity_priorities(['a','b'],[record])
        self.assertEqual(len(priorities),20)
        self.assertEqual(priorities[0]['opportunities'],0)
        self.assertEqual(priorities[-1]['opportunities'],1)
