(function(root,factory){
"use strict";const api=factory(root);
if(typeof module==="object"&&module.exports)module.exports=api;else root.IAlocalLiveSpeech=api;
})(typeof globalThis!=="undefined"?globalThis:this,function(root){
"use strict";
function now(){return root.performance&&typeof root.performance.now==="function"?root.performance.now():Date.now();}
const EMOJI_PRESENTATION_RE = /\p{Emoji_Presentation}/u;
const EXTENDED_PICTOGRAPHIC_RE = /\p{Extended_Pictographic}/u;
const REGIONAL_INDICATOR_RE = /\p{Regional_Indicator}/u;
const EMOJI_MODIFIER_RE = /\p{Emoji_Modifier}/u;
const KEYCAP_RE = /^[#*0-9]\uFE0F?\u20E3$/u;
function isEmojiCluster(cluster){
if(KEYCAP_RE.test(cluster)||EMOJI_PRESENTATION_RE.test(cluster)||
REGIONAL_INDICATOR_RE.test(cluster)||EMOJI_MODIFIER_RE.test(cluster))return true;
return EXTENDED_PICTOGRAPHIC_RE.test(cluster)&&
(cluster.includes("\uFE0F")||cluster.includes("\u200D"));
}
function stripEmojiClusters(value){
const text=String(value||"");
try{
if(root.Intl&&typeof root.Intl.Segmenter==="function"){
const segmenter=new root.Intl.Segmenter(undefined,{granularity:"grapheme"});
const parts=[];
for(const item of segmenter.segment(text)){
const cluster=item.segment;
parts.push(isEmojiCluster(cluster)?" ":cluster);
}
return parts.join("");
}
}catch(_error){}
return text
.replace(/(?:[#*0-9]\uFE0F?\u20E3)|(?:\p{Regional_Indicator}{2})|(?:\p{Emoji_Presentation}(?:\uFE0F)?(?:\p{Emoji_Modifier})?(?:\u200D\p{Extended_Pictographic}(?:\uFE0F)?(?:\p{Emoji_Modifier})?)*)|(?:\p{Extended_Pictographic}\uFE0F)|(?:\p{Emoji_Modifier})/gu," ")
.replace(/[\u{E0020}-\u{E007F}]/gu," ");
}
function cleanSpeechText(value){
const cleaned=String(value||"").replace(/!\[([^\]]*)\]\([^)]*\)/g,"$1").replace(/\[([^\]]+)\]\([^)]*\)/g,"$1")
.replace(/\u0060{3}[a-zA-Z0-9_+#.-]*[ \t]*\n?/g," ").replace(/\u0060([^\u0060]+)\u0060/g,"$1")
.replace(/^\s*#{1,6}\s*/gm,"").replace(/^\s*[-*+]\s+/gm," ").replace(/^\s*\d+[.)]\s+/gm,"")
.replace(/^\s*>\s?/gm,"").replace(/https?:\/\/\S+/g,"link").replace(/[*_~]/g,"")
.replace(/[|]/g," ");
return stripEmojiClusters(cleaned).replace(/\s+([,.;:!?])/g,"$1").replace(/\s+/g," ").trim();
}
function createSpeechSegmenter(options){
const cfg=options||{},min=Math.max(12,Number(cfg.minChars)||24),max=Math.max(min+24,Number(cfg.maxChars)||260);let buffer="";
function abbreviation(s,i){return /(?:^|\s)(?:dr|dra|sr|sra|prof|profa|etc|ex|vs|e\.g|p\.ex|n[ºo]|art|fig)\.$/.test(s.slice(0,i+1).toLowerCase());}
function boundary(s){
for(let i=0;i<s.length;i++){const c=s[i],n=s[i+1];
if((c==="."||c==="?"||c==="!")&&n!==undefined&&/\s/.test(n)){
if(c==="."&&abbreviation(s,i))continue;
if(c==="."&&i>0&&/\d/.test(s[i-1])&&n!==undefined&&/\d/.test(n))continue;
if(s.slice(0,i+1).trim().length>=min)return i+1;
}
if((c===";"||c===":"||c==="\n")&&n!==undefined&&/\s/.test(n)&&s.slice(0,i).trim().length>=Math.max(min,110))return i+1;
}return -1;
}
function maxCut(s){let i=s.lastIndexOf(" ",max);if(i<min){const next=s.indexOf(" ",max);if(next>=0&&next<=max+80)i=next;else if(s.length>max+80)i=max;}return i>0?i:-1;}
function extract(final){
const out=[];while(buffer.trim()){
const end=boundary(buffer);
if(end>0){const value=cleanSpeechText(buffer.slice(0,end));buffer=buffer.slice(end).replace(/^\s+/,"");if(value)out.push(value);continue;}
if(buffer.length>max){const cut=maxCut(buffer);if(cut>0){const value=cleanSpeechText(buffer.slice(0,cut));buffer=buffer.slice(cut).replace(/^\s+/,"");if(value)out.push(value);continue;}}
if(final){const value=cleanSpeechText(buffer);buffer="";if(value)out.push(value);}break;
}return out;
}
return {push(chunk){if(chunk)buffer+=String(chunk);return extract(false);},flush(){return extract(true);},pendingText(){return buffer;},reset(){buffer="";}};
}
function decodeBase64(value){
if(typeof root.atob==="function"){const raw=root.atob(value),out=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)out[i]=raw.charCodeAt(i);return out;}
if(typeof Buffer!=="undefined")return new Uint8Array(Buffer.from(value,"base64"));throw new Error("audio_base64_decoder_unavailable");
}
function createSession(options){
const cfg=options||{},fetcher=cfg.fetchImpl||(typeof root.fetch==="function"?root.fetch.bind(root):null);
if(typeof fetcher!=="function"||!cfg.url)throw new Error("live_speech_transport_unavailable");
const contextPromise=cfg.contextPromise||Promise.resolve(cfg.context||null),generationSignal=cfg.generationSignal||null;
const headers=Object.assign({"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},cfg.headers||{});
const maxQueue=Math.max(1,Math.min(12,Number(cfg.maxQueuedSegments)||4)),maxAhead=Math.max(2,Number(cfg.maxAudioAheadSeconds)||7);
const requestTimeout=Math.max(5000,Number(cfg.requestTimeoutMs)||45000),segmenter=createSpeechSegmenter(cfg.segmenterOptions);
const startedAt=Number.isFinite(cfg.startedAt)?cfg.startedAt:now();
let context=null,nextTime=0,queue=[],inFlight=0,pumping=false,finished=false,finishPromise=null,stopped=false,failed=false,completed=false;
const nodes=new Set(),controllers=new Set(),spaceWaiters=[],drainWaiters=[];
const metrics={state:"starting",first_audio_ms:null,segments_queued:0,segments_synthesized:0,audio_chunks:0,synthesized_characters:0,tts_request_ms:0,max_queue_depth:0,max_audio_ahead_ms:0,error:null};
function snapshot(){return Object.assign({},metrics);}
function emit(event){if(typeof cfg.onStatus==="function"){try{cfg.onStatus(Object.assign({},event,{metrics:snapshot()}));}catch(_error){}}}
function drained(){return finished&&queue.length===0&&inFlight===0&&!pumping;}
function cleanupSignal(){if(generationSignal&&typeof generationSignal.removeEventListener==="function")generationSignal.removeEventListener("abort",onAbort);}
function completeIfDrained(){if(completed||stopped||failed||!drained()||nodes.size)return;completed=true;metrics.state="completed";cleanupSignal();emit({type:"complete"});}
function notifyDrain(){if(!drained())return;while(drainWaiters.length)drainWaiters.shift()(snapshot());completeIfDrained();}
function notifySpace(){if(stopped||failed||queue.length+inFlight<maxQueue)while(spaceWaiters.length)spaceWaiters.shift()();}
function stopNodes(){for(const node of nodes){try{node.stop();}catch(_error){}}nodes.clear();}
function cancel(reason){if(stopped||failed||completed)return;stopped=true;metrics.state="cancelled";metrics.error=reason||null;queue=[];
for(const request of controllers){try{request.abort();}catch(_error){}}stopNodes();cleanupSignal();notifySpace();notifyDrain();emit({type:"cancelled",reason:reason||"cancelled"});}
function fail(error){if(stopped||failed||completed)return;failed=true;metrics.state="failed";metrics.error=error&&error.message?String(error.message):"speech_generation_failed";queue=[];
for(const request of controllers){try{request.abort();}catch(_error){}}stopNodes();cleanupSignal();notifySpace();notifyDrain();emit({type:"error",error:metrics.error});}
function emitAudioEnvelope(samples,rate,startTime){
if(typeof cfg.onAudioEnvelope!=="function"||!context)return;
const frameSamples=Math.max(1,Math.round(rate*.02)),levels=[];
for(let offset=0;offset<samples.length&&levels.length<5000;offset+=frameSamples){
const end=Math.min(samples.length,offset+frameSamples);let energy=0;
for(let i=offset;i<end;i++)energy+=samples[i]*samples[i];
const rms=Math.sqrt(energy/Math.max(1,end-offset));
levels.push(Math.max(0,Math.min(1,(rms-.008)*5)));
}
if(!levels.length)return;
const leadMs=Math.max(0,(startTime-context.currentTime)*1000);
try{cfg.onAudioEnvelope({scheduledAtMs:now()+leadMs,frameDurationMs:frameSamples/rate*1000,levels});}catch(_error){}
}
function schedule(event){
const rate=Number(event.sample_rate_hz||0);if(!Number.isFinite(rate)||rate<8000||rate>96000)throw new Error("speech_audio_sample_rate_invalid");
if(typeof event.samples_f32le!=="string")throw new Error("speech_audio_payload_invalid");
const bytes=decodeBase64(event.samples_f32le);if(!bytes.length||bytes.length%4||bytes.length>8*1024*1024)throw new Error("speech_audio_chunk_invalid");
const count=bytes.length/4,samples=new Float32Array(count),view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
for(let i=0;i<count;i++){const sample=view.getFloat32(i*4,true);if(!Number.isFinite(sample))throw new Error("speech_audio_sample_invalid");samples[i]=sample;}
const buffer=context.createBuffer(1,count,rate);if(typeof buffer.copyToChannel==="function")buffer.copyToChannel(samples,0);else buffer.getChannelData(0).set(samples);
const source=context.createBufferSource();source.buffer=buffer;source.connect(context.destination);nodes.add(source);
source.onended=()=>{nodes.delete(source);completeIfDrained();};
const start=Math.max(nextTime,context.currentTime+0.025);source.start(start);nextTime=start+buffer.duration;metrics.audio_chunks++;
const audioLeadMs=Math.max(0,(start-context.currentTime)*1000);
emitAudioEnvelope(samples,rate,start);
if(typeof cfg.onAudioChunk==="function"){
try{cfg.onAudioChunk({samples,sampleRateHz:rate,scheduledAtMs:now()+audioLeadMs});}catch(_error){}
}
metrics.max_audio_ahead_ms=Math.max(metrics.max_audio_ahead_ms,Math.max(0,nextTime-context.currentTime)*1000);
if(metrics.first_audio_ms===null){metrics.first_audio_ms=Math.max(0,now()-startedAt);metrics.state="speaking";emit({type:"first_audio"});}
}
async function synthesize(text){
const controller=new root.AbortController();controllers.add(controller);const timeout=root.setTimeout(()=>controller.abort(),requestTimeout),began=now();
let reader=null,gotAudio=false,pending="";
function consume(line){if(!line.trim())return;let event;try{event=JSON.parse(line);}catch(_error){throw new Error("speech_stream_invalid_json");}
if(event.type==="error")throw new Error(String(event.error||"speech_generation_failed"));if(event.type==="audio"&&!stopped&&!failed){schedule(event);gotAudio=true;}}
try{
const response=await fetcher(cfg.url,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",headers,targetAddressSpace:"loopback",signal:controller.signal,body:JSON.stringify({text,voice_id:cfg.voiceId||"pf_dora"})});
if(!response.ok){let detail={};try{detail=await response.json();}catch(_error){}throw new Error(String(detail.error||("speech_http_"+response.status)));}
if(!response.body||typeof response.body.getReader!=="function")throw new Error("speech_stream_unsupported");
reader=response.body.getReader();const decoder=new TextDecoder();
while(true){const part=await reader.read();if(part.done)break;pending+=decoder.decode(part.value,{stream:true});const lines=pending.split("\n");pending=lines.pop()||"";for(const line of lines)consume(line);if(stopped||failed)break;}
pending+=decoder.decode();if(!stopped&&!failed&&pending.trim())consume(pending);if(!stopped&&!failed&&!gotAudio)throw new Error("speech_stream_empty");
}catch(error){if(reader&&typeof reader.cancel==="function"){try{await reader.cancel();}catch(_cancelError){}}
if(!stopped&&!failed){if(controller.signal.aborted)throw new Error("speech_request_timeout");throw error;}
}finally{root.clearTimeout(timeout);controllers.delete(controller);metrics.tts_request_ms+=Math.max(0,now()-began);}
if(gotAudio&&!stopped&&!failed){metrics.segments_synthesized++;metrics.synthesized_characters+=text.length;}
}
async function waitAudioRoom(){while(!stopped&&!failed&&context&&nextTime-context.currentTime>maxAhead)await new Promise(resolve=>root.setTimeout(resolve,80));}
async function pump(){
const ready=await readyPromise;if(!ready||stopped||failed)return;
while(queue.length&&!stopped&&!failed){await waitAudioRoom();if(stopped||failed)break;const text=queue.shift();inFlight=1;notifySpace();
try{await synthesize(text);}finally{inFlight=0;notifySpace();}}
}
function startPump(){if(pumping||!queue.length||stopped||failed)return;pumping=true;
pump().catch(error=>{if(!stopped&&!failed)fail(error);}).finally(()=>{pumping=false;notifySpace();if(queue.length&&!stopped&&!failed)startPump();notifyDrain();});}
async function enqueue(segments){
for(const text of segments){while(!stopped&&!failed&&queue.length+inFlight>=maxQueue)await new Promise(resolve=>spaceWaiters.push(resolve));
if(stopped||failed)return;queue.push(text);metrics.segments_queued++;metrics.max_queue_depth=Math.max(metrics.max_queue_depth,queue.length+inFlight);startPump();}
}
const readyPromise=Promise.resolve(contextPromise).then(async value=>{
if(!value||value.state==="closed")throw new Error("speech_audio_context_unavailable");
if(value.state!=="running"&&typeof value.resume==="function")await value.resume();
if(value.state==="closed")throw new Error("speech_audio_context_closed");context=value;metrics.state="ready";emit({type:"ready"});return context;
}).catch(error=>{if(!stopped&&!failed)fail(error);return null;});
function onAbort(){cancel("generation_cancelled");}
if(generationSignal&&typeof generationSignal.addEventListener==="function"){if(generationSignal.aborted)onAbort();else generationSignal.addEventListener("abort",onAbort,{once:true});}
async function pushText(chunk){if(finished||stopped||failed||!chunk)return;await enqueue(segmenter.push(chunk));}
function finish(){
if(finishPromise)return finishPromise;
finishPromise=(async()=>{if(stopped||failed)return snapshot();await enqueue(segmenter.flush());if(stopped||failed)return snapshot();
finished=true;metrics.state="draining";emit({type:"draining"});startPump();notifyDrain();if(drained())return snapshot();return new Promise(resolve=>drainWaiters.push(resolve));})();
return finishPromise;
}
return {pushText,finish,cancel,getMetrics:snapshot,isActive(){return !stopped&&!failed&&!completed;}};
}
return {cleanSpeechText,createSpeechSegmenter,createSession};
});
