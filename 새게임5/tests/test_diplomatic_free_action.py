import copy
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('diplomatic_free_action',ROOT/'외교사건.py')
d=importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


class DiplomaticFreeActionTests(unittest.TestCase):
    def test_seven_candidates_are_executable_discussions_only_in_v2(self):
        ids={'ultimatum','force_demonstration','war_outbreak','formal_protest','explanation','compensation','trade_restriction'}
        for row in d.RULE['event_candidates_v2']:
            if row['id'] not in ids:
                continue
            self.assertTrue(row['free_action_discussion'])
            self.assertEqual(d.runtime_reasons(row),[])
            self.assertEqual(row['state_effects'],{})
        for row in d.RULE['candidates']:
            if row['id'] in ids:
                self.assertFalse(row.get('free_action_discussion',False))
                self.assertTrue(d.runtime_reasons(row))

    def fixture(self):
        row=next(r for r in d.RULE['event_candidates_v2'] if r['id']=='war_outbreak')
        selected=dict(country='프랑스',candidate_id=row['id'],rule=copy.deepcopy(row))
        slot=dict(id='slot',generation_stage='awaiting_diplomatic_action',drawn_type='actual_opposition',
                  field_ids=[128,104,102],reporter_id='reporter',situation={'problem':'상황','stakeholders':[]},
                  situation_hash='hash',diplomacy_selection=selected)
        return selected,slot

    def test_fixed_situation_and_opponent_country_are_preserved(self):
        selected,slot=self.fixture()
        event=d.hydrate_free_action(dict(id='event',slot_id='slot',choices=[]),slot)
        self.assertEqual(event['speech'],'상황')
        self.assertEqual(event['choices'],[])
        with self.assertRaises(ValueError):
            d.hydrate_free_action(dict(speech='다른 상황'),slot)
        state={'schedule':[dict(slot,diplomacy_selection_hash=d.signature(selected))]}
        event.update(type='actual_opposition',free_action=True,free_action_version=2,
                     opponent={'country':'프랑스'},choices=[{'number':1,'mode':'immediate'}])
        d.validate_publication(state,event)
        event['choices'].append({'number':2,'mode':'immediate'})
        with self.assertRaises(ValueError):
            d.validate_publication(state,event)

    def test_judgment_marks_result_pending_without_starting_war(self):
        selected,slot=self.fixture()
        state={'diplomacy_registry':{'active':{'프랑스:war_outbreak':{'event_id':'event'}},'history':[]},'quarter_index':1}
        event={'id':'event','diplomacy_selection':selected,'choices':[{'mode':'immediate'}]}
        record={'grade':'실패','changes':[]}
        d.on_resolution(state,event,record)
        self.assertEqual(record['diplomatic_result_implementation']['status'],'pending')
        self.assertEqual(record['changes'],[])
        self.assertEqual(state['diplomacy_registry']['active'],{})


if __name__=='__main__':
    unittest.main()
