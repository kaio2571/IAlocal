"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const { readAppSource } = require("./helpers/frontend-source.cjs");
const {cleanSpeechText,createSpeechSegmenter,createSession}=require("../assets/live-speech.js");
const app=readAppSource();
const html=fs.readFileSync(path.join(__dirname,"..","pages","chat.html"),"utf8");
function audioEvent(){const samples=new Float32Array([0.1,-0.1,0.2,-0.2]);return {type:"audio",samples_f32le:Buffer.from(samples.buffer).toString("base64"),sample_rate_hz:24000};}
function response(events){const bytes=new TextEncoder().encode(events.map(e=>JSON.stringify(e)).join("\n")+"\n");let sent=false;return {ok:true,status:200,body:{getReader(){return {async read(){if(sent)return {done:true};sent=true;return {done:false,value:bytes};},async cancel(){}};}}};}
function context(){const sources=[],scheduled=[];return {sources,scheduled,currentTime:0,state:"running",destination:{},async resume(){this.state="running";},createBuffer(_c,n,r){return {duration:n/r,copyToChannel(){}};},createBufferSource(){const node={connect(){},start(t){scheduled.push(t);},stop(){if(this.onended)this.onended();}};sources.push(node);return node;},completePlayback(){for(const node of sources.splice(0))if(node.onended)node.onended();}};}
async function segmentation(){
assert.equal(cleanSpeechText("Olá 👋🏽, tudo bem? 😀🚀"),"Olá, tudo bem?");
assert.equal(cleanSpeechText("Família 👨‍👩‍👧‍👦 e bandeira 🇧🇷!"),"Família e bandeira!");
assert.equal(cleanSpeechText("Passo 1️⃣: avance 2.5°C."),"Passo: avance 2.5°C.");
assert.equal(cleanSpeechText("Texto com acentos: ação, coração."),"Texto com acentos: ação, coração.");
assert.equal(cleanSpeechText("Copyright © 2026. A marca é ™."),"Copyright © 2026. A marca é ™.");
assert.equal(cleanSpeechText("😀🚀👋"),"");
const s=createSpeechSegmenter({minChars:18,maxChars:72});
const fast=createSpeechSegmenter();assert.deepEqual(fast.push("A resposta está começando agora. "),["A resposta está começando agora."]);
const decimal=createSpeechSegmenter({minChars:12});assert.deepEqual(decimal.push("A versão 2."),[]);assert.deepEqual(decimal.push("5 foi mantida. "),["A versão 2.5 foi mantida."]);
assert.deepEqual(s.push("O primeiro trecho contém informação suficiente. "),["O primeiro trecho contém informação suficiente."]);
assert.deepEqual(s.push("O Dr. Silva revisou a implementação. "),["O Dr. Silva revisou a implementação."]);
assert.deepEqual(s.push("A versão 2.5 mantém o comportamento anterior. "),["A versão 2.5 mantém o comportamento anterior."]);
assert.deepEqual(s.push("Uma frase sem pontuação no final"),[]);assert.deepEqual(s.flush(),["Uma frase sem pontuação no final"]);
const bounded=createSpeechSegmenter({minChars:12,maxChars:48}),parts=bounded.push("Palavra ".repeat(16));
assert.ok(parts.length>=2);assert.ok(parts.every(v=>v.length<=128));
assert.equal(createSpeechSegmenter({minChars:12}).push("Texto com [link](https://example.invalid) e \u0060código\u0060. ").length,1);
}
async function progressiveAudio(){
const ctx=context(),sent=[],events=[],envelopes=[],chunks=[];
const session=createSession({url:"http://127.0.0.1:47653/v1/speech",contextPromise:Promise.resolve(ctx),fetchImpl:async(_u,r)=>{sent.push(JSON.parse(r.body).text);return response([audioEvent()]);},startedAt:performance.now()-20,maxQueuedSegments:3,maxAudioAheadSeconds:100,segmenterOptions:{minChars:12,maxChars:100},onStatus:e=>events.push(e.type),onAudioEnvelope:e=>envelopes.push(e),onAudioChunk:e=>chunks.push(e)});
await session.pushText("Primeira frase 👋 possui conteúdo suficiente. Segunda frase 😀 também possui conteúdo.");
const stats=await session.finish();
assert.deepEqual(sent,["Primeira frase possui conteúdo suficiente.","Segunda frase também possui conteúdo."]);
assert.equal(stats.segments_synthesized,2);assert.equal(stats.audio_chunks,2);assert.ok(stats.first_audio_ms>=0);
assert.equal(stats.state,"speaking");assert.equal(ctx.scheduled.length,2);assert.ok(ctx.scheduled[1]>=ctx.scheduled[0]);assert.ok(events.includes("first_audio"));assert.ok(events.includes("draining"));assert.equal(envelopes.length,2);assert.ok(envelopes.every(e=>Number.isFinite(e.scheduledAtMs)&&e.frameDurationMs>0&&Array.isArray(e.levels)&&e.levels.length>0));assert.ok(envelopes[0].levels[0]>0&&envelopes[0].levels[0]<=1);assert.equal(chunks.length,2);assert.ok(chunks.every(e=>e.samples instanceof Float32Array&&e.sampleRateHz===24000&&Number.isFinite(e.scheduledAtMs)));
ctx.completePlayback();assert.ok(events.includes("complete"));
}
async function queueBackpressure(){
const ctx=context();let release;const sent=[];
const session=createSession({url:"http://127.0.0.1:47653/v1/speech",contextPromise:Promise.resolve(ctx),maxQueuedSegments:1,maxAudioAheadSeconds:100,segmenterOptions:{minChars:12,maxChars:100},fetchImpl:async(_u,r)=>{sent.push(JSON.parse(r.body).text);if(sent.length===1)await new Promise(resolve=>{release=resolve;});return response([audioEvent()]);}});
const pushing=session.pushText("Primeira frase completa para teste. Segunda frase completa para teste. ");
await new Promise(resolve=>setTimeout(resolve,15));assert.equal(sent.length,1);
let settled=false;pushing.then(()=>{settled=true;});await new Promise(resolve=>setTimeout(resolve,10));assert.equal(settled,false);
release();await pushing;await session.finish();assert.equal(sent.length,2);assert.ok(session.getMetrics().max_queue_depth<=1);session.cancel("test_complete");
}
async function cancellation(){
const ctx=context(),generation=new AbortController();let speechSignal=null;
const session=createSession({url:"http://127.0.0.1:47653/v1/speech",contextPromise:Promise.resolve(ctx),generationSignal:generation.signal,maxAudioAheadSeconds:100,segmenterOptions:{minChars:12,maxChars:100},fetchImpl:async(_u,r)=>{speechSignal=r.signal;return new Promise((_resolve,reject)=>r.signal.addEventListener("abort",()=>{const e=new Error("aborted");e.name="AbortError";reject(e);},{once:true}));}});
await session.pushText("Esta frase inicia uma solicitação de áudio. ");
for(let i=0;i<20&&!speechSignal;i++)await new Promise(resolve=>setTimeout(resolve,5));
assert.ok(speechSignal);generation.abort();await new Promise(resolve=>setTimeout(resolve,5));
assert.equal(speechSignal.aborted,true);assert.equal(session.getMetrics().state,"cancelled");
}
async function main(){
await segmentation();await progressiveAudio();await queueBackpressure();await cancellation();
assert.match(app,/await onEvent\?\.\(event\)/);
assert.match(app,/queueLiveSpeechText\(fragment\)/);
assert.match(app,/startLiveSpeechPump\(\)/);
assert.match(app,/finishLiveSpeechQueue\(\)/);
assert.doesNotMatch(app,/await liveSpeech\.pushText\(event\.content\)/,
  "the network reader must not wait for speech synthesis");
assert.match(app,/void Promise\.resolve\(activeSpeech\.finish\(\)\)/,
  "audio draining must continue asynchronously after text generation");
assert.match(app,/generationSignal:generationController\.signal/);
assert.match(app,/liveSpeechFailedBeforeAudio/);assert.match(app,/textGenerationCompleted&&liveSpeechFailedBeforeAudio/);
assert.match(app,/cleanSpeechText\(message\.content\)/);
assert.match(app,/dispatchAvatarSpeechEnvelope\(samples,rate,scheduledAt,context\)/);
assert.match(html,/live-speech\.js\?v=neural-speech-openani-pcm-0\.3\.0/);
assert.match(app,/dispatchAvatarSpeechState\("first_audio"\)/);
// Keep this pinned import aligned with the Chat's avatar module cache-bust.
assert.match(html,/avatar-chat\.mjs\?v=[^'"]+/, "Speech integration must target the cache-versioned avatar module");
assert.match(html,/live-speech\.js\?v=neural-speech-openani-pcm-0\.3\.0/);
console.log("Neural Speech Streaming tests passed.");
}
main().catch(error=>{console.error(error);process.exitCode=1;});
