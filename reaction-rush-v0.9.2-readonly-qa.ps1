$ErrorActionPreference = "Stop"

$ROOT = "D:\Games\reaction-rush"
$FRONT = Join-Path $ROOT "frontend"
$BACK = Join-Path $ROOT "backend"
$DB = Join-Path $BACK "reaction_rush.db"
$HTML = Join-Path $FRONT "index.html"
$JS = Join-Path $FRONT "game.js"
$CSS = Join-Path $FRONT "style.css"
$API = "http://127.0.0.1:8000"
$WEB = "http://127.0.0.1:5500"

$PASS = 0
$FAIL = 0
function Pass($name) { $script:PASS++; Write-Host ("[PASS] " + $name) -ForegroundColor Green }
function Fail($name,$detail="") { $script:FAIL++; Write-Host ("[FAIL] " + $name) -ForegroundColor Red; if($detail){Write-Host ("       "+$detail) -ForegroundColor DarkRed} }

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " REACTION RUSH v0.9 - READ-ONLY FULL REGRESSION QA" -ForegroundColor Cyan
Write-Host " NO GAMEPLAY DATA WILL BE CREATED OR DELETED" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

foreach($p in @($HTML,$JS,$CSS,(Join-Path $BACK "main.py"),$DB)){
    if(Test-Path $p){Pass ("File exists: "+$p)}else{Fail ("File exists: "+$p)}
}

Push-Location $FRONT
try { node --check .\game.js 2>&1 | Out-Host; if($LASTEXITCODE -eq 0){Pass "game.js JavaScript syntax"}else{Fail "game.js JavaScript syntax"} }
finally { Pop-Location }

Push-Location $BACK
try { python -m py_compile .\main.py; if($LASTEXITCODE -eq 0){Pass "main.py Python syntax"}else{Fail "main.py Python syntax"} }
finally { Pop-Location }

$htmlText = Get-Content $HTML -Raw
$jsText = Get-Content $JS -Raw
$cssText = Get-Content $CSS -Raw

$criticalIds=@(
"gamePanel","gameButton","buttonText","buttonHint","statusText","roundText",
"bestTime","username","newPlayerButton","startArea","globalMode","dailyMode",
"challengeBanner","challengeTitle","challengeDate","resultPanel","resultTime",
"resultMessage","avgStat","fastStat","roundStat","submitStatus","rankMessage",
"againButton","challengeButton","shareButton","incomingChallenge",
"incomingTitle","incomingMeta","acceptChallengeButton","leaderboardList",
"leaderboardStatus","leaderboardEyebrow","leaderboardTitle"
)
foreach($id in $criticalIds){
    if($htmlText -match ('id="'+[regex]::Escape($id)+'"')){Pass ("HTML ID: "+$id)}else{Fail ("HTML ID: "+$id)}
}

$criticalClasses=@(
"game-panel","result-panel","leaderboard","leaderboard-list",
"primary-button","secondary-button","result-action","submit-status",
"rank-message","incoming-challenge","mode-switch","hidden"
)
foreach($c in $criticalClasses){
    if($htmlText -match ('class="[^"]*\b'+[regex]::Escape($c)+'\b') -or $cssText -match ('\.'+[regex]::Escape($c)+'\b')){
        Pass ("CSS/HTML class: "+$c)
    }else{Fail ("CSS/HTML class: "+$c)}
}

$patterns=@(
'localStorage\.getItem\("reactionRushPlayerId"\)',
'localStorage\.getItem\("reactionRushUsername"\)',
'localStorage\.getItem\("reactionRushBest"\)',
'crypto\.randomUUID\(\)',
'mode==="daily"',
'/daily',
'player_id=',
'challenge_code',
'NEW PERSONAL BEST',
'currentBest',
'leaderboardEyebrow',
'leaderboardTitle'
)
foreach($pat in $patterns){
    if($jsText -match $pat){Pass ("JS contract: "+$pat)}else{Fail ("JS contract: "+$pat)}
}

if($htmlText -match 'charset="utf&mdash;8"'){Fail "No charset corruption"}else{Pass "No charset corruption"}
if($htmlText -match 'class="[^"]*&mdash;'){Fail "No HTML class corruption"}else{Pass "No HTML class corruption"}

try{
    $r=Invoke-WebRequest -UseBasicParsing "$WEB/index.html"
    if($r.StatusCode -eq 200){Pass "Frontend index.html HTTP"}else{Fail "Frontend index.html HTTP"}
}catch{Fail "Frontend index.html HTTP" $_.Exception.Message}

try{
    $r=Invoke-WebRequest -UseBasicParsing "$WEB/style.css"
    if($r.StatusCode -eq 200 -and $r.Headers["Content-Type"] -match "text/css"){Pass "Frontend style.css HTTP + text/css"}else{Fail "Frontend style.css HTTP + text/css"}
}catch{Fail "Frontend style.css HTTP" $_.Exception.Message}

function Get-Json($url){(Invoke-WebRequest -UseBasicParsing $url).Content | ConvertFrom-Json}

try{
    $h=Get-Json "$API/health"
    if($h.status -eq "ok" -and $h.service -eq "reaction-rush"){Pass "GET /health"}else{Fail "GET /health"}
}catch{Fail "GET /health" $_.Exception.Message}

try{
    $g=Get-Json "$API/leaderboard?limit=100"
    if($null -ne $g.entries -and $null -ne $g.total_players -and [int]$g.entries.Count -le 100){Pass "GET /leaderboard contract"}else{Fail "GET /leaderboard contract"}
}catch{Fail "GET /leaderboard" $_.Exception.Message}

