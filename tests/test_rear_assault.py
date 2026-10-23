import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 후방협공 import reserve_targets,record_capture


def front(ident,count,done):
    stages=[{'number':n,'objective':f'{ident}-{n}','forces':{'player':{'personnel':100,'ships':{},'aircraft':{},'tanks':1},'enemy':{'personnel':10,'ships':{},'aircraft':{},'tanks':0}}} for n in range(1,count+1)]
    return {'id':ident,'stages':stages,'completed_stages':list(range(1,done+1)),
            'manpower':{'enemy':10*(count-done),'player':100},'airfields':[],
            'defender_deployment':{'remaining_by_stage':{str(n):0 if n<=done else 10 for n in range(1,count+1)},
            'reinforcements_by_stage':{str(n):0 for n in range(1,count+1)},'initial_total':10*(count-done)},
            'basis_stage_links':{str(n):[{'front_id':ident,'stage':n}] for n in range(1,count+1)}}

class RearAssault(unittest.TestCase):
    def fixture(self):
        a,b=front('front3',7,4),front('front4',4,3)
        p={'status':'진행 중','fronts':[a,b],'convergence':{'rear_assault':{'enabled':True,'source_front':'front3','attacking_front':'front4'}}}
        return {'period':{'turn':265}},p,a,b
    def test_reserve_is_not_capture_and_preserves_personnel_and_unique_links(self):
        s,p,a,b=self.fixture();total=a['manpower']['enemy']+b['manpower']['enemy']
        rows=reserve_targets(s,p)
        self.assertEqual([r['source_stage'] for r in rows],[7]);self.assertEqual(len(a['stages']),6)
        self.assertEqual(b['stages'][4]['shared_origin']['stage'],7)
        self.assertEqual(a['completed_stages'],[1,2,3,4]);self.assertEqual(b['completed_stages'],[1,2,3])
        self.assertEqual(a['manpower']['enemy']+b['manpower']['enemy'],total)
        links=[(x['front_id'],x['stage']) for f in (a,b) for v in f['basis_stage_links'].values() for x in v]
        self.assertEqual(len(links),len(set(links)));self.assertEqual(len(links),11)
        self.assertEqual(reserve_targets(s,p),[])
    def test_overflow_captures_tail_and_continues_reverse(self):
        s,p,a,b=self.fixture();reserve_targets(s,p)
        b['completed_stages']=[1,2,3,4,5]
        self.assertEqual(record_capture(p,b,3,5,265)[0]['source_stage'],7)
        rows=reserve_targets(s,p)
        self.assertEqual([r['source_stage'] for r in rows],[6,5])
        self.assertEqual([st['shared_origin']['stage'] for st in b['stages'][4:]],[7,6,5])
        self.assertEqual(len(a['stages']),4)
    def test_front3_prior_capture_not_duplicated(self):
        s,p,a,b=self.fixture();reserve_targets(s,p)
        a['completed_stages']=[1,2,3,4,5,6];b['completed_stages']=[1,2,3,4,5]
        self.assertEqual(reserve_targets(s,p),[])
        self.assertEqual(len(b['stages']),5)
    def test_without_authorized_rule_no_changes(self):
        s,p,a,b=self.fixture();p['convergence']['rear_assault']['enabled']=False
        old=copy.deepcopy(p);self.assertEqual(reserve_targets(s,p),[]);self.assertEqual(p,old)

if __name__=='__main__':unittest.main()
