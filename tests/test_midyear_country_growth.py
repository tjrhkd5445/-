import copy
import unittest
from test_standard_runtime import e

class MidyearCountryGrowthTests(unittest.TestCase):
    def state(self):
        s=e.fresh_state('midyear');s.pop('foreign_growth_schedule') # 기공개 연간 정산의 호환 경로 검증
        s['quarter_index']=4;s['started']=True
        s['countries']['러시아']=copy.deepcopy(s['countries']['프랑스']);s['countries']['러시아']['growth_start_quarter']=2
        for country,data in s['countries'].items():
            quarters=[2,3] if country=='러시아' else [0,1,2,3]
            for nid,node in data['nodes'].items():
                for field in e.LOCAL:s['growth_accrual'][e.canonical([1836,country,nid,field])]={'quarters':quarters[:],'delta':'2'}
            for field in data['central']:s['central_growth_accrual'][e.canonical([1836,country,field])]={'quarters':quarters[:],'delta':'0' if field=='공군' else '2'}
        e.refresh_views(s)
        return s
    def test_real_year_start_uses_only_recorded_post_registration_delta(self):
        s=self.state();nid=next(iter(s['countries']['러시아']['nodes']));before=e.num(s['countries']['러시아']['nodes'][nid]['scores']['행정']);central=e.num(s['countries']['러시아']['central']['외교'])
        out=e.begin_quarter(s)
        self.assertEqual(e.num(out['countries']['러시아']['nodes'][nid]['scores']['행정']),before+2)
        self.assertEqual(e.num(out['countries']['러시아']['central']['외교']),central+2)
        self.assertEqual(out['growth_accrual'][e.canonical([1836,'러시아',nid,'행정'])]['quarters'],[2,3])
    def test_missing_post_registration_and_original_country_quarters_still_block(self):
        for country in ('러시아','프랑스'):
            for central in (False,True):
                with self.subTest(country=country,central=central):
                    s=self.state();nid=next(iter(s['countries'][country]['nodes']));table=s['central_growth_accrual'] if central else s['growth_accrual'];key=e.canonical([1836,country,'외교'] if central else [1836,country,nid,'행정']);table[key]['quarters'].pop();before=copy.deepcopy(s)
                    with self.assertRaisesRegex(ValueError,'성장 노출분 누락'):e.begin_quarter(s)
                    self.assertEqual(s,before)
    def test_duplicate_or_pre_registration_exposure_is_rejected(self):
        for quarters in ([2,2,3],[0,1,2,3]):
            s=self.state();nid=next(iter(s['countries']['러시아']['nodes']));s['growth_accrual'][e.canonical([1836,'러시아',nid,'행정'])]['quarters']=quarters
            with self.assertRaisesRegex(ValueError,'성장 노출분 누락'):e.begin_quarter(s)
    def test_country_not_registered_during_year_gets_no_retroactive_growth(self):
        s=self.state();s['countries']['러시아']['growth_start_quarter']=4
        out=e.begin_quarter(s);self.assertEqual(out['countries']['러시아']['central'],s['countries']['러시아']['central'])

if __name__=='__main__':unittest.main()
