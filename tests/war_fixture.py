def stage(number=1,objective='시험 목표',goals=None):
    return {'number':number,'objective':objective,'critical_objectives':goals or ['시험 목표'],'military_fields':['육군'],'terrain':{'kind':'plain','description':'평지','attacker_modifier':0},'forces':{side:{'personnel':12000,'divisions':1,'ships':{},'aircraft':{}} for side in ('player','enemy')}}