try{
    # /daily without player_id is allowed to return null my_rank/my_entry.
    # The player-specific contract is tested separately below.
    $d=Get-Json "$API/daily"
    if($null -ne $d.challenge_date -and
       $null -ne $d.challenge_version -and
       $null -ne $d.total_players -and
       $null -ne $d.entries){
        Pass "GET /daily public contract"
    }else{Fail "GET /daily public contract"}

    # Find a player who actually has a Daily score today.
    # The global #1 player is not necessarily a Daily participant.
    # This lookup is READ ONLY.
    $today = $d.challenge_date
    Push-Location $BACK
    try {
        $testPlayerId = python -c "import sqlite3; c=sqlite3.connect('reaction_rush.db'); r=c.execute('SELECT player_id FROM daily_scores WHERE challenge_date=? ORDER BY average_ms ASC, created_at ASC LIMIT 1',('$today',)).fetchone(); print(r[0] if r else '')"
    } finally { Pop-Location }

    $testPlayerId = $testPlayerId.Trim()

    if($testPlayerId){
        $dp=Get-Json "$API/daily?player_id=$([uri]::EscapeDataString($testPlayerId))"

        if($null -ne $dp.my_rank -and $null -ne $dp.my_entry -and
           $dp.my_entry.player_id -eq $testPlayerId){
            Pass "GET /daily player-specific rank contract"
        }else{
            Fail "GET /daily player-specific rank contract" "Daily participant did not receive matching my_rank/my_entry"
        }
    }else{
        Pass "GET /daily player-specific rank contract skipped - no Daily participant for $today"
    }
}catch{Fail "GET /daily" $_.Exception.Message}

if(Test-Path $DB){
    $dbPy=@'
import sqlite3,sys
db="__DB_PATH__"
con=sqlite3.connect(db)
con.row_factory=sqlite3.Row
required=["players","runs","scores","player_best","daily_scores","challenges","challenge_attempts"]
tables={r["name"] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
missing=[x for x in required if x not in tables]
if missing:
 print("MISSING TABLES:",",".join(missing)); sys.exit(2)
integrity=con.execute("PRAGMA integrity_check").fetchone()[0]
if integrity!="ok":
 print("INTEGRITY:",integrity); sys.exit(3)
fk=con.execute("PRAGMA foreign_key_check").fetchall()
if fk:
 print("FOREIGN KEY VIOLATIONS:",len(fk)); sys.exit(4)
bad_scores=con.execute("SELECT COUNT(*) FROM scores WHERE average_ms<=0 OR fastest_ms<=0 OR rounds!=5").fetchone()[0]
if bad_scores:
 print("BAD SCORES:",bad_scores); sys.exit(5)
bad_daily=con.execute("SELECT COUNT(*) FROM daily_scores WHERE average_ms<=0 OR fastest_ms<=0 OR rounds!=5").fetchone()[0]
if bad_daily:
 print("BAD DAILY SCORES:",bad_daily); sys.exit(6)
print("SQLite integrity: OK")
print("Tables:",len(tables))
print("Players:",con.execute("SELECT COUNT(*) FROM players").fetchone()[0])
print("Runs:",con.execute("SELECT COUNT(*) FROM runs").fetchone()[0])
print("Scores:",con.execute("SELECT COUNT(*) FROM scores").fetchone()[0])
print("Daily scores:",con.execute("SELECT COUNT(*) FROM daily_scores").fetchone()[0])
print("Challenges:",con.execute("SELECT COUNT(*) FROM challenges").fetchone()[0])
print("Challenge attempts:",con.execute("SELECT COUNT(*) FROM challenge_attempts").fetchone()[0])
con.close()
'@
    $dbPy=$dbPy.Replace("__DB_PATH__",$DB.Replace("\","\\"))
    $tmp=Join-Path $env:TEMP "reaction_rush_readonly_qa.py"
    Set-Content $tmp $dbPy -Encoding UTF8
    Push-Location $BACK
    try{python $tmp;if($LASTEXITCODE -eq 0){Pass "SQLite integrity + schema + score invariants"}else{Fail "SQLite integrity + schema + score invariants"}}
    finally{Pop-Location}
    Remove-Item $tmp -Force -ErrorAction SilentlyContinue
}

try{
    Push-Location $BACK
    $activeCode=python -c "import sqlite3,time; c=sqlite3.connect('reaction_rush.db'); r=c.execute('SELECT challenge_code FROM challenges WHERE expires_at>=? ORDER BY created_at DESC LIMIT 1',(int(time.time()),)).fetchone(); print(r[0] if r else '')"
    Pop-Location
    $activeCode=$activeCode.Trim()
    if($activeCode){
        $ch=Get-Json "$API/challenges/$activeCode"
        if($ch.code -eq $activeCode -and $null -ne $ch.challenger){Pass "GET /challenges/{code} active challenge contract"}else{Fail "GET /challenges/{code} active challenge contract"}
    }else{Pass "No active challenge exists - challenge endpoint skipped"}
}catch{try{Pop-Location}catch{};Fail "Active challenge check" $_.Exception.Message}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host (" RESULT: PASS = {0} | FAIL = {1}" -f $PASS,$FAIL) -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
if($FAIL -eq 0){Write-Host "FULL READ-ONLY REGRESSION QA: PASS" -ForegroundColor Green;exit 0}
else{Write-Host "REGRESSION QA FOUND FAILURES - DO NOT DEPLOY YET" -ForegroundColor Red;exit 1}
