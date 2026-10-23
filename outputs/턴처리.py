#!/usr/bin/env python3
"""구조화된 사건·명령을 공통 코드로 처리. 실제 사건 작성은1회, 판정·저장·출력은 재사용."""
import argparse,copy,json,os,secrets,tempfile
from contextlib import contextmanager
from pathlib import Path
from 게임자료 import load,save,digest,RecoveryRequired
from 턴공통 import Draws,next_period,period_label,state_fingerprint,current_work_items,automatic_settlements,cleanup_retention,validate_events,validate_actions,evaluate_case

class TurnProcessor:
    def __init__(self,root=None):self.root=Path(root) if root else Path(__file__).resolve().parent
    def load(self):return load(self.root/'현재 사용 폴더'/'판정기준.json')
    def save(self,state):save(state,self.root/'현재 사용 폴더'/'판정기준.json')
    @contextmanager
    def locked(self):
        import fcntl
        path=Path(tempfile.gettempdir())/('game-turn-'+digest(str(self.root.resolve()))[:16]+'.lock')
        with path.open('a') as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            try:yield
            finally:fcntl.flock(f,fcntl.LOCK_UN)
    def _check(self,state,judgments=None):
        from 경량검수 import inspect
        errors=inspect(state=state,stage='judgment',judgments=judgments or [])
        if errors:raise ValueError('공통 검수: '+' / '.join(errors))
    def _documents(self,state,modifiers=False):
        from 사람용문서출력 import export
        docs=['점수표.md']+(['보정치.md'] if modifiers else [])
        try:
            changed=export(state,docs,root=self.root)
            from 전쟁문서 import export as export_wars
            return changed+export_wars(state,self.root)
        except Exception:
            state.setdefault('runtime',{})['documents_pending']=docs;self.save(state)
            raise RuntimeError('원장 저장 완료·사람용 문서 출력 미완료. sync만 재실행하면 됩니다.')
    def sync(self):
        with self.locked():
            s=self.load();docs=s.get('runtime',{}).get('documents_pending',['점수표.md'])
            from 사람용문서출력 import export
            result=export(s,docs,root=self.root)
            from 전쟁문서 import export as export_wars
            result+=export_wars(s,self.root)
            if s.get('runtime',{}).pop('documents_pending',None):self.save(s)
            return result
    def review_projects(self,payload):
        """조건/활동범위가 바뀐 사업만 기존 명시목록으로1회 재검토한다."""
        from 사업보정재사용 import remember
        from 보정공통 import normalize_reviews
        with self.locked():
            s=self.load();ids=[]
            for item in payload['projects']:
                p=next(p for p in s['projects'] if p['id']==item['id'])
                reviews=normalize_reviews(s,item['reviews'])
                if {x['keyword'] for x in reviews}!=set(p.get('player_named_bonuses',[])):raise ValueError('사업에 저장된 명시 역량만 재검토 가능')
                if not item.get('assessment'):raise ValueError('변경된 조건의 검토 근거 필요')
                p.pop('bonus_conditions_changed',None);remember(s,p,reviews);ids.append(p['id'])
            self.save(s);return {'status':'사업 적용판단 갱신','ids':ids}
    def declare_war(self,payload):
        from 전쟁계획 import declare
        with self.locked():
            s=self.load()
            if s['period']['turn']==s['last_completed_turn']:raise ValueError('진행 중인 턴에서 선전포고해야 합니다')
            if s.get('runtime',{}).get('pending') or s.get('runtime',{}).get('preview'):raise ValueError('대기 중인 판정을 먼저 처리해야 합니다')
            c=declare(s,payload);self.save(s)
            from 전쟁문서 import export
            export(s,self.root)
            return {'status':'선전포고 등록·플레이어 협의 단계표 대기','campaign':c}
    def register_war_plan(self,payload):
        from 전쟁계획 import register_plan
        with self.locked():
            s=self.load()
            if s.get('runtime',{}).get('pending') or s.get('runtime',{}).get('preview'):raise ValueError('대기 중인 판정 먼저 처리 필요')
            project=register_plan(s,payload);self.save(s)
            from 전쟁문서 import export
            export(s,self.root)
            return {'status':'협의한 전쟁 단계표 등록 완료','project_id':project['id'],'stage_count':len(project['stages'])}
    def start(self):
        with self.locked():
            s=self.load();rt=s.get('runtime',{})
            if s['period']['turn']!=s['last_completed_turn']:
                return {'status':'현재 턴 재사용','work_items':rt.get('work_items',{}),'remaining_events':[e['id'] for e in s['current_events']]}
            pending=rt.get('pending_start')
            if not pending:
                pending={'period':next_period(s['period']),'seed':secrets.token_hex(24)}
                s.setdefault('runtime',{})['pending_start']=pending;self.save(s)
            result=copy.deepcopy(s);result['period']=pending['period'];result['active_ledger_turn']=result['period']['turn']
            from 후방협공 import reserve_targets
            for project in result['projects']:
                if project.get('project_type')=='war_campaign':reserve_targets(result,project)
            draws=Draws(pending['seed']);cleanup_retention(result)
            result,automatic=automatic_settlements(result,draws)
            work=current_work_items(result)
            work['event_types']={field:('policy_competition' if draws.roll('field-type:'+field,2)==1 else 'actual_opposition') for field in work['required_fields']}
            result['current_events']=[]
            result['ledger'][f"turn{result['period']['turn']}"]={'turn':result['period']['turn'],'status':'사건 구성 중','judgments':[],'automatic':automatic,'events':[]}
            result['ledger'][f"turn{result['period']['turn']}"]['rolls']=dict(draws.values)
            result['recovery']['current_game_turn_advanced']=True
            result['runtime']={'revision':rt.get('revision',0)+1,'seed':pending['seed'],'work_items':work,'start_rolls':draws.values,'last_judgment_ids':[]}
            self._check(result,[x['judgment'] for x in automatic if 'judgment' in x]);self.save(result)
            if automatic:self._documents(result,any(r.get('kind')=='war_lessons' for r in automatic))
            return {'status':'시작 정산 완료·사건 입력 대기','work_items':work,'automatic_count':len(automatic)}
    def prepare(self,payload):
        with self.locked():
            s=self.load();rt=s.get('runtime',{});turn=s['period']['turn']
            if turn==s['last_completed_turn']:
                actions=payload.get('actions',[]);old={j['id']:j for j in s['ledger'][f'turn{turn}']['judgments']}
                if actions and all(a['event_id'] in old and old[a['event_id']].get('input_signature')==digest(a) for a in actions):return {'status':'이미 저장된 명령','ids':[a['event_id'] for a in actions]}
                raise ValueError('새 턴 start가 먼저 필요합니다')
            if payload.get('turn')!=turn:raise ValueError('입력 턴 불일치')
            if 'events' in payload:
                key=digest(payload['events'])
                if rt.get('prepared_events_signature')==key:
                    self._certify_report(True)
                    return {'status':'동일 사건 재사용·보고 본문 검수 완료','count':len(s['current_events'])}
                if payload.get('append_war_plan'):raise ValueError('전쟁계획 정책경쟁 취소·register_war_plan으로 협의 결과 등록')
                if rt.get('prepared_events_signature'):raise ValueError('이미 공개한 사건을 암묵적으로 덮어쓸 수 없음')
                events=copy.deepcopy(payload['events']);draws=Draws(rt['seed'])
                from 항공지원표시 import snapshot as air_support_snapshot
                for event in events:
                    if event.get('event_kind')=='war':event['air_support_display']=air_support_snapshot(s,event)
                from 판정유형 import interaction_type
                for e in events:
                    field=e.get('replaces_field',e['field']);planned=rt['work_items']['event_types'].get(field)
                    override=e.get('user_type_override') is True and bool(e.get('user_instruction'))
                    if planned and e.get('event_kind') not in ['war','special'] and not override:
                        if e.get('interaction_type') and e['interaction_type']!=planned:raise ValueError('사전에 추첨한 사건유형과 다름·사용자 명시변경만 허용')
                        e['interaction_type']=planned
                    if not e.get('interaction_type'):
                        die=draws.roll(e['id']+':type',2) if e.get('event_kind') not in ['war'] and not e.get('actual_opponent') else None
                        e['interaction_type']=interaction_type(s,e,die)
                from 전쟁전술 import assign
                for event in events:assign(s,event)
                from 부담보상 import profile
                for event in events:
                    for choice in event['choices']:
                        choice['burden_profile']=profile(s,event,choice)
                from 현금보상 import validate_consideration
                validate_consideration(payload)
                validate_events(s,events,rt['work_items']['required_fields'])
                if rt['work_items']['history_candidates'] and not any(e.get('event_kind')=='history' for e in events) and not payload.get('history_assessment'):raise ValueError('등록 역사후보의 편성 또는 제외 검토1회 필요')
                scheduled={x['id'] for x in rt['work_items']['scheduled'] if x.get('id')}
                covered={e.get('scheduled_id',e['id']) for e in events}
                if not scheduled<=covered:raise ValueError('예약 사건 누락')
                field_order={'중':0,'정':1,'경':2,'외':3,'군':4,'전':4,'전쟁1':4,'전쟁2':5,'해':6}
                events.sort(key=lambda e:(0 if e.get('event_kind')=='history' else 2 if e.get('event_kind')=='special' else 1,field_order.get(e.get('replaces_field',e['field']),6)))
                for event in events:
                    for choice in event['choices']:
                        for derived in ('proposer','mode','difficulty','opposition','numeric_effect','basis'):
                            choice.pop(derived,None)
                from 사건역량 import freeze
                for event in events:freeze(s,event)
                s['current_events']=events;rt['prepared_events_signature']=key;rt['type_rolls']=draws.values
                s['period']['phase']='선택 대기';s['ledger'][f'turn{turn}']['status']='선택 대기'
                self._validate_report_state(s,True)
                self.save(s)
                self._certify_report(True)
                return {'status':'사건·선택지 확정·보고 본문 검수 완료','count':len(events)}
            actions=payload.get('actions',[]);key=digest(actions)
            old={j['id']:j for j in s['ledger'][f'turn{turn}']['judgments']}
            if actions and all(a['event_id'] in old and old[a['event_id']].get('input_signature')==digest(a) for a in actions):return {'status':'이미 저장된 명령','ids':[a['event_id'] for a in actions]}
            current_fingerprint=state_fingerprint(s,actions)
            if rt.get('pending',{}).get('signature')==key and rt['pending']['base_fingerprint']==current_fingerprint:return {'status':'동일 명령 재사용','count':len(actions)}
            if payload.get('revalidate'):
                if not payload.get('assessment'):raise ValueError('의존값 변경 재검토 근거 필요')
                validate_events(s,s['current_events'])
                rt.pop('preview',None)
            if rt.get('preview'):raise ValueError('확정 계산 대기 중인 명령을 덮어쓸 수 없음')
            from 사건역량 import freeze_action
            actions=copy.deepcopy(actions)
            for action in actions:
                event=next((e for e in s['current_events'] if e['id']==action['event_id']),None)
                if event:freeze_action(s,event,action)
            key=digest(actions)
            validate_actions(s,actions)
            rt['pending']={'actions':copy.deepcopy(actions),'signature':key,'base_fingerprint':state_fingerprint(s,actions)};self.save(s)
            return {'status':'판정 입력 확정','count':len(actions),'free_action_conditions':[{'event_id':a['event_id'],'choice':a['choice'],'fixed_conditions':a['capacity_override']} for a in actions if a.get('capacity_override')]}
    def compute(self):
        with self.locked():
            s=self.load();rt=s.get('runtime',{});pending=rt.get('pending')
            if not pending:raise ValueError('prepare로 확정한 명령 없음')
            if pending['base_fingerprint']!=state_fingerprint(s):raise ValueError('판정 의존값 변경·입력 재검토 필요')
            if rt.get('preview'):return rt['preview']
            work=copy.deepcopy(s);events={e['id']:e for e in s['current_events']};draws=Draws(rt['seed']);rows=[]
            for action in pending['actions']:
                work,j=evaluate_case(work,events[action['event_id']],action,draws);rows.append(j)
            from 전쟁계획 import finalize_front_wars
            finalize_front_wars(work)
            self._check(work,rows)
            excluded={'runtime','ledger','current_events'}
            updates={k:v for k,v in work.items() if k not in excluded and v!=s.get(k)}
            rt['preview']={'signature':pending['signature'],'base_fingerprint':pending['base_fingerprint'],'updates':updates,'judgments':rows,'rolls':draws.values}
            self.save(s);return rt['preview']
    def commit(self,payload=None):
        payload=payload or {}
        with self.locked():
            s=self.load();rt=s.get('runtime',{});preview=rt.get('preview')
            if not preview:
                if rt.get('last_committed_signature'):
                    self._certify_report(False)
                    return {'status':'이미 저장됨·보고 본문 검수 완료','ids':rt.get('last_judgment_ids',[])}
                raise ValueError('compute로 확정한 계산 없음')
            if preview['base_fingerprint']!=state_fingerprint(s):raise ValueError('저장 전 의존값 변경·재검토 필요')
            result=copy.deepcopy(s)
            for key,value in preview['updates'].items():result[key]=copy.deepcopy(value)
            rows=copy.deepcopy(preview['judgments']);speeches=payload.get('speeches',{})
            from 보고출력 import korean_speech_errors
            if set(speeches)-{j['id'] for j in rows}:raise ValueError('이번 판정 외 대사 수정 금지')
            for j in rows:
                if j['id'] in speeches:
                    if korean_speech_errors(speeches[j['id']]):raise ValueError('한국어 결과 대사 필요')
                    j['speech']=speeches[j['id']]
            ids={j['id'] for j in rows};ledger=result['ledger'][f"turn{result['period']['turn']}"]
            ledger['judgments']+=rows;ledger.setdefault('rolls',{}).update(preview['rolls'])
            ledger['events'] +=[e for e in result['current_events'] if e['id'] in ids]
            consumed={e.get('scheduled_id',e['id']) for e in result['current_events'] if e['id'] in ids}
            result['scheduled_events']=[x for x in result.get('scheduled_events',[]) if x.get('id') not in consumed]
            ended={p['id'] for p in result['projects'] if p.get('project_type')=='war_campaign' and p.get('status')!='진행 중'}
            result['current_events']=[e for e in result['current_events'] if e['id'] not in ids and not (e.get('event_kind')=='war' and e.get('war_project_id') in ended)]
            rr=result['runtime'];rr['last_judgment_ids']=[j['id'] for j in rows];rr['last_committed_signature']=preview['signature'];rr['revision']=rr.get('revision',0)+1
            rr.pop('preview',None);rr.pop('pending',None)
            complete=not result['current_events']
            if complete:
                result['last_completed_turn']=result['period']['turn'];result['period']['phase']='판정 완료';ledger['status']='판정 완료'
                from 일본전선 import resolve as resolve_japan
                resolve_japan(result)
                from 전시인력 import end_quarter
                end_quarter(result)
                from 전쟁지속력 import end_quarter as endurance_end_quarter
                endurance_changes=endurance_end_quarter(result)
                if endurance_changes:ledger['war_endurance_decay']=endurance_changes
                from 휴전협정 import end_quarter as armistice_end_quarter
                expiries=armistice_end_quarter(result)
                if expiries:ledger['armistice_expiries']=expiries
            self._check(result,rows)
            self._validate_report_state(result,False)
            self.save(result);self._documents(result,'explicit_bonuses' in preview['updates'] or 'capacity_registry' in preview['updates'])
            self._certify_report(False)
            return {'status':'로컬 저장·보고 본문 검수 완료','ids':rr['last_judgment_ids'],'turn_complete':complete,
                    'backup_status':'원격 백업 미검수','next_step':'커밋·푸시 후 backup_verify·deliver_report. 판정 재실행 불필요.'}
    def _validate_report_state(self,state,start_report=False):
        from 보고전달검수 import validate_body
        validate_body(state,self.report(start_report,_state=state),start_report)

    def _certify_report(self,start_report=False):
        from 보고전달검수 import certify
        try:certify(self,start_report)
        except Exception as exc:
            raise RuntimeError('원장 저장 완료·보고 본문 검수 미완료. report로 재생성·검수 필요: '+str(exc)) from exc

    def verify_backup(self):
        from 백업검수 import verify
        return verify(self.root)

    def deliver_report(self,candidate_body=None):
        from 보고전달검수 import verify_delivery
        body=verify_delivery(self,candidate_body)
        self.verify_backup()
        return body

    def report(self,start_report=False,turn=None,_state=None):
        from 보고출력 import render_start,render_results,automatic_reports
        s=self.load() if _state is None else _state
        if start_report:
            ledger=s['ledger'].get(f"turn{s['period']['turn']}",{})
            completions,periodic=automatic_reports(ledger.get('automatic',[]))
            return render_start(s,completions,periodic)
        ids=None if turn is not None else s.get('runtime',{}).get('last_judgment_ids')
        from 일본전선 import report as japan_report
        report_turn=turn or s['active_ledger_turn']
        return render_results(s,report_turn,judgment_ids=ids)+japan_report(s['ledger'].get(f'turn{report_turn}',{}).get('japan_fronts',[]))

