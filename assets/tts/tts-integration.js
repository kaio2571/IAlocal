(function(){
"use strict";
if(document.body.dataset.page!=="chat")return;
const ENDPOINT="http://127.0.0.1:47654";
const CLIENT={"X-IAlocal-Client":"web-v1"};
const toggle=document.getElementById("chatTtsToggle");
const voice=document.getElementById("chatTtsVoice");
const status=document.getElementById("chatTtsStatus");
if(!toggle||!voice||!status)return;
let enabled=true,available=false,activeController=null,audioContext=null,nextStart=0,scheduled=[];
let generation=0;
const AudioCtx=window.AudioContext||window.webkitAudioContext;
function setStatus(text){status.textContent=text;}
function setEnabled(value){enabled=Boolean(value)&&available;toggle.setAttribute("aria-pressed",String(enabled));toggle.textContent=enabled?"Voz ligada":"Voz desligada";}
async function check(){
 try{
  const r=await fetch(ENDPOINT+"/health",{cache:"no-store",mode:"cors",credentials:"omit",targetAddressSpace:"loopback"});
  const data=await r.json();available=Boolean(r.ok&&data.ready&&data.engine==="Kokoro-82M");
  setEnabled(enabled);setStatus(available?"Kokoro · pt-BR":"TTS indisponível");
 }catch{available=false;setEnabled(false);setStatus("Inicie o TTS pelo instalador");}
}
function context(){
 if(!audioContext)audioContext=new AudioCtx();
 if(audioContext.state==="suspended")audioContext.resume().catch(()=>{});
 return audioContext;
}
function cancelEngine(){
 fetch(ENDPOINT+"/v1/cancel",{method:"POST",mode:"cors",credentials:"omit",headers:CLIENT,targetAddressSpace:"loopback",keepalive:true}).catch(()=>{});
}
function stopSpeech(){
 generation++;activeController?.abort();activeController=null;scheduled=[];nextStart=0;dispatchJaw(0);cancelEngine();
}
function dispatchJaw(value){
 window.dispatchEvent(new CustomEvent("ialocal-avatar-jaw",{detail:{jawOpen:Math.max(0,Math.min(.42,value))}}));
}
function schedule(samples,sampleRate){
 const ctx=context(),buffer=ctx.createBuffer(1,samples.length,sampleRate);
 buffer.copyToChannel(samples,0);
 const source=ctx.createBufferSource();source.buffer=buffer;source.connect(ctx.destination);
 const start=Math.max(ctx.currentTime+.035,nextStart);
 source.start(start);nextStart=start+buffer.duration;
 scheduled.push({start,end:nextStart,samples,sampleRate});
 source.onended=()=>{scheduled=scheduled.filter(item=>item.end>ctx.currentTime-.1);if(!scheduled.length)dispatchJaw(0)};
}
function animateJaw(){
 if(!audioContext||!scheduled.length){dispatchJaw(0);return;}
 const now=audioContext.currentTime;
 const item=scheduled.find(x=>now>=x.start&&now<x.end);
 if(!item){dispatchJaw(0);return;}
 const center=Math.floor((now-item.start)*item.sampleRate),radius=Math.max(48,Math.floor(item.sampleRate*.012));
 let energy=0,count=0;
 for(let i=Math.max(0,center-radius);i<Math.min(item.samples.length,center+radius);i+=3){const v=item.samples[i];energy+=v*v;count++;}
 const rms=count?Math.sqrt(energy/count):0;
 dispatchJaw(Math.min(.38,Math.max(0,(rms-.008)*1.45)));
}
function decodeSamples(encoded){
 const raw=atob(encoded),bytes=new Uint8Array(raw.length);
 for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
 return new Float32Array(bytes.buffer);
}
async function speak(text,token){
 if(!enabled||!available||!text.trim()||token!==generation)return;
 const controller=new AbortController();activeController=controller;
 try{
  const response=await fetch(ENDPOINT+"/v1/speech",{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
   headers:{...CLIENT,"Content-Type":"application/json"},targetAddressSpace:"loopback",signal:controller.signal,
   body:JSON.stringify({text,voice_id:voice.value})});
  if(!response.ok||!response.body)throw new Error("TTS HTTP "+response.status);
  const reader=response.body.getReader(),decoder=new TextDecoder();let pending="";
  while(token===generation){
   const part=await reader.read();if(part.done)break;
   pending+=decoder.decode(part.value,{stream:true});
   const lines=pending.split("\n");pending=lines.pop()||"";
   for(const line of lines){if(!line.trim())continue;const event=JSON.parse(line);
    if(event.type==="audio"){schedule(decodeSamples(event.samples_f32le),Number(event.sample_rate_hz)||24000);}
    else if(event.type==="error")throw new Error(event.error||"synthesis_failed");
   }
  }
  if(pending.trim()){const event=JSON.parse(pending);if(event.type==="audio")schedule(decodeSamples(event.samples_f32le),Number(event.sample_rate_hz)||24000);}
 }catch(error){if(error.name!=="AbortError"){setStatus("Falha TTS: "+(error.message||"erro"));console.warn("IAlocal TTS",error)}}
 finally{if(activeController===controller)activeController=null;}
}
function extractSentences(buffer,flush){
 const out=[];let start=0;
 const re=/[.!?;:\n]+(?:["'”’)]*)\s+/g;let match;
 while((match=re.exec(buffer))){const end=match.index+match[0].length;const part=buffer.slice(start,end).trim();if(part)out.push(part);start=end;}
 if(flush&&buffer.slice(start).trim())out.push(buffer.slice(start).trim());
 else if(buffer.length-start>420){let cut=buffer.lastIndexOf(" ",start+380);if(cut<=start)cut=Math.min(start+380,buffer.length);const segment=buffer.slice(start,cut);if(segment.trim()){out.push(segment.trim());start=cut;}}
 return {parts:out,remainder:buffer.slice(start)};
}
function observe(response){
 if(!response?.body)return;
 stopSpeech();
 const token=generation;
 (async()=>{
  const reader=response.clone().body.getReader(),decoder=new TextDecoder();let buffer="",queue=Promise.resolve();
  try{
   while(true){const part=await reader.read();if(part.done)break;buffer+=decoder.decode(part.value,{stream:true});
    let frameEnd;
    while((frameEnd=buffer.indexOf("\n"))>=0){const line=buffer.slice(0,frameEnd).trim();buffer=buffer.slice(frameEnd+1);if(!line)continue;
     let event;try{event=JSON.parse(line)}catch{continue}
     if(event.type==="delta"&&typeof event.content==="string"){
      const split=extractSentences((observe.pending||"")+event.content,false);observe.pending=split.remainder;
      for(const phrase of split.parts)queue=queue.then(()=>speak(phrase,token));
     }
     if(event.type==="complete"||event.type==="error"){const tail=extractSentences(observe.pending||"",true);observe.pending="";for(const phrase of tail.parts)queue=queue.then(()=>speak(phrase,token));}
    }
   }
   const tail=extractSentences(observe.pending||"",true);observe.pending="";for(const phrase of tail.parts)queue=queue.then(()=>speak(phrase,token));
  }catch(error){console.debug("IAlocal TTS stream observer",error)}
 })();
}
observe.pending="";
const originalFetch=window.fetch.bind(window);
window.fetch=function(input,init){
 return originalFetch(input,init).then(response=>{
  let url="";try{url=typeof input==="string"?input:input.url}catch{}
  if(url.includes("/v1/chat/stream")&&enabled)observe(response);
  return response;
 });
};
toggle.addEventListener("click",()=>{setEnabled(!enabled);if(!enabled){stopSpeech();setStatus("Voz desligada")}else setStatus("Kokoro · pt-BR")});
voice.addEventListener("change",()=>{setStatus("Voz: "+voice.options[voice.selectedIndex].text)});
window.addEventListener("ialocal-tts-stop",stopSpeech);
window.addEventListener("beforeunload",()=>{activeController?.abort();audioContext?.close()});
window.addEventListener("ialocal-avatar-jaw",()=>{});
const raf=()=>{animateJaw();requestAnimationFrame(raf)};requestAnimationFrame(raf);
check();
})();