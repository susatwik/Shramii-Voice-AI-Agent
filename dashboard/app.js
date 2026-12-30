"use strict";
const $=id=>document.getElementById(id);
let snapshot={visits:[],calls:[],waiting:[]},selectedKey="",noAnswer=false,busy=false,requestId=null,active=false,pending=null,invalidCount=0,prompts={},lastPrompt=null,voiceGeneration=0;
const slots=["09:00-11:00","11:00-13:00","14:00-16:00","16:00-18:00"];
function lang(){return $("language").value.slice(0,2)}
function phrase(code){return prompts[lang()]?.[code]||prompts.en?.[code]||""}
function safe(el,t){el.textContent=t??"";return el}
function addChat(text,role="agent",say=false){const d=document.createElement("div");d.className="bubble "+role;safe(d,text);$("chat").append(d);$("chat").scrollTop=$("chat").scrollHeight;if(say)speak(text)}
// SpeechSynthesis has no gender metadata. Only explicitly-labelled or known
// female voices are eligible; never fall back to the system default (often male).
const femaleNames=/(?:\bfemale\b|\b(?:zira|aria|jenny|sara|michelle|hazel|susan|sonia|libby|swara|neerja|heera|kalpana|shruti|veena|lekha|samantha|karen|moira|tessa|fiona|serena|victoria|sangeeta|vaani|priya)(?:neural|natural)?\b)/i;
function femaleVoices(){
  if(!("speechSynthesis" in window))return [];
  return speechSynthesis.getVoices().filter(v=>v.lang.toLowerCase().split(/[-_]/)[0]===lang() && !/\bmale\b/i.test(v.name) && femaleNames.test(v.name))
    .sort((a,b)=>Number(b.lang.toLowerCase()===$("language").value.toLowerCase())-Number(a.lang.toLowerCase()===$("language").value.toLowerCase())||Number(/neural|natural|online/i.test(b.name))-Number(/neural|natural|online/i.test(a.name)));
}
const onlineVoices={hi:"Swara · Hindi (online female)",te:"Shruti · Telugu (online female)"};
let onlineAudio=null,onlineUrl=null,onlineController=null;
function onlineSelected(){return $("femaleVoice").value==="online-"+lang()&&!!onlineVoices[lang()]}
function updateVoices(){
  const select=$("femaleVoice"),prev=select.value,voices=femaleVoices();select.replaceChildren();
  for(const v of voices){const option=make("option",v.name);option.value=v.voiceURI;select.append(option)}
  if(onlineVoices[lang()]){const option=make("option",onlineVoices[lang()]);option.value="online-"+lang();select.append(option)}
  if(!select.options.length){const option=make("option","No supported female voice");option.value="";select.append(option);select.disabled=true;safe($("voiceStatus"),"No recognized female "+$("language").selectedOptions[0].textContent+" voice is available. Install a supported system voice or open in Edge; text still works. A male voice will not be used.");return}
  select.disabled=false;if([...select.options].some(o=>o.value===prev))select.value=prev;
  safe($("voiceStatus"),"Female voice: "+select.selectedOptions[0].textContent+(onlineSelected()?" · Internet required":""));
}
function releaseOnline(){
  if(onlineController){onlineController.abort();onlineController=null}
  if(onlineAudio){onlineAudio.pause();onlineAudio=null}
  if(onlineUrl){URL.revokeObjectURL(onlineUrl);onlineUrl=null}
}
function stopSpeaking(){voiceGeneration++;if("speechSynthesis" in window)speechSynthesis.cancel();releaseOnline()}
async function speakOnline(text,language,generation){
  const name=onlineVoices[language],controller=new AbortController();onlineController=controller;
  safe($("voiceStatus"),"Preparing female voice · "+name);
  try{
    const r=await fetch("/api/voice",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({language,text}),signal:controller.signal});
    if(!r.ok)throw new Error("Voice unavailable");
    const blob=await r.blob();
    if(generation!==voiceGeneration)return;
    onlineController=null;onlineUrl=URL.createObjectURL(blob);const audio=new Audio(onlineUrl);onlineAudio=audio;
    audio.onended=()=>{if(generation===voiceGeneration){releaseOnline();safe($("voiceStatus"),"Female voice: "+name)}};
    audio.onerror=()=>{if(generation===voiceGeneration){releaseOnline();safe($("voiceStatus"),"Female audio could not play. Try Replay last prompt.")}};
    await audio.play();
    if(generation===voiceGeneration&&onlineAudio===audio)safe($("voiceStatus"),"Speaking · "+name);
  }catch(e){if(generation===voiceGeneration){releaseOnline();safe($("voiceStatus"),"Online voice unavailable or playback blocked. Check internet access and try Replay last prompt.")}}
}
function speak(text){
  if(!text)return;
  lastPrompt={text,language:lang()};
  if(!$("voice").checked)return;
  if(onlineSelected()){stopSpeaking();speakOnline(text,lang(),voiceGeneration);return}
  if(!("speechSynthesis" in window)){safe($("voiceStatus"),"Voice playback unavailable; text remains available.");return}
  const selected=femaleVoices().find(v=>v.voiceURI===$("femaleVoice").value);
  if(!selected){updateVoices();if(onlineSelected()){stopSpeaking();speakOnline(text,lang(),voiceGeneration)}return}
  stopSpeaking();const generation=voiceGeneration;
  const u=new SpeechSynthesisUtterance(text);u.voice=selected;u.lang=selected.lang;u.rate=.91;u.pitch=1;
  u.onstart=()=>{if(generation===voiceGeneration)safe($("voiceStatus"),"Speaking · "+selected.name)};
  u.onend=()=>{if(generation===voiceGeneration)safe($("voiceStatus"),"Female voice: "+selected.name)};
  u.onerror=e=>{if(generation===voiceGeneration && !["canceled","interrupted"].includes(e.error)){
    if(onlineVoices[lang()]){$("femaleVoice").value="online-"+lang();stopSpeaking();speakOnline(text,lang(),voiceGeneration)}
    else safe($("voiceStatus"),"Female voice playback failed ("+e.error+"). Text is available; try Replay.")
  }};
  speechSynthesis.speak(u);
}
async function api(path,opts={}){const r=await fetch(path,opts);const data=await r.json();if(!r.ok)throw new Error(typeof data.detail==="string"?data.detail:"Request failed");return data}
function make(tag,txt,cls){const el=document.createElement(tag);if(cls)el.className=cls;safe(el,txt);return el}
function render(){safe($("status"),snapshot.mode==="database"?"PostgreSQL + MongoDB":"Graph preview · in memory");$("status").className="status ok";const v=snapshot.visits;
safe($("mVisits"),v.filter(x=>x.id.startsWith("V")).length);safe($("mReady"),v.filter(x=>x.dispatchable).length);safe($("mHuman"),v.filter(x=>["human","urgent","opt_out"].includes(x.status)).length);safe($("mWaiting"),snapshot.waiting.filter(x=>x.allocated_visit_id).length);
const prev=$("visit").value;$("visit").replaceChildren();v.filter(x=>x.id.startsWith("V")&&x.status!=="cancelled"&&!x.do_not_call).forEach(x=>{const opt=make("option",x.id+" — "+x.name+" · "+x.status);opt.value=x.id;$("visit").append(opt)});if([...$("visit").options].some(x=>x.value===prev))$("visit").value=prev;
const s=$("schedule");s.replaceChildren(make("div","Time"),...["T1","T2","T3"].map(t=>make("div","Tech "+t.slice(1))));for(const time of slots){s.append(make("div",time));for(const t of ["T1","T2","T3"]){const x=v.find(x=>x.technician_id===t&&x.slot===time);const cell=make("div","","slot "+(x?(x.dispatchable?"dispatch":"held"):""));cell.append(make("strong",x?x.id:"Free"));if(x)cell.append(make("small",x.status.replaceAll("_"," ")));s.append(cell)}}
$("waitlist").replaceChildren(...snapshot.waiting.map(w=>{let row=make("div","","waitrow");row.append(make("span",w.name+" · "+w.preferred_slot),make("strong",w.allocated_visit_id?"Allocated":"Waiting"));return row}));
const res=$("results");res.replaceChildren();if(!snapshot.calls.length)res.append(make("p","No call responses recorded yet."));for(const c of [...snapshot.calls].reverse()){const d=make("details","","result");const sum=make("summary","");sum.append(make("strong",c.visit_id+" · "+c.call_response.replaceAll("_"," ")),make("span",c.disposition.replaceAll("_"," "),"tag "+c.disposition));d.append(sum,make("p",c.reason),make("pre",JSON.stringify(publicResult(c.result||c,c.request_id),null,2)));res.append(d)}}
async function refresh(){try{await api("/health");snapshot=await api("/api/dashboard");render()}catch(e){safe($("status"),"Connection unavailable");$("status").className="status fail";safe($("voiceStatus"),e.message)}}
function uid(){return crypto.randomUUID?crypto.randomUUID():Date.now()+"-"+Math.random().toString(36).slice(2)}
function publicResult(r,request){
  return {request_id:request??r.request_id,visit_id:r.visit_id,call_response:r.call_response,customer_input:r.text??"",key:r.key??"",invalid_attempt:r.invalid_attempt??1,disposition:r.disposition,human:r.human,reason:r.reason,details:r.details??null,customer_response:r.customer_response??null,rag:r.rag??null,waitlist_allocation:r.waitlist_allocation??null,model_source:r.model_source??"local",replay:!!r.replay};
}
function resetSelection(){selectedKey="";noAnswer=false;document.querySelectorAll("[data-key]").forEach(b=>b.classList.remove("active"))}
function start(){
  if(busy||pending||!$("visit").value||!phrase("intro"))return;
  active=true;requestId=uid();invalidCount=0;resetSelection();
  $("chat").replaceChildren();$("detail").value="";safe($("callState"),"Calling");
  addChat(phrase("intro"),"agent",true);
}
function pick(key,na=false){
  if(busy)return;
  if(pending){safe($("voiceStatus"),"Retry the pending response before changing its inputs.");return}
  if(!active){safe($("voiceStatus"),"Start a simulated call first.");return}
  stopSpeaking();selectedKey=key;noAnswer=na;
  document.querySelectorAll("[data-key]").forEach(b=>b.classList.toggle("active",!na&&b.dataset.key===key));
  addChat(na?"No answer":"Pressed "+key,"user");
  if(key==="1"||key==="3"){
    safe($("callState"),"Collecting details");addChat(phrase(key==="1"?"details_confirm":"details_reschedule"),"agent",true);$("detail").focus();
  }else{
    // Record every rejected dial key immediately, before permitting a new attempt.
    if(!na&&key!=="2")invalidCount++;
    $("detail").value="";send();
  }
}
function setBusy(v){
  busy=v;
  ["batch","submit","startCall","refresh","mic","noAnswer","evaluate","visit","language","detail"].forEach(id=>$(id).disabled=v);
  document.querySelectorAll(".keypad button").forEach(b=>b.disabled=v);
}
function displayResult(r,request){
  safe($("latestJson"),JSON.stringify(publicResult(r,request),null,2));$("copyJson").disabled=false;
}
function sayResult(r){
  const reply=r.customer_response;
  if(!reply){addChat(r.reason||"No response available.");return}
  const slotText=reply.available_slots?.length?" ["+reply.available_slots.join(" · ")+"]":"";
  addChat(reply.text+slotText,"agent",r.call_response!=="no_answer");
}
async function send(){
  if(busy)return;
  if(!pending&&(!active||(!selectedKey&&!noAnswer))){safe($("voiceStatus"),"Please select a dial key first.");return}
  const retrying=!!pending;
  pending=pending||{visit_id:$("visit").value,request_id:requestId,key:selectedKey,text:$("detail").value,no_answer:noAnswer,response_language:lang(),invalid_attempt:Math.max(1,Math.min(invalidCount,3))};
  setBusy(true);safe($("callState"),"Processing");const payload=pending;
  if(payload.text&&!retrying){addChat(payload.text,"user")}
  try{
    const r=await api("/api/call",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
    pending=null;displayResult(r,payload.request_id);sayResult(r);
    safe($("callState"),r.disposition.replaceAll("_"," "));
    const code=r.customer_response?.code;
    active=["invalid_key","contradiction","missing_details","slot_full","known_faq"].includes(code);
    if(code==="invalid_key"||code==="invalid_limit"){
      safe($("callState"),code==="invalid_limit"?"Human review":"Try a valid key");
      resetSelection();
    }else if(active){
      safe($("callState"),code==="contradiction"?"Choose reschedule or cancel":"Awaiting corrected details");
      // A new selection must be explicit after a contradiction.
      if(code==="contradiction")resetSelection();
    }
    if(active)requestId=uid();
    await refresh();
  }catch(e){addChat(e.message);safe($("callState"),"Retry available");safe($("voiceStatus"),"Retry with the same request ID and saved input; no duplicate booking.")}
  finally{setBusy(false);if(pending){$("visit").disabled=true;$("language").disabled=true;$("detail").disabled=true;$("startCall").disabled=true;$("batch").disabled=true;$("noAnswer").disabled=true;document.querySelectorAll("[data-key]").forEach(b=>b.disabled=true)}}
}
$("startCall").onclick=start;
$("visit").onchange=()=>{if(!pending){stopSpeaking();active=false;resetSelection();safe($("callState"),"Ready")}};
$("language").onchange=()=>{stopSpeaking();lastPrompt=null;updateVoices()};
$("femaleVoice").onchange=()=>{stopSpeaking();safe($("voiceStatus"),"Female voice: "+$("femaleVoice").selectedOptions[0]?.textContent)};
$("voice").onchange=()=>{if(!$("voice").checked)stopSpeaking();else updateVoices()};
$("replayVoice").onclick=()=>{if(lastPrompt&&lastPrompt.language===lang())speak(lastPrompt.text);else if(phrase("intro"))speak(phrase("intro"))};
if("speechSynthesis" in window)speechSynthesis.addEventListener("voiceschanged",updateVoices);
document.querySelectorAll("[data-key]").forEach(b=>b.onclick=()=>pick(b.dataset.key));
$("noAnswer").onclick=()=>pick("",true);$("submit").onclick=send;$("refresh").onclick=refresh;
document.addEventListener("keydown",e=>{if(["INPUT","TEXTAREA","SELECT","BUTTON"].includes(e.target.tagName)||e.ctrlKey||e.altKey||e.metaKey||e.repeat||busy||pending)return;if(/^[0-9*#]$/.test(e.key)){e.preventDefault();pick(e.key)}});
$("copyJson").onclick=async()=>{try{await navigator.clipboard.writeText($("latestJson").textContent);safe($("voiceStatus"),"JSON copied.")}catch{safe($("voiceStatus"),"Copy unavailable; select the JSON text to copy manually.")}};
$("evaluate").onclick=async()=>{
  $("evaluate").disabled=true;safe($("evaluationSummary"),"Running checked cases…");
  try{
    const report=await api("/api/evaluate");safe($("evaluationSummary"),report.passed+" / "+report.total+" cases passed · isolated graph; no bookings changed.");
    $("evaluation").replaceChildren();
    for(const c of report.cases){const d=make("details","","result"),sum=make("summary","");sum.append(make("strong",c.case+". "+c.description),make("span",c.passed?"PASS":"FAIL","tag "+(c.passed?"pass":"fail")));d.append(sum,make("p","Expected: "+c.expected_disposition+" / "+c.expected_code+" · Actual: "+c.result.disposition+" / "+c.result.customer_response.code),make("p",c.result.customer_response.text),make("pre",JSON.stringify(c,null,2)));$("evaluation").append(d)}
  }catch(e){safe($("evaluationSummary"),e.message)}finally{$("evaluate").disabled=false}
};
$("mic").onclick=()=>{const R=window.SpeechRecognition||window.webkitSpeechRecognition;if(!R){safe($("voiceStatus"),"Speech recognition is unavailable; enter a typed response.");return}const r=new R();r.lang=$("language").value;r.interimResults=false;r.onresult=e=>{$("detail").value=e.results[0][0].transcript;safe($("voiceStatus"),"Transcript ready. Review it before sending.")};r.onerror=e=>safe($("voiceStatus"),"Microphone unavailable ("+e.error+"); type the response instead.");try{r.start();safe($("voiceStatus"),"Listening…")}catch{safe($("voiceStatus"),"Could not start microphone. Type the response instead.")}};
$("ask").onclick=async()=>{try{const r=await api("/api/faq?q="+encodeURIComponent($("faq").value));safe($("faqAnswer"),(r.translations?.[lang()]||r.answer)+(r.sources.length?" · Source: "+r.sources.join(", "):""))}catch(e){safe($("faqAnswer"),e.message)}};
$("batch").onclick=async()=>{if(busy||pending)return;setBusy(true);try{const scenarios=await api("/api/scenarios");for(const s of scenarios){if(snapshot.calls.some(x=>x.visit_id===s.visit_id))continue;safe($("callState"),"Calling "+s.visit_id);const r=await api("/api/call",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...s,request_id:"batch-"+s.visit_id,response_language:lang()})});displayResult(r,"batch-"+s.visit_id);addChat(s.visit_id+" · "+r.disposition.replaceAll("_"," ")+": "+(r.customer_response?.text||r.reason));await refresh()}safe($("callState"),"Batch complete");active=false;speak(phrase("batch_complete"))}catch(e){safe($("voiceStatus"),e.message)}finally{setBusy(false)}};
async function init(){try{prompts=await api("/api/prompts");updateVoices();await refresh()}catch(e){safe($("voiceStatus"),e.message)}}
init();
