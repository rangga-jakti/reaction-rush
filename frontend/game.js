const TOTAL_ROUNDS = 5;
const MIN_DELAY = 1200;
const MAX_DELAY = 4200;
const API_URL = window.REACTION_RUSH_API_URL ||
    (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1"
        ? "http://127.0.0.1:8000"
        : "/api");

const panel = document.getElementById("gamePanel");
const gameButton = document.getElementById("gameButton");
const buttonText = document.getElementById("buttonText");
const buttonHint = document.getElementById("buttonHint");
const statusText = document.getElementById("statusText");
const roundText = document.getElementById("roundText");
const bestTime = document.getElementById("bestTime");
const usernameInput = document.getElementById("username");
const newPlayerButton = document.getElementById("newPlayerButton");
const startArea = document.getElementById("startArea");
const globalMode = document.getElementById("globalMode");
const dailyMode = document.getElementById("dailyMode");
const challengeBanner = document.getElementById("challengeBanner");
const challengeTitle = document.getElementById("challengeTitle");
const challengeDate = document.getElementById("challengeDate");

const resultPanel = document.getElementById("resultPanel");
const resultTime = document.getElementById("resultTime");
const resultMessage = document.getElementById("resultMessage");
const avgStat = document.getElementById("avgStat");
const fastStat = document.getElementById("fastStat");
const roundStat = document.getElementById("roundStat");
const submitStatus = document.getElementById("submitStatus");
const rankMessage = document.getElementById("rankMessage");
const againButton = document.getElementById("againButton");
const challengeButton = document.getElementById("challengeButton");
const shareButton = document.getElementById("shareButton");
const incomingChallenge = document.getElementById("incomingChallenge");
const incomingTitle = document.getElementById("incomingTitle");
const incomingMeta = document.getElementById("incomingMeta");
const acceptChallengeButton = document.getElementById("acceptChallengeButton");
const leaderboardList = document.getElementById("leaderboardList");
const leaderboardStatus = document.getElementById("leaderboardStatus");
const leaderboardEyebrow = document.getElementById("leaderboardEyebrow");
const leaderboardTitle = document.getElementById("leaderboardTitle");

let state = "ready";
let round = 1;
let results = [];
let timerId = null;
let transitionId = null;
let startedAt = 0;
let runId = null;
let mode = "global";
let dailyDelays = null;
let challengeCode = new URLSearchParams(location.search).get("challenge")?.toUpperCase() || null;
let challengeData = null;
let best = Number(localStorage.getItem("reactionRushBest")) || null;

let playerId = localStorage.getItem("reactionRushPlayerId");
if (!playerId) {
  playerId = crypto.randomUUID();
  localStorage.setItem("reactionRushPlayerId", playerId);
}
usernameInput.value = localStorage.getItem("reactionRushUsername") || "";

function formatMs(ms){return `${Math.round(ms)} ms`;}
function formatScoreMs(ms){return `${Number(ms).toFixed(1)} ms`;}
function renderBest(){bestTime.textContent=best?formatMs(best):"-";}
function setState(next){state=next;panel.className=`game-panel ${next==="ready"?"state-ready":next}`;}
function clearTimers(){clearTimeout(timerId);clearTimeout(transitionId);timerId=null;transitionId=null;}
function getName(){
  const name=usernameInput.value.trim().replace(/\s+/g," ").slice(0,20)||"Player";
  usernameInput.value=name; localStorage.setItem("reactionRushUsername",name); return name;
}

