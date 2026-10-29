import copy
import unittest
from test_standard_runtime import e, open_planned, event_payload

class FreeProjectDeficitTests(unittest.TestCase):
    def test_free_project_can_start_without_increasing_existing_deficit(self):
        s=open_planned(e.fresh_state('free-deficit'))
        p=event_payload(s,s['schedule'][0],project=True,cost=0)
        p['type']='policy_competition';p.pop('opponent',None)
        for c in p['choices']:
            for g in e.GRADES[:3]:c['execution_by_grade'][g]='winner'
        p['choices'][0]['project_spec']['cash']={'min':0,'base':0,'max':0}
        s=e.publish_event(s,p)
        s['cash']=e.num('-1');s['authorized_cash_floor']='-1';s['policy_competition_overdrafts']={'previous':{'reason':'test'}}
        # 성공 주사위의 검증용 스냅샷. 실제 게임 난수는 변경하지 않는다.
        s['draws'][p['id']+':choice:1']={'sides':10,'value':10}
        out=e.resolve_event(s,p['id'],1)
        self.assertEqual(out['cash'],s['cash'])
        self.assertTrue(out['projects'])
        self.assertEqual(out['results'][-1]['cash_after'],s['cash'])

if __name__=='__main__':unittest.main()
