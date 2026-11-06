import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전시인력 import quarter,end_quarter,current
from 전쟁계획 import settle_front_battle,front_view

class ManpowerTests(unittest.TestCase):
    def setUp(self):
        self.s=load();self.p=next(p for p in self.s['projects'] if p.get('manpower'));self.f=self.p['fronts'][0]
    def test_opening_and_no_retroactive_recruitment(self):
        self.assertEqual(sum(f['manpower']['player'] for f in self.p['fronts']),496000)
        c=self.p['manpower']['countries']['player']
        self.assertEqual(c['home']+sum(x['count'] for x in c['transit']),54000)
        self.assertEqual(c['training'],60000)
        previous=copy.deepcopy(self.p);quarter(self.s);self.assertEqual(previous,self.p)
    def test_training_transport_and_blockade(self):
        self.s['period']['turn']=259;quarter(self.s)
        c=self.p['manpower']['countries']['player'];self.assertEqual(c['home'],54000)
        self.assertEqual(self.f['manpower']['player'],252000)
        self.f['manpower']['supply_connected']=False
        self.s['period']['turn']=260;quarter(self.s)
        self.assertEqual(self.f['manpower']['player'],252000)
        self.assertTrue(any(x['destination']=='front1' for x in c['transit']))
        self.f['manpower']['supply_connected']=True;self.s['period']['turn']=261;quarter(self.s)
        self.assertGreater(self.f['manpower']['player'],252000)
    def test_battle_conservation_and_advance(self):
        before={side:self.f['manpower'][side] for side in ('player','enemy')}
        historical=copy.deepcopy(self.f['defender_deployment'])
        tactic=dict(self.s['rules']['war_tactics']['profiles']['bold'],key='bold')
        settle_front_battle(self.s,self.p,self.f['id'],'대성공',tactic)
        self.assertEqual(len(self.f['completed_stages']),8)
        self.assertEqual(self.f['defender_deployment']['unavailable_personnel'],historical['unavailable_personnel'])
        for side in before:
            c=self.p['manpower']['countries'][side]
            self.assertEqual(before[side],self.f['manpower'][side]+c['permanent']+sum(x['count'] for x in c['recoveries']))
        self.assertEqual(self.f['manpower']['enemy'],sum(self.f['defender_deployment']['remaining_by_stage'].values())+self.f['manpower']['enemy_reserve'])
        end_quarter(self.s);snapshot=copy.deepcopy(self.p);end_quarter(self.s);self.assertEqual(snapshot,self.p)
    def test_reserve_does_not_exceed_supply_cap(self):
        self.f['manpower']['player']+=100000
        stage=self.f['stages'][len(self.f['completed_stages'])]
        self.assertEqual(current(front_view(self.p,self.f['id']),stage,'player'),196000)
    def test_recovery_no_duplication(self):
        tactic=dict(self.s['rules']['war_tactics']['profiles']['balanced'],key='balanced')
        settle_front_battle(self.s,self.p,self.f['id'],'실패',tactic)
        before=self.f['manpower']['player'];due=sum(x['count'] for x in self.p['manpower']['countries']['player']['recoveries'] if x['due']==260)
        # Disable new front arrivals to isolate recovery.
        for side in self.s['rules']['war_manpower']:
            if side in ('player','enemy'): self.s['rules']['war_manpower'][side]['allocation']={'home':self.s['rules']['war_manpower'][side]['trained']}
        for turn in (259,260):self.s['period']['turn']=turn;quarter(self.s)
        self.assertEqual(self.f['manpower']['player'],before+due)
        before=self.f['manpower']['player'];quarter(self.s);self.assertEqual(self.f['manpower']['player'],before)

    def test_six_quarters_preserve_all_personnel(self):
        opening={side:sum(f['manpower'][side] for f in self.p['fronts'])+sum(self.p['manpower']['countries'][side][k] for k in ('home','support','other_theater_new'))+sum(x['count'] for x in self.p['manpower']['countries'][side]['transit']) for side in ('player','enemy')}
        for turn in range(258,264):
            self.s['period']['turn']=turn;quarter(self.s);end_quarter(self.s)
            for side in ('player','enemy'):
                c=self.p['manpower']['countries'][side]
                total=sum(f['manpower'][side] for f in self.p['fronts'])+sum(c[k] for k in ('home','support','other_theater_new','permanent','training'))+sum(x['count'] for k in ('transit','recoveries') for x in c[k])
                self.assertEqual(total,opening[side]+c['recruited_total'])
                for f in self.p['fronts']:
                    if side=='enemy':self.assertEqual(f['manpower'][side],sum(f['defender_deployment']['remaining_by_stage'].values())+f['manpower']['enemy_reserve'])

if __name__=='__main__':unittest.main()
