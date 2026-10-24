import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from game_fixture import baseline_state
from 휴전협정 import sign,end_quarter

class Armistice(unittest.TestCase):
    def fixture(self):
        s=baseline_state();s['period']={'turn':266,'year':1936,'quarter':2,'phase':'선택 대기'}
        s['projects'].append({'id':'war-test','status':'패배','winner':'enemy','project_type':'war_campaign',
            'fronts':[{'id':'front1','label':'전쟁1','completed_stages':[1],'stages':[{'number':1,'objective':'확보 거점'},{'number':2,'objective':'미확보 거점'}]}]})
        s['current_events']=[{'id':'peace-test','war_project_id':'war-test'},{'id':'unrelated'}]
        s['scheduled_events']=[{'id':'peace-test','turn':266}];s['runtime']={'work_items':{'scheduled':[{'id':'peace-test'}]}}
        s['ledger']['turn266']={'judgments':[],'automatic':[],'events':[]};return s
    def test_sign_replaces_only_peace_and_keeps_military_results(self):
        s=self.fixture();old=copy.deepcopy(s);t=sign(s,'peace-test')
        self.assertEqual(s['peace_state']['status'],'휴전 중');self.assertEqual(s['projects'][-1]['status'],'패배')
        self.assertEqual(s['projects'][-1]['winner'],'enemy');self.assertEqual(s['national'],old['national'])
        self.assertEqual(s['ledger']['turn266']['judgments'],[])
        self.assertEqual([e['id'] for e in s['current_events']],['unrelated'])
        self.assertEqual([e['turn'] for e in s['scheduled_events']],[267,268])
        self.assertEqual(t['frontline_snapshot'][0]['secured_objectives'],['확보 거점'])
        self.assertIsNone(t['prisoner_counts']['중화민국'])
        self.assertEqual(sign(s,'peace-test'),t);self.assertEqual(len(s['scheduled_events']),2)
    def test_expiry_only_end_of_agreed_quarter_and_no_auto_war(self):
        s=self.fixture();sign(s,'peace-test')
        self.assertEqual(end_quarter(s),[]);s['period']['turn']=267;self.assertEqual(end_quarter(s),[])
        s['period']['turn']=268;r=end_quarter(s)
        self.assertFalse(r[0]['automatic_war']);self.assertEqual(s['peace_state']['status'],'휴전 만료·외교협의 대기')
        self.assertEqual(s['projects'][-1]['status'],'패배');self.assertEqual(end_quarter(s),[])

if __name__=='__main__':unittest.main()
