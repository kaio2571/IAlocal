(function(){
"use strict";
if(document.body.dataset.page!=="chat")return;
const DB="ialocal-avatar-v1",STORE="assets",KEY="metahuman-v9";
const dock=document.createElement("section");dock.id="ialocalAvatarDock";dock.innerHTML='<div id="ialocalAvatarToolbar"><span id="ialocalAvatarTitle">IAlocal · Avatar</span><button id="ialocalAvatarPin" title="Fixar posição">⌖</button><button id="ialocalAvatarReload" title="Recarregar">↻</button><button id="ialocalAvatarClose" title="Ocultar">×</button></div><iframe id="ialocalAvatarFrame" title="MetaHuman flutuante" sandbox="allow-scripts" referrerpolicy="no-referrer"></iframe><span id="ialocalAvatarStatus">Aguardando MetaHuman</span>';
const setup=document.createElement("div");setup.id="ialocalAvatarSetup";setup.innerHTML='<span id="ialocalAvatarHelp">Importe o HTML V9 do MetaHuman. O arquivo fica somente neste navegador.</span><button id="ialocalAvatarImport">Importar MetaHuman</button><button id="ialocalAvatarForget" hidden>Remover</button><input id="ialocalAvatarFile" type="file" accept=".html,.htm,text/html">';
document.body.append(dock,setup);
const $=id=>document.getElementById(id),frame=$("ialocalAvatarFrame"),status=$("ialocalAvatarStatus"),input=$("ialocalAvatarFile");
let pinned=false,visible=false,ready=false,raf=0,last={x:innerWidth*.72,y:innerHeight*.55},pos={x:last.x,y:last.y},target={x:last.x,y:last.y},emotion=""; 
function db(){return new Promise((ok,no)=>{const r=indexedDB.open(DB,1);r.onupgradeneeded=()=>r.result.createObjectStore(STORE);r.onsuccess=()=>ok(r.result);r.onerror=()=>no(r.error)})}
async function put(blob){const d=await db();return new Promise((ok,no)=>{const t=d.transaction(STORE,"readwrite");t.objectStore(STORE).put(blob,KEY);t.oncomplete=()=>{d.close();ok()};t.onerror=()=>{d.close();no(t.error)}})}
async function get(){const d=await db();return new Promise((ok,no)=>{const r=d.transaction(STORE).objectStore(STORE).get(KEY);r.onsuccess=()=>{d.close();ok(r.result||null)};r.onerror=()=>{d.close();no(r.error)}})}
async function del(){const d=await db();return new Promise((ok,no)=>{const t=d.transaction(STORE,"readwrite");t.objectStore(STORE).delete(KEY);t.oncomplete=()=>{d.close();ok()};t.onerror=()=>no(t.error)})}
function prepare(source){
 const bridge='window.addEventListener("message",function(e){if(e.source!==parent||!e.data)return;var d=e.data;if(d.type==="ialocal-avatar-pose"&&typeof receiveAIMessage==="function")receiveAIMessage({type:"pose",pose:d.pose||{}});if(d.type==="ialocal-avatar-gaze"&&root){root.rotation.y=THREE.MathUtils.lerp(root.rotation.y,THREE.MathUtils.clamp(Number(d.x)||0,-.22,.22),.22);root.rotation.x=THREE.MathUtils.lerp(root.rotation.x,THREE.MathUtils.clamp(Number(d.y)||0,-.12,.12),.22);}if(d.type==="ialocal-avatar-neutral"&&typeof receiveAIMessage==="function")receiveAIMessage({type:"pose",pose:{}})});';
 let s=source.replace("scene.background = new THREE.Color(0x080d15);","scene.background = null;").replace("alpha: false,","alpha: true,").replace("powerPreference: 'high-performance'","powerPreference: 'low-power'");
 s=s.replace("</head>","<style>html,body{width:100%;height:100%;margin:0;overflow:hidden!important;background:transparent!important}#stage{position:absolute!important;inset:0!important;background:transparent!important}#stage canvas{pointer-events:none}#top,#controls,#right,#status,#empty{display:none!important}</style></head>");
 const i=s.lastIndexOf("</script>");if(i<0)throw Error("Módulo de renderização não encontrado no HTML V9");return s.slice(0,i)+bridge+s.slice(i);
}
function send(d){if(frame.contentWindow)frame.contentWindow.postMessage(d,"*")}
function show(){visible=true;dock.classList.add("is-visible");setup.hidden=true;locate();follow()}
function hide(){visible=false;dock.classList.remove("is-visible");setup.hidden=false;cancelAnimationFrame(raf);raf=0}
function locate(){target.x=Math.max(8,Math.min(innerWidth-dock.offsetWidth-8,last.x+18));target.y=Math.max(54,Math.min(innerHeight-dock.offsetHeight-8,last.y+18))}
function follow(){if(raf||pinned||!visible)return;const tick=()=>{raf=0;if(!visible||pinned)return;pos.x+=(target.x-pos.x)*.17;pos.y+=(target.y-pos.y)*.17;dock.style.transform="translate3d("+Math.round(pos.x)+"px,"+Math.round(pos.y)+"px,0)";raf=requestAnimationFrame(tick)};raf=requestAnimationFrame(tick)}
function load(s){frame.srcdoc=prepare(s);show();ready=false;status.textContent="Carregando modelo 3D…"}
$("ialocalAvatarImport").onclick=()=>input.click();
input.onchange=async()=>{const f=input.files&&input.files[0];if(!f)return;if(f.size>100*1024*1024||!/\.html?$/i.test(f.name)){status.textContent="Selecione um HTML até 100 MB";return}try{status.textContent="Salvando no navegador…";await put(f);$("ialocalAvatarForget").hidden=false;load(await f.text())}catch(e){status.textContent="Falha na importação: "+e.message}input.value=""};
$("ialocalAvatarForget").onclick=async()=>{await del();frame.removeAttribute("srcdoc");hide();$("ialocalAvatarForget").hidden=true};
$("ialocalAvatarPin").onclick=()=>{pinned=!pinned;$("ialocalAvatarPin").textContent=pinned?"↗":"⌖";if(pinned){cancelAnimationFrame(raf);raf=0}else{locate();follow()}};
$("ialocalAvatarReload").onclick=async()=>{const b=await get();if(b)load(await b.text())};
$("ialocalAvatarClose").onclick=hide;
frame.onload=()=>{ready=true;status.textContent="MetaHuman ativo · seguindo cursor";send({type:"ialocal-avatar-neutral"})};
window.addEventListener("pointermove",e=>{last={x:e.clientX,y:e.clientY};if(!pinned){locate();follow()}send({type:"ialocal-avatar-gaze",x:(e.clientX/innerWidth-.5)*.44,y:(.5-e.clientY/innerHeight)*.24})},{passive:true});
window.addEventListener("resize",()=>{if(!pinned){locate();follow()}});
const poses={happy:{mouthSmileLeft:.58,mouthSmileRight:.58,cheekSquintLeft:.16,cheekSquintRight:.16},sad:{browInnerUp:.48,mouthFrownLeft:.3,mouthFrownRight:.3},surprise:{browInnerUp:.5,eyeWideLeft:.35,eyeWideRight:.35,jawOpen:.15},curious:{browInnerUp:.25,browOuterUpLeft:.15,browOuterUpRight:.15},focused:{browDownLeft:.22,browDownRight:.22,eyeSquintLeft:.12,eyeSquintRight:.12},neutral:{}};
function classify(t){if(/erro|falha|problema|risco|desculp|triste|infelizmente/i.test(t))return"sad";if(/surpre|incr[ií]vel|uau|inesperad/i.test(t))return"surprise";if(/obrigad|ótim|excelente|perfeito|feliz|sucesso|parab[eé]ns/i.test(t))return"happy";if(/por qu[eê]|como|investig|analis|entender|curios/i.test(t))return"curious";if(/aten[cç][aã]o|importante|cr[ií]tico|seguran[cç]a|precisamos/i.test(t))return"focused";return"neutral"}
function pose(t){if(!ready)return;const e=classify(t);if(e!==emotion){emotion=e;send({type:"ialocal-avatar-pose",pose:poses[e]})}}
function watch(response){if(!response||!response.body)return;(async()=>{const reader=response.clone().body.getReader(),decoder=new TextDecoder();let buf="",spoken="";try{while(true){const r=await reader.read();if(r.done)break;buf+=decoder.decode(r.value,{stream:true});let n;while((n=buf.indexOf("\n"))>=0){const line=buf.slice(0,n).trim();buf=buf.slice(n+1);if(!line)continue;let e;try{e=JSON.parse(line)}catch{continue}if(e.type==="delta"){spoken=(spoken+(e.content||"")).slice(-12000);pose(spoken);send({type:"ialocal-avatar-pose",pose:{jawOpen:.10+Math.min(.18,String(e.content||"").length/100)}})}if(e.type==="complete")send({type:"ialocal-avatar-neutral"})}}}catch(e){console.debug("Avatar stream observer",e)}finally{send({type:"ialocal-avatar-neutral"});emotion=""}})()}
const originalFetch=window.fetch.bind(window);window.fetch=function(input,init){return originalFetch(input,init).then(r=>{let u="";try{u=typeof input==="string"?input:input.url}catch{}if(u.includes("/v1/chat/stream"))watch(r);return r})};
(async()=>{try{const b=await get();if(b){$("ialocalAvatarForget").hidden=false;$("ialocalAvatarHelp").textContent="MetaHuman salvo localmente. O avatar acompanha o cursor.";load(await b.text())}}catch(e){status.textContent="Não foi possível recuperar o avatar"}})();
})();