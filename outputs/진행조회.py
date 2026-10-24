#!/usr/bin/env python3
import argparse,json
from 게임자료 import load,lookup
from 상시생산 import project_view

def query(state,stage='start'):
    base={k:state[k] for k in ['period','last_completed_turn','national','reserve']}
    base['factions']=state['factions']
    base['projects']=[{k:p.get(k) for k in ['id','name','status','due','phase','production_group_id','recovery_status']} for p in (project_view(state,x) for x in state['projects'])]
    base['recovery_warnings']=[{'id':x['id'],'item':x['item']} for x in state['recovery']['unresolved']]
    if stage in ['events','options']:base['current_events']=state['current_events']
    if stage=='judgment':base['judgments']=state['ledger'][f"turn{state['last_completed_turn']}"]['judgments']
    return base

def main():
    p=argparse.ArgumentParser();p.add_argument('--stage',choices=['start','events','options','judgment'],default='start');p.add_argument('--path');p.add_argument('--project');p.add_argument('--event');a=p.parse_args();s=load()
    value=lookup(s,a.path) if a.path else next(x for x in s['projects'] if x['id']==a.project) if a.project else next(x for x in s['current_events'] if x['id']==a.event) if a.event else query(s,a.stage)
    print(json.dumps(value,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