def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['status','start','report','deliver_report','validate','backup_verify','prepare','compute','commit','sync','review_projects','declare_war','register_war_plan']);p.add_argument('--root');p.add_argument('--start-report',action='store_true');p.add_argument('--turn',type=int);p.add_argument('--input');p.add_argument('--detail',action='store_true');p.add_argument('--backup',action='store_true');a=p.parse_args();t=TurnProcessor(a.root)
    try:
        if a.mode in ('report','deliver_report'):
            from 보고전달검수 import certify,verify
            body=certify(t,a.start_report,a.turn) if a.mode=='report' else t.deliver_report()
            print(body,end='');return
        if a.mode=='status':
            s=t.load();rt=s.get('runtime',{})
            next_step='sync' if rt.get('documents_pending') else 'start' if s['period']['turn']==s['last_completed_turn'] else 'commit' if rt.get('preview') else 'compute' if rt.get('pending') else 'prepare_events' if not rt.get('prepared_events_signature') else 'prepare_actions'
            value={'period':s['period'],'last_completed_turn':s['last_completed_turn'],'next_step':next_step,'remaining_events':[e['id'] for e in s['current_events']]}
        elif a.mode=='validate':
            t._check(t.load());value={'status':'현재 상태 검수 통과'}
            if a.backup:value['backup']=t.verify_backup()
        elif a.mode=='backup_verify':value=t.verify_backup()
        elif a.mode in ['prepare','commit','review_projects','declare_war','register_war_plan']:value=getattr(t,a.mode)(json.loads(Path(a.input).read_text()) if a.input else {})
        else:value=getattr(t,a.mode)()
        if a.mode=='compute' and not a.detail:value={'status':'계산 완료·저장 대기','results':[{'id':j['id'],'grade':j['grade']} for j in value['judgments']]}
        print(json.dumps(value,ensure_ascii=False,indent=2))
    except (ValueError,RecoveryRequired,RuntimeError) as e:print(str(e));raise SystemExit(2)

if __name__=='__main__':main()
