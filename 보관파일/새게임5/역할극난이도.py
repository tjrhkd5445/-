"""역할극 쟁점 검토에 따른 비대항 D10 DC 조정. 자연어의 타당성은 진행자가 검토한다."""
import copy

VERSION=1

def target(state,event_id,e):
    event=state['events'][event_id]
    e.require(state['phase']=='open' and event['quarter']==state['quarter_index'] and event['status']=='published','현재 미판정 공개 사건만 역할극 DC 검토 가능')
    e.require(event['type']=='policy_competition' and event.get('numbered_policy'),'번호별 정책의 비대항1번 D10에만 적용·실제대항/D20 제외')
    e.require(e.digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})==event['disclosure_hash'],'공개 사건 변경 감지')
    return event

def baseline(event):
    if event.get('relative_rule'):return event['choices'][0]['requirement_value']
    return event['numbered_policy']['nonopposed_dc'][event['difficulty']]

def review(state,payload,e,*,final=False):
    ident=payload['event_id']
    def action(s):
        event=target(s,ident,e)
        saved=s.setdefault('roleplay_dc_reviews',{})
        if not final:
            e.require(ident not in saved,'역할극 기준DC·쟁점은 최초1회 고정·재시작 누적 금지')
            issues=payload['issues']
            e.require(isinstance(issues,list) and bool(issues),'시작 시 핵심 쟁점 필요')
            e.require(len({x['id'] for x in issues})==len(issues),'쟁점ID 중복')
            for x in issues:
                e.require(all(e.text(x.get(k)) for k in ('id','actor','obstacle')) and type(x.get('major')) is bool,'쟁점ID·당사자·장애·핵심여부 필요')
            e.require(any(x['major'] for x in issues),'핵심 쟁점 필요')
            saved[ident]={'version':VERSION,'status':'open','event_hash':event['disclosure_hash'],'base_dc':baseline(event),'issues':copy.deepcopy(issues)}
        else:
            r=saved.get(ident)
            e.require(r is not None and r['status']=='open','시작 검토 후 최초1회만 확정')
            e.require(r['event_hash']==event['disclosure_hash'] and r['base_dc']==baseline(event),'역할극 도중 공개안 변경·기준 재설정 금지')
            findings=payload['findings'];original={x['id']:x for x in r['issues']}
            e.require(isinstance(findings,list) and len({x['id'] for x in findings})==len(findings) and {x['id'] for x in findings}==set(original),'고정 쟁점별 결과를 빠짐없이1회 기재')
            for x in findings:
                e.require(x.get('status') in ('resolved','unresolved','worsened') and e.text(x.get('evidence')),'쟁점 상태와 구체적 대화·양보·변화 근거 필요')
                e.require(type(x.get('capacity_field_ids',[])) is list and all(type(fid) is int for fid in x.get('capacity_field_ids',[])),'중복 검토 역량ID 목록 오류')
            new=payload.get('new_obstacles',[])
            e.require(isinstance(new,list),'새 장애 목록 필요')
            for x in new:
                e.require(all(e.text(x.get(k)) for k in ('actor','obstacle','evidence')) and type(x.get('critical')) is bool,'새 장애의 당사자·내용·근거·중대성 필요')
            delta=payload['delta']
            e.require(type(delta) is int and -2<=delta<=2 and e.text(payload.get('reason')),'DC 조정은 정수±2·종합 사유 필요')
            resolved=[x for x in findings if x['status']=='resolved']
            worsened=[x for x in findings if x['status']=='worsened']
            if delta<0:
                e.require(any(original[x['id']]['major'] for x in resolved) and not worsened and not new,'인하는 핵심 장애의 구체적 해소 필요·악화 시 인하 금지')
            if delta==-2:
                major=[x for x in findings if original[x['id']]['major']]
                e.require(len(major)>=2 and all(x['status']=='resolved' for x in major),'−2는 주요 장애 전체 해소와 최소2개 핵심 합의 필요')
            if delta>0:e.require(bool(worsened or new),'인상은 실제 악화·새 장애 근거 필요')
            if delta==2:e.require(any(x.get('critical') is True for x in worsened+new),'＋2는 핵심 협력 철회·중대한 갈등 악화 근거 필요')
            # 수단의 사용 자체를 DC 인하와 역량 가산으로 이중 계산하지 않는다.
            applied=set(event['bonuses']['1'].get('applied_capacity_field_ids',[]))
            used={fid for x in resolved for fid in x.get('capacity_field_ids',[])} if delta<0 else set()
            e.require(not applied.intersection(used),'동일 역량 활용의 DC 인하·역량 보정 중복 금지')
            integrated=e.dependency('상대판정').is_integrated(event)
            final_value=r['base_dc']+e.dependency('상대판정').integrated().COEF['roleplay']*delta if integrated else r['base_dc']*(2**(delta/12)) if event.get('relative_rule') else r['base_dc']+delta
            r.update(status='final',delta=delta,final_dc=final_value,findings=copy.deepcopy(findings),new_obstacles=copy.deepcopy(new),reason=payload['reason'],capacity_field_ids=sorted(used))
            if event.get('relative_rule'):r.update(relative_version=event['relative_rule']['version'],base_requirement=r['base_dc'],final_requirement=final_value)
            if not integrated:e.require(r['final_dc']>0,'최종DC는 양수')
    return e.atomic(state,('finalize-roleplay-dc:' if final else 'begin-roleplay-dc:')+ident,action)

def adjustment(state,event,choice,e):
    r=state.get('roleplay_dc_reviews',{}).get(event['id'])
    if r is None:return None
    if choice!=1:return None
    e.require(r['status']=='final','역할극 쟁점 결과와 최종DC를 공개 확정한 뒤 판정')
    e.require(r['event_hash']==event['disclosure_hash'] and r['base_dc']==baseline(event),'역할극 검토 이후 공개안 변경')
    e.require(not set(r['capacity_field_ids']).intersection(event['bonuses']['1'].get('applied_capacity_field_ids',[])),'역량 추가로 DC 인하 근거 중복·재검토 필요')
    return copy.deepcopy(r)