function createNewPlayer(){
  if(state!=="ready" || results.length) return;

  const confirmed = confirm(
    "Create a new player identity on this browser?\n\n" +
    "Your current player's best score will stay on the leaderboard."
  );
  if(!confirmed) return;

  playerId = crypto.randomUUID();
  localStorage.setItem("reactionRushPlayerId", playerId);
  localStorage.removeItem("reactionRushUsername");
  usernameInput.value = "";
  best = null;
  localStorage.removeItem("reactionRushBest");
  renderBest();

  resultPanel.classList.add("hidden");
  runId = null;
  round = 1;
  results = [];
  setState("ready");
  buttonText.textContent = "START";
  buttonHint.textContent = mode==="daily" ? "Today's challenge - same for everyone" : "5 rounds - fastest average wins";
  statusText.textContent = "New player created. Enter a name and press START.";
  startArea.style.display = "flex";
  loadLeaderboard();
}
function setMode(next){
  if(state!=="ready" || results.length) return;
  mode=next;
  globalMode.classList.toggle("active",mode==="global");
  dailyMode.classList.toggle("active",mode==="daily");
  challengeBanner.classList.toggle("hidden",mode!=="daily");
  buttonText.textContent="START";
  buttonHint.textContent=mode==="daily"?"Today's challenge - same for everyone":"5 rounds - fastest average wins";
  statusText.textContent=mode==="daily"?"Everyone gets the same daily sequence.":"Press START when you're ready.";
  loadLeaderboard();
}
async function startServerRun(){
  let response;
  try{
    response=await fetch(`${API_URL}/runs/start`,{
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({
        player_id:playerId,
        username:getName(),
        mode,
        challenge_code:challengeCode
      })
    });
  }catch(e){
    throw new Error("Cannot connect to game server");
  }
  if(!response.ok){
    let message=`Server error (${response.status})`;
    try{
      const data=await response.json();
      if(data.detail)message=data.detail;
    }catch(e){}
    throw new Error(message);
  }
  return await response.json();
}
async function startGame(){
  clearTimers();resultPanel.classList.add("hidden");submitStatus.textContent="";rankMessage.textContent="";
  round=1;results=[];runId=null;renderRound();
  try{
    const run=await startServerRun();
    runId=run.run_id; dailyDelays=run.delays_ms||null;
    startArea.style.display="none";prepareRound();  }catch(e){
    console.error("START GAME ERROR:", e);
    startArea.style.display="flex";
    setState("ready");
    buttonText.textContent="START";
    buttonHint.textContent="Unable to start";
    statusText.textContent=e.message||"Something went wrong. Please try again.";
  }
}
function renderRound(){roundText.textContent=`${round} / ${TOTAL_ROUNDS}`;}
function prepareRound(){
  clearTimeout(timerId);setState("waiting");buttonText.textContent="WAIT...";
  buttonHint.textContent="Don't click until green";statusText.textContent=mode==="daily"?"Daily challenge: stay ready.":"Stay ready. The signal is random.";
  const delay=mode==="daily"&&dailyDelays?dailyDelays[round-1]:MIN_DELAY+Math.random()*(MAX_DELAY-MIN_DELAY);
  timerId=setTimeout(()=>{
    timerId=null;if(state!=="waiting")return;setState("go");buttonText.textContent="CLICK!";
    buttonHint.textContent="NOW!";statusText.textContent="GO!";startedAt=performance.now();
  },delay);
}
function falseStart(){
  clearTimeout(timerId);timerId=null;setState("false-start");buttonText.textContent="TOO SOON";
  buttonHint.textContent="False start";statusText.textContent="Wait for green. Restarting this round...";
  clearTimeout(transitionId);transitionId=setTimeout(()=>{transitionId=null;if(state==="false-start")prepareRound();},800);
}
function recordReaction(){
  if(state!=="go")return;results.push(performance.now()-startedAt);
  if(round>=TOTAL_ROUNDS){finishGame();return;}
  round++;renderRound();setState("ready");buttonText.textContent=`${Math.round(results.at(-1))} ms`;
  buttonHint.textContent="Next round...";statusText.textContent="Get ready.";
  clearTimeout(transitionId);transitionId=setTimeout(()=>{transitionId=null;if(state==="ready")prepareRound();},550);
}
async function finishGame(){
  clearTimers();const average=results.reduce((a,b)=>a+b,0)/results.length;
  const fastest=Math.min(...results);const roundedAverage=Math.round(average);
  // Always read the current PB directly from localStorage.
  // This keeps the comparison synchronized with the BEST value shown in the UI.
  const storedBest=Number(localStorage.getItem("reactionRushBest"));
  const currentBest=Number.isFinite(storedBest)&&storedBest>0?storedBest:null;
  if(currentBest===null||roundedAverage<currentBest){
    best=roundedAverage;
    localStorage.setItem("reactionRushBest",String(best));
    renderBest();
    resultMessage.textContent="NEW PERSONAL BEST!";
  }else{
    best=currentBest;
    renderBest();
    const gap=Math.abs(roundedAverage-currentBest);
    resultMessage.textContent=`You were ${formatScoreMs(gap)} away from your best.`;
  }
  resultTime.textContent=formatMs(roundedAverage);avgStat.textContent=formatMs(average);
  fastStat.textContent=formatMs(fastest);roundStat.textContent=`${results.length}/${TOTAL_ROUNDS}`;
  setState("ready");buttonText.textContent="DONE";buttonHint.textContent="See your result below";
  statusText.textContent="Can you beat it?";resultPanel.classList.remove("hidden");startArea.style.display="none";againButton.textContent="PLAY AGAIN";challengeButton.textContent="CHALLENGE A FRIEND";shareButton.textContent="SHARE RESULT";
  await submitScore();
}
async function submitScore(){
  submitStatus.textContent=mode==="daily"?"Submitting today's score...":"Validating run...";
  try{
    const response=await fetch(`${API_URL}/runs/submit`,{
      method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({player_id:playerId,username:getName(),run_id:runId,results_ms:results})
    });
    if(!response.ok){const err=await response.json().catch(()=>({}));throw new Error(err.detail||"score rejected");}
    const data=await response.json();
    const label = mode==="daily" ? "Daily" : "Global";
    const runRank = data.run_rank ?? data.rank;
    const bestRank = data.best_rank ?? data.rank;

    if (data.challenge_result) {
      const ch=data.challenge_result;
      submitStatus.textContent="Challenge complete";
      rankMessage.textContent=ch.won
        ? `YOU WON by ${formatScoreMs(ch.margin_ms)}! ${ch.challenger_username}: ${formatScoreMs(ch.challenger_average_ms)}`
        : ch.tied
          ? `TIE! You both averaged ${formatScoreMs(ch.challenger_average_ms)}.`
          : `You lost by ${formatScoreMs(ch.margin_ms)}. ${ch.challenger_username}: ${formatScoreMs(ch.challenger_average_ms)}`;
    } else if (data.new_personal_best) {
      if(mode==="daily" && data.best_rank != null){
        submitStatus.textContent=`Daily best rank #${data.best_rank} / ${data.total_players}`;
        rankMessage.textContent=`🔥 NEW DAILY BEST! You're #${data.best_rank} today.`;
      }else{
        submitStatus.textContent=`Score accepted - ${label} best rank #${bestRank} / ${data.total_players}`;
        rankMessage.textContent=`New best! This run is #${runRank} / ${data.total_players}.`;
      }
    } else {
      if(mode==="daily" && data.best_rank != null){
        submitStatus.textContent=`Daily rank #${data.best_rank} / ${data.total_players}`;
        rankMessage.textContent=`Your daily best is #${data.best_rank} today.`;
      }else{
        submitStatus.textContent=`Score accepted - Run rank #${runRank} / ${data.total_players}`;
        rankMessage.textContent=`Your saved best is #${bestRank} / ${data.total_players}.`;
      }
    }

    await loadLeaderboard();
  }catch(e){console.error("START GAME ERROR:", e);submitStatus.textContent=`Score not accepted: ${e.message}`;}
}
async function loadLeaderboard(){
  leaderboardStatus.textContent="Loading...";
  try{
    const endpoint=mode==="daily"?`${API_URL}/daily?player_id=${encodeURIComponent(playerId)}`:`${API_URL}/leaderboard?limit=100`;
    const response=await fetch(endpoint);if(!response.ok)throw new Error();
    const data=await response.json();leaderboardList.innerHTML="";
    if(mode==="daily"){
      challengeDate.textContent=data.challenge_date;
      challengeTitle.textContent="Same five-round sequence for everyone.";
      leaderboardEyebrow.textContent="DAILY";
      leaderboardTitle.textContent="Today's Challenge";
    }else{
      leaderboardEyebrow.textContent="GLOBAL";
      leaderboardTitle.textContent="Leaderboard";
    }
    if(!data.entries.length)leaderboardList.innerHTML='<li class="empty">No scores yet. Be the first.</li>';
    else data.entries.forEach(entry=>{
      const li=document.createElement("li");
      li.innerHTML=`<span class="rank">#${entry.rank}</span><span class="player"></span><span class="score">${formatScoreMs(entry.average_ms)}</span>`;
      const name=li.querySelector(".player");name.textContent=entry.username;
      if(mode==="daily" && entry.player_id===playerId){
        li.classList.add("me");
      }
      const meta=document.createElement("small");meta.textContent=`fastest ${formatScoreMs(entry.fastest_ms)}`;
      name.appendChild(meta);if(entry.player_id===playerId)li.classList.add("me");
      leaderboardList.appendChild(li);
    });
    if(mode==="daily"){
      if(data.my_rank){
        leaderboardStatus.textContent=`YOUR RANK #${data.my_rank} / ${data.total_players}`;
      }else{
        leaderboardStatus.textContent=`${data.total_players} players today`;
      }
    }else{
      leaderboardStatus.textContent=`Live - ${data.total_players} players`;
    }
  }catch(e){console.error("START GAME ERROR:", e);
    leaderboardStatus.textContent="Backend offline";
    leaderboardList.innerHTML='<li class="empty">Start the backend to load the leaderboard.</li>';
  }
}


