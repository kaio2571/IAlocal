"use strict";

const assert=require("node:assert/strict");
const {createFrameTextBuffer}=require("../assets/chat-stream-buffer.js");

function createFrameHarness(){
  let sequence=0;
  const callbacks=new Map();
  const cancelled=[];
  return {
    requestFrame(callback){const id=++sequence;callbacks.set(id,callback);return id;},
    cancelFrame(id){cancelled.push(id);callbacks.delete(id);},
    runNext(){
      const entry=callbacks.entries().next().value;
      if(!entry)return false;
      const [id,callback]=entry;
      callbacks.delete(id);
      callback(16);
      return true;
    },
    get pendingFrames(){return callbacks.size;},
    cancelled
  };
}

{
  const frames=createFrameHarness();
  const batches=[];
  const buffer=createFrameTextBuffer({
    requestFrame:callback=>frames.requestFrame(callback),
    cancelFrame:id=>frames.cancelFrame(id),
    onFlush:batch=>batches.push(batch)
  });
  const fragments=["O","lá",", ","mundo","!"];
  for(const fragment of fragments)buffer.push("content",fragment);
  assert.equal(frames.pendingFrames,1,"many network fragments must schedule only one browser frame");
  assert.equal(batches.length,0,"text must be applied on the next paint opportunity");
  assert.equal(frames.runNext(),true);
  assert.deepEqual(batches,[{content:"Olá, mundo!",thinking:""}]);
  assert.equal(buffer.flushCount,1);
}

{
  const frames=createFrameHarness();
  const batches=[];
  const buffer=createFrameTextBuffer({
    requestFrame:callback=>frames.requestFrame(callback),
    cancelFrame:id=>frames.cancelFrame(id),
    onFlush:batch=>batches.push(batch)
  });
  buffer.push("thinking","planejando ");
  buffer.push("content","resposta");
  assert.equal(frames.pendingFrames,1);
  frames.runNext();
  assert.deepEqual(batches,[{content:"resposta",thinking:"planejando "}]);
}

{
  const frames=createFrameHarness();
  const batches=[];
  const buffer=createFrameTextBuffer({
    requestFrame:callback=>frames.requestFrame(callback),
    cancelFrame:id=>frames.cancelFrame(id),
    onFlush:batch=>batches.push(batch)
  });
  buffer.push("content","primeiro fragmento");
  const flushed=buffer.flush();
  assert.deepEqual(flushed,{content:"primeiro fragmento",thinking:""});
  assert.deepEqual(batches,[flushed],"complete/cancel must synchronously flush any pending text");
  assert.equal(frames.pendingFrames,0);
  assert.equal(frames.cancelled.length,1);
}

{
  const frames=createFrameHarness();
  const batches=[];
  const buffer=createFrameTextBuffer({
    requestFrame:callback=>frames.requestFrame(callback),
    cancelFrame:id=>frames.cancelFrame(id),
    onFlush:batch=>batches.push(batch)
  });
  buffer.push("content","discarded");
  buffer.cancel();
  assert.equal(frames.pendingFrames,0);
  assert.equal(buffer.push("content","ignored"),false);
  assert.deepEqual(batches,[]);
}

{
  const frames=createFrameHarness();
  const buffer=createFrameTextBuffer({
    requestFrame:callback=>frames.requestFrame(callback),
    cancelFrame:id=>frames.cancelFrame(id),
    onFlush:()=>{}
  });
  assert.throws(()=>buffer.push("status","invalid channel"),/unsupported stream text channel/);
  assert.throws(()=>buffer.push("content",42),/stream text must be a string/);
}

console.log("Chat stream frame-buffer tests passed.");
