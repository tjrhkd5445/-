from 판정지원 import grade

def final_opponent(results):
    if not results:raise ValueError('개별대항 상대결과 필요')
    return max(results,key=lambda r:(r['final'],-r['option_number']))

def adoption(player_choice,player_final,opponents,interaction_type):
    other=final_opponent(opponents);g=grade(player_final-other['final'],opposed=True)
    if interaction_type=='actual_opposition':return {'grade':g,'opponent_action_occurred':g in ['실패','대실패','초실패']}
    adopted=player_choice if g in ['성공','대성공','초성공'] else other['option_number']
    applied={'실패':'성공','대실패':'대성공','초실패':'초성공'}.get(g,g)
    lost=g in ['실패','대실패','초실패']
    return {'grade':g,'adopted_choice':adopted,'applied_grade':applied,'comparison_opponent_number':other['option_number'],
            'apply_player_loss':lost,'player_loss_choice':player_choice if lost else None,'player_loss_grade':g if lost else None,
            'opponent_effect_grade':applied if lost else None,'faction_settlement_count':1}