async function createChallenge(){
  challengeButton.disabled=true;
  challengeButton.textContent="CREATING...";
  try{
    const response=await fetch(`${API_URL}/challenges?player_id=${encodeURIComponent(playerId)}`,{method:"POST"});
    if(!response.ok){const err=await response.json().catch(()=>({}));throw new Error(err.detail||"Unable to create challenge");}
    const data=await response.json();
    const link=`${location.origin}${location.pathname}?challenge=${encodeURIComponent(data.code)}`;
    await shareLink(link,`Reaction Rush: ${data.challenger_username} got ${data.average_ms} ms. Can you beat me?`);
    challengeButton.textContent="CHALLENGE CREATED";
  }catch(e){console.error("START GAME ERROR:", e);
    submitStatus.textContent=`Challenge error: ${e.message}`;
    challengeButton.textContent="CHALLENGE A FRIEND";
  }finally{challengeButton.disabled=false;}
}
async function shareLink(link,text){
  if(navigator.share){
    try{await navigator.share({title:"Reaction Rush Challenge",text,url:link});return true;}catch(e){}
  }
  try{
    await navigator.clipboard.writeText(`${text}\n${link}`);
    shareButton.textContent="COPIED LINK";
    setTimeout(()=>shareButton.textContent="SHARE",1800);
    return true;
  }catch(e){console.error("START GAME ERROR:", e);prompt("Copy this challenge link:",link);return false;}
}
async function shareCurrentResult(){
  if(challengeCode){
    await shareLink(location.href,"I just played a Reaction Rush challenge. Can you beat my score?");
    return;
  }
  try{
    const response=await fetch(`${API_URL}/challenges?player_id=${encodeURIComponent(playerId)}`,{method:"POST"});
    if(!response.ok)throw new Error("Play a game first");
    const data=await response.json();
    const link=`${location.origin}${location.pathname}?challenge=${encodeURIComponent(data.code)}`;
    await shareLink(link,`Reaction Rush: ${data.challenger_username} got ${data.average_ms} ms. Can you beat me?`);
  }catch(e){console.error("START GAME ERROR:", e);submitStatus.textContent=`Share error: ${e.message}`;}
}
async function loadIncomingChallenge(){
  // Never show the incoming challenge panel on a normal game URL.
  incomingChallenge.classList.add("hidden");
  challengeData = null;
  if(!challengeCode)return;
  try{
    const response=await fetch(`${API_URL}/challenges/${encodeURIComponent(challengeCode)}`);
    if(!response.ok){const err=await response.json().catch(()=>({}));throw new Error(err.detail||"Challenge unavailable");}
    challengeData=await response.json();
    incomingTitle.textContent=`${challengeData.challenger.username} challenges you`;
    incomingMeta.textContent=`Their average: ${formatScoreMs(challengeData.challenger.average_ms)} - Can you beat it?`;
    incomingChallenge.classList.remove("hidden");
    mode="challenge";
    globalMode.classList.remove("active");dailyMode.classList.remove("active");
    challengeButton.style.display="none";
  }catch(e){console.error("START GAME ERROR:", e);
    incomingTitle.textContent="Challenge unavailable";
    incomingMeta.textContent=e.message;
    acceptChallengeButton.style.display="none";
    incomingChallenge.classList.remove("hidden");
  }
}
function acceptIncomingChallenge(){
  if(!challengeData)return;
  mode="challenge";
  incomingChallenge.classList.add("hidden");
  resultPanel.classList.add("hidden");
  startArea.style.display="flex";
  round=1;results=[];runId=null;renderRound();
  buttonText.textContent="START";
  buttonHint.textContent="5 rounds - beat your friend";
  statusText.textContent=`Beat ${challengeData.challenger.username}'s ${formatScoreMs(challengeData.challenger.average_ms)} average.`;
}

globalMode.addEventListener("click",()=>setMode("global"));
dailyMode.addEventListener("click",()=>setMode("daily"));
gameButton.addEventListener("click",()=>{
  if(state==="ready"&&results.length===0)startGame();
  else if(state==="waiting")falseStart();
  else if(state==="go")recordReaction();
});
againButton.addEventListener("click",startGame);
challengeButton.addEventListener("click",createChallenge);
shareButton.addEventListener("click",shareCurrentResult);
acceptChallengeButton.addEventListener("click",acceptIncomingChallenge);
newPlayerButton.addEventListener("click",createNewPlayer);

renderBest();
challengeBanner.classList.add("hidden");
loadLeaderboard();
loadIncomingChallenge();














