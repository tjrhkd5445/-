import importlib.util
from pathlib import Path
import unittest

P=Path(__file__).resolve().parents[1]/'새게임5'
spec=importlib.util.spec_from_file_location('special',P/'특별사건.py');s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)


class SpecialEventTests(unittest.TestCase):
    def state(self):return {'quarter_index':0,'aviation_introduced':False,'countries':{'조선':{'nodes':{'한성':{}}}}}
    def request(self):return {'id':'대공방','quarter':1,'node_id':'한성','title':'한성 대공방 건설','field_ids':[16,21,22],'player_text':'다음턴에 한성 대공방 건설 특별사건'}
    def test_reserve_only_and_next_quarter_adds_extra_slot(self):
        state=self.state();s.reserve(state,self.request());self.assertEqual(state['special_events'][0]['status'],'queued')
        slots=[{'kind':'regional','id':str(i)} for i in range(3)]+[{'kind':'central','id':'central'}]
        self.assertEqual(len(s.attach_slots(state,slots)),4)
        state['quarter_index']=1;s.attach_slots(state,slots);state['schedule']=slots
        self.assertEqual(s.expected_slots(state),5)
        self.assertEqual(state['special_events'][0]['status'],'scheduled')
        s.finish_quarter(state);self.assertEqual(state['special_events'][0]['status'],'completed')
    def test_duplicate_and_unrequested_special_rejected(self):
        state=self.state();s.reserve(state,self.request())
        with self.assertRaises(ValueError):s.reserve(state,self.request())
        state['schedule']=[{'kind':'regional'}]*3+[{'kind':'central'},{'kind':'special','special_request_id':'fake'}]
        with self.assertRaises(ValueError):s.expected_slots(state)
    def test_retrospective_and_aviation_bypass_rejected(self):
        state=self.state();r=self.request();r['quarter']=0
        with self.assertRaises(ValueError):s.reserve(state,r)
        r=self.request();r['field_ids']=[16,21,31]
        with self.assertRaises(ValueError):s.reserve(state,r)

    def test_central_free_action_preserves_explicit_type_and_opponent(self):
        state=self.state();r=self.request();r.update(node_id=None,free_action=True,requested_type='actual_opposition',requested_opponent={'name':'풍양조씨파','faction':'풍양조씨파'},context_summary='다음 분기 총리와 전향 협의')
        s.reserve(state,r);self.assertNotIn('schedule',state)
        state['quarter_index']=1;slots=[];s.attach_slots(state,slots)
        self.assertIsNone(slots[0]['node_id'])
        self.assertTrue(slots[0]['free_action'])
        self.assertEqual(slots[0]['requested_type'],'actual_opposition')
        self.assertEqual(slots[0]['requested_opponent']['faction'],'풍양조씨파')
