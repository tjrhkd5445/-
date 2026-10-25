import unittest
from test_standard_runtime import e
class RequestedRegional(unittest.TestCase):
 def test_request_uses_one_of_three_regions_without_duplication(self):
  s=e.fresh_state();s['quarter_index']=6;s['started']=True;s=e.begin_quarter(s)
  s['player_event_requests']=[{'id':'port','title':'제물포','target_quarter':6,'node_id':'joseon-node-02','regional_field_ids':[17,18,21],'player_text':'경기 지역에 제물포 항만 사건 추가'}]
  s=e.plan_quarter(s,[]);regions=[x for x in s['schedule'] if x['kind']=='regional']
  self.assertEqual(len(regions),3);self.assertEqual(len({x['node_id'] for x in regions}),3)
  self.assertEqual(regions[0]['field_ids'],[17,18,21]);self.assertEqual(regions[0]['node_id'],'joseon-node-02')
 def test_invalid_aviation_request_rejected(self):
  s=e.fresh_state();s['quarter_index']=6;s['started']=True;s=e.begin_quarter(s)
  s['player_event_requests']=[{'id':'port','title':'제물포','target_quarter':6,'node_id':'joseon-node-02','regional_field_ids':[17,18,31]}]
  with self.assertRaises(ValueError):e.plan_quarter(s,[])
