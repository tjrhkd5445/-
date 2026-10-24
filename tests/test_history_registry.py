import copy,json,sys,tempfile,unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'규정집'/'이전게임참고'/'실행코드'))
sys.path.insert(0,str(ROOT/'outputs'))
from 게임자료 import RecoveryRequired
from 역사후보조회 import candidates,REGISTRY

class HistoryRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(REGISTRY.read_text())
        cls.events={e['id']:e for e in cls.data['events']}

    def test_entire_range_and_exact_index(self):
        d=self.data
        self.assertEqual((d['start'],d['end']),('1836Q1','1945Q4'))
        self.assertEqual([(q['year'],q['quarter']) for q in d['quarters']],[(y,q) for y in range(1836,1946) for q in range(1,5)])
        indexed=[]
        for q in d['quarters']:
            rows=candidates(q['year'],q['quarter']);ids=q['event_ids']+q['annual_review_ids']
            self.assertEqual({e['id'] for e in rows},set(ids));indexed+=ids
        self.assertCountEqual(indexed,self.events)
        self.assertEqual(len(self.events),len(d['events']))
        self.assertEqual(d['research']['candidate_count'],len(self.events))

    def test_sources_dates_and_relevance(self):
        sources={s['id']:s for s in self.data['research']['sources']}
        for e in self.events.values():
            with self.subTest(event=e['title']):
                self.assertTrue(e['summary']);self.assertTrue(e['evidence'])
                self.assertIn(e['relevance']['scope'],['조선 내부','동아시아','세계체제'])
                self.assertTrue(e['relevance']['impact_channels']);self.assertTrue(e['relevance']['reason']);self.assertTrue(e['adaptation_checks'])
                self.assertIn('자동 적용하지 않는다',e['game_use'])
                for ref in e['evidence']:
                    self.assertIn(ref['source_id'],sources);self.assertTrue(ref.get('excerpt') or ref.get('supports'))
                if e['quarter'] is None:
                    self.assertEqual(e['date_precision'],'year');self.assertTrue(e['review_only']);self.assertIn('분기 미확정',e['timing_policy'])
                else:
                    self.assertEqual((int(e['date'][5:7])-1)//3+1,e['quarter']);self.assertEqual(int(e['date'][:4]),e['year'])
                    if len(e['date'])==10:date.fromisoformat(e['date'])
                    if 'date_end' in e:self.assertGreaterEqual(e['date_end'],e['date'])

    def test_annual_candidates_are_review_only(self):
        rows=candidates(1841,1)
        self.assertTrue(any(e['title']=='헌종 친정 개시' and e['review_only'] and e['quarter'] is None for e in rows))
        self.assertFalse(candidates(1841,1,include_annual_review=False))
        self.assertFalse(any(e['title']=='헌종 친정 개시' for e in candidates(1841,2)))

    def test_engine_rejects_annual_review_as_quarterly_event(self):
        from 턴공통 import validate_events
        state=json.loads((ROOT/'이전게임보관자료/outputs/판정기준.json').read_text())
        event=copy.deepcopy(next(e for e in state['current_events'] if e.get('event_kind')=='history'))
        event.pop('capacity_contract',None)
        state['period'].update(year=1836,quarter=1)
        event['history_candidate_id']=candidates(1836,1)[0]['id']
        validate_events(state,[event])
        state['period'].update(year=1841)
        event['history_candidate_id']=next(e['id'] for e in candidates(1841,1) if e.get('review_only'))
        with self.assertRaisesRegex(ValueError,'해당분기 등록 역사후보'):
            validate_events(state,[event])

    def test_no_network_and_range_limits(self):
        with patch('urllib.request.urlopen',side_effect=AssertionError('게임 중 웹조회 금지')):
            rows=candidates(1836,1)
            self.assertEqual([r['title'] for r in rows],['모방 신부 조선 입국'])
            self.assertTrue(all('evidence' not in r for r in rows))
            self.assertTrue(all('evidence' in r for r in candidates(1836,1,include_evidence=True)))
            self.assertEqual(candidates(1838,1),[])
        for y,q in [(1835,4),(1946,1)]:
            with self.assertRaises(RecoveryRequired):candidates(y,q)
        for y,q in [(1836,0),(1836,5),(True,1)]:
            with self.assertRaises(ValueError):candidates(y,q)

    def test_corrected_calendars_and_representative_dates(self):
        by_title={e['title']:e for e in self.events.values()}
        for title,dt in [('고종 즉위와 대원군 집권','1864-01-21'),('철종 즉위','1849-07-28'),('통리기무아문 설치','1881-01'),('고부 농민봉기','1894-02-15'),('강화도조약 체결','1876-02-27'),('카이로선언 발표','1943-12-01'),('소련의 대일전 참전','1945-08-09')]:
            self.assertEqual(by_title[title]['date'],dt)
        self.assertIn('original_date',by_title['고종 즉위와 대원군 집권'])

    def test_unrelated_old_candidates_excluded_and_world_wars_kept(self):
        titles={e['title'] for e in self.events.values()}
        for title in ['차코 전쟁 본격화','오스트리아 내전 발발','중수소 발견','나일론 특허','실용 헬리콥터 초기 비행']:
            self.assertNotIn(title,titles);self.assertTrue(any(e['title']==title for e in self.data['research']['excluded_candidates']))
        for title in ['제1차 세계대전 발발','독일의 폴란드 침공','세계대공황','청일전쟁 발발','러일전쟁 발발']:
            self.assertIn(title,titles)

    def test_dangling_and_wrong_quarter_indices_blocked(self):
        d=copy.deepcopy(self.data)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'registry.json';d['quarters'][0]['event_ids'].append('missing');p.write_text(json.dumps(d))
            with self.assertRaises(RecoveryRequired):candidates(1836,1,path=p)
            d['quarters'][0]['event_ids']=[next(e['id'] for e in d['events'] if e['year']==1945)];p.write_text(json.dumps(d))
            with self.assertRaises(RecoveryRequired):candidates(1836,1,path=p)

    def test_legacy_path_special_registry_and_current_policy(self):
        legacy=ROOT/'이전게임보관자료/outputs/역사사건-1912Q2-1945Q4.json'
        self.assertEqual(legacy.resolve(),REGISTRY.resolve())
        special=json.loads((ROOT/'outputs/1차세계대전-특별역사사전자료.json').read_text())
        self.assertEqual(special['registry_file'],REGISTRY.name);self.assertTrue(special['event_ids'])
        self.assertTrue(all(eid in self.events and 1914<=self.events[eid]['year']<=1918 for eid in special['event_ids']))
        state=json.loads((ROOT/'이전게임보관자료/outputs/판정기준.json').read_text());policy=state['rules']['history_candidate_registry']
        self.assertEqual(policy['start'],'1836Q1');self.assertEqual(policy['candidate_count'],len(self.events))
        self.assertFalse(policy['runtime_network']);self.assertTrue(policy['registered_candidates_only']);self.assertFalse(policy['next_turn_advanced'])

if __name__=='__main__':unittest.main()
