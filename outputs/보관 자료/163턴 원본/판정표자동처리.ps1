param(
    [ValidateSet('Calculate','Table','NationalBonus','AdjustedChange','CashIncome','CashCost','ForeignReinvestment','OneTimeRecovery')][string]$Mode='Calculate',
    [ValidateSet('NonOpposed','Opposed')][string]$Kind='NonOpposed',
    [int]$PlayerDie,
    [int]$OpponentDie,
    [int]$DC,
    [int]$DifficultyAdjustment=0,
    [hashtable]$PlayerBonuses=@{},
    [hashtable]$OpponentBonuses=@{},
    [hashtable]$Before=@{},
    [hashtable]$After=@{},
    [switch]$ChangedOnly,
    [int]$Turn=0,
    [double]$Score=0,
    [double]$RawChange=0,
    [double]$Carry=0,
    [ValidateSet('National','InterestGroup','Attitude','PoliticalFaction','Cash')][string]$Target='National',
    [string]$Field='',
    [double]$Industry=0,
    [double]$Agriculture=0,
    [double]$Civic=0,
    [ValidateSet(-1,0,1)][int]$TradeAdjustment=0,
    [ValidateSet(0,-1,-2)][int]$EmergencyBurden=0,
    [int]$Cash=0,
    [ValidateRange(0,2147483647)][int]$BaseCost=0,
    [int]$ExtraCash=0,
    [switch]$ExtraRelevant,
    [double]$Income=0,
    [ValidateSet(0.5,0.75,1.0)][double]$ReinvestmentRate=0.75
)
$ErrorActionPreference='Stop'
if($Mode -eq 'OneTimeRecovery'){
    if($BaseCost -lt 0 -or $Score -lt 0){throw '회수 투자비·분야 점수 범위 오류'}
    $rate=if($Score -lt 100){0.5}elseif($Score -lt 200){0.75}elseif($Score -lt 300){1.0}elseif($Score -lt 400){1.25}else{1.5}
    $rounded=[Math]::Floor($BaseCost*$rate+0.5)
    $amount=[Math]::Min($BaseCost+2,$rounded)
    [pscustomobject]@{investment=$BaseCost;score=$Score;rate=$rate;rounded=$rounded;cap=($BaseCost+2);recovery=$amount;principal_included=$true}
    return
}
if($Mode -eq 'ForeignReinvestment'){
    if($Income -lt 0 -or $Income -ne [Math]::Floor($Income) -or $Carry -lt 0 -or $Carry -ge 1){throw '외국 순수입·재투자 잔여 범위 오류'}
    $exact=$Income*$ReinvestmentRate+$Carry
    $spent=[Math]::Floor($exact)
    if($spent -gt $Income){throw '재투자액이 당해 순수입을 초과합니다.'}
    [pscustomobject]@{income=$Income;rate=$ReinvestmentRate;investment=$spent;cash_retained=($Income-$spent);carry_before=$Carry;carry_after=($exact-$spent);extra_growth=0}
    return
}
if($Mode -eq 'CashIncome'){
    if($Industry -lt 0 -or $Agriculture -lt 0 -or $Civic -lt 0){throw '세입 기준 점수 오류'}
    $industrial=[Math]::Min(6,[Math]::Floor($Industry/100))
    $agricultural=[Math]::Min(3,[Math]::Floor($Agriculture/100))
    $cooperation=[Math]::Min(2,[Math]::Floor($Civic/200))
    [pscustomobject]@{base=2;industry=$industrial;agriculture=$agricultural;civic=$cooperation;trade=$TradeAdjustment;emergency=$EmergencyBurden;income=([Math]::Max(0,2+$industrial+$agricultural+$cooperation+$TradeAdjustment+$EmergencyBurden));damping=$false}
    return
}
if($Mode -eq 'CashCost'){
    if($Cash -lt 0 -or $ExtraCash -lt 0){throw '현금 범위 오류'}
    $cost=$BaseCost+$ExtraCash
    if($cost -gt $Cash){throw '현금 부족: 규모 축소·단계 시행·보류를 선택하십시오.'}
    if($ExtraCash -gt 0 -and -not $ExtraRelevant){throw '추가투입 관련성을 확인하기 전에는 비용을 차감하지 마십시오.'}
    [pscustomobject]@{before=$Cash;base_cost=$BaseCost;extra_cash=$ExtraCash;total_cost=$cost;after=($Cash-$cost);bonus=([Math]::Min(2,[Math]::Floor($ExtraCash/2)))}
    return
}
if($Mode -eq 'NationalBonus'){
    if($Field -in @('현금','재정')){throw '개선방안6: 현금 및 폐지된 재정역량의 국정 구간 보정 금지'}
    if($Score -lt 0){throw '점수 범위 오류'}
    if($Score -lt 100){0}elseif($Score -lt 150){1}elseif($Score -lt 200){2}else{3+[int][Math]::Floor(($Score-200)/100)}
    return
}
if($Mode -eq 'AdjustedChange'){
    if($Target -eq 'Cash' -or $Field -eq '현금'){
        if($Score -ne [Math]::Floor($Score) -or $RawChange -ne [Math]::Floor($RawChange) -or $Score+$RawChange -lt 0){throw '현금은 음수가 아닌 정수이며 차감 전 잔액을 확인해야 합니다.'}
        [pscustomobject]@{target='Cash';score=$Score;raw_change=$RawChange;factor=1;change=$RawChange;carry_before=0;carry_after=0;after=($Score+$RawChange)}
        return
    }
    if($Carry -lt 0 -or $Carry -ge 1){throw '소수 누적값 범위 오류'}
    $factor=1.0
    if($RawChange -gt 0 -and $Target -eq 'National'){
        $factor=if($Score -ge 400){0.25}elseif($Score -ge 300){0.5}elseif($Score -ge 200){0.75}else{1.0}
    }elseif($RawChange -gt 0 -and $Target -in @('InterestGroup','Attitude')){
        $factor=if($Score -ge 90){0.25}elseif($Score -ge 80){0.5}else{1.0}
    }
    $adjusted=$RawChange*$factor
    $delta=if($RawChange -gt 0){[Math]::Floor($adjusted+$Carry)}else{$RawChange}
    $nextCarry=if($RawChange -gt 0){$adjusted+$Carry-$delta}else{$Carry}
    if($Target -ne 'National'){
        $delta=[Math]::Max(0,[Math]::Min(100,$Score+$delta))-$Score
        if($Score+$delta -ge 100){$nextCarry=0}
    }
    [pscustomobject]@{target=$Target;score=$Score;raw_change=$RawChange;factor=$factor;change=$delta;carry_before=$Carry;carry_after=$nextCarry;after=($Score+$delta)}
    return
}
if($Mode -eq 'Table'){
    $rows=@('| 항목 | 현재 | 변동 |','|---|---:|---:|')
    foreach($key in @($After.Keys|Sort-Object)){
        if(-not $Before.ContainsKey($key)){throw "이전 값 없음: $key"}
        $delta=[int]$After[$key]-[int]$Before[$key]
        if($ChangedOnly -and $delta -eq 0){continue}
        $arrow=if($delta -gt 0){"↑$delta"}elseif($delta -lt 0){"↓$([Math]::Abs($delta))"}else{'→0'}
        $rows+="| $key | $($After[$key]) | $arrow |"
    }
    $rows -join "`n"
    return
}
$max=if($Kind -eq 'Opposed'){10}else{20}
if($PlayerDie -lt 1 -or $PlayerDie -gt $max){throw '플레이어 주사위 범위 오류'}
if($Kind -eq 'Opposed' -and ($OpponentDie -lt 1 -or $OpponentDie -gt 10)){throw '상대 주사위 범위 오류'}
if($Kind -eq 'NonOpposed' -and ($DC -le 0 -or $DifficultyAdjustment -ne 0)){throw '비대항 DC 또는 난이도 보정 오류'}
$pSum=0;foreach($value in $PlayerBonuses.Values){$pSum+=[int]$value}
if($Turn -eq 0){$state=Get-Content (Join-Path $PSScriptRoot '판정기준.json') -Raw -Encoding UTF8|ConvertFrom-Json;$Turn=$state.period.turn}
if($Turn -gt 158 -and (@($PlayerBonuses.Keys)+@($OpponentBonuses.Keys)|Where-Object {$_ -in @('재정','현금')}).Count -gt 0){throw '현금·재정 구간 보정 금지. 실제 추가투입 보정으로 표시하십시오.'}
$oSum=0;foreach($value in $OpponentBonuses.Values){$oSum+=[int]$value}
$pFinal=$PlayerDie+$pSum+$DifficultyAdjustment
$oFinal=if($Kind -eq 'Opposed'){$OpponentDie+$oSum}else{$DC}
$margin=$pFinal-$oFinal
$grade=if($margin -ge 10){'초성공'}elseif($margin -ge 5){'대성공'}elseif($margin -ge 1){'성공'}elseif($margin -ge -4){'실패'}elseif($margin -ge -9){'대실패'}else{'초실패'}
$totals=@{'초성공'=6;'대성공'=4;'성공'=2;'실패'=0;'대실패'=-2;'초실패'=-4}
if($Turn -eq 0){$state=Get-Content (Join-Path $PSScriptRoot '판정기준.json') -Raw -Encoding UTF8|ConvertFrom-Json;$Turn=$state.period.turn}
$contextual=$Turn -ge 148
[pscustomobject]@{kind=$Kind;player_die=$PlayerDie;player_bonuses=$PlayerBonuses;player_bonus_sum=$pSum;difficulty_adjustment=$DifficultyAdjustment;player_final=$pFinal;opponent_die=$(if($Kind -eq 'Opposed'){$OpponentDie}else{$null});opponent_bonus_sum=$(if($Kind -eq 'Opposed'){$oSum}else{$null});opponent_final=$(if($Kind -eq 'Opposed'){$oFinal}else{$null});dc=$(if($Kind -eq 'NonOpposed'){$DC}else{$null});margin=$margin;grade=$grade;national_total=$(if($contextual){$null}else{$totals[$grade]});score_policy=$(if($contextual){'実질 변화 심사·분야별 감쇠 후 실제 총량 확정'}else{'제147턴까지 기존 고정총량'})}
# 확정 주사위를 입력하며 난수 생성·원장 변경·분야 배분은 하지 않습니다.
