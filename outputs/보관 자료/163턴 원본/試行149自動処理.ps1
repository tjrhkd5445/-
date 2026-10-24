param([object[]]$Judgments=@(),[object[]]$Changes=@(),[object[]]$Transfers=@())
$ErrorActionPreference='Stop'
$results=@(foreach($j in $Judgments){
    $args=@{};foreach($p in $j.PSObject.Properties){$args[$p.Name]=$p.Value}
    & "$PSScriptRoot/판정표자동처리.ps1" @args
})
$changesOut=@(foreach($c in $Changes){
    if($c.RawChange -eq 0){[pscustomobject]@{key=$c.Key;change=0;after=$c.Score;carry_after=$c.Carry};continue}
    & "$PSScriptRoot/판정표자동처리.ps1" -Mode AdjustedChange -Score $c.Score -RawChange $c.RawChange -Carry $c.Carry -Target $c.Target
})
$transferTotal=0;foreach($t in $Transfers){$transferTotal+=$t.Change}
if($transferTotal -ne 0){throw '정치 점유율 이전 합계는0이어야 합니다.'}
[pscustomobject]@{judgments=$results;changes=$changesOut;transfers=$Transfers}
