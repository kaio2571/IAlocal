(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  if(root)root.IAlocalChatStreamBuffer=api;
})(typeof window!=="undefined"?window:null,function(){
  "use strict";

  function createFrameTextBuffer(options={}){
    if(typeof options.onFlush!=="function")throw new TypeError("onFlush must be a function");
    const requestFrame=typeof options.requestFrame==="function"
      ?options.requestFrame
      :(callback=>setTimeout(()=>callback(Date.now()),16));
    const cancelFrame=typeof options.cancelFrame==="function"
      ?options.cancelFrame
      :(handle=>clearTimeout(handle));
    let content="",thinking="",frameHandle=null,disposed=false,flushCount=0;

    function drain(){
      if(disposed)return {content:"",thinking:""};
      const batch={content,thinking};
      content="";
      thinking="";
      if(batch.content||batch.thinking){
        flushCount+=1;
        options.onFlush(batch);
      }
      return batch;
    }

    function schedule(){
      if(frameHandle!==null)return;
      frameHandle=requestFrame(()=>{
        frameHandle=null;
        drain();
      });
    }

    function push(channel,text){
      if(disposed)return false;
      if(channel!=="content"&&channel!=="thinking")throw new TypeError("unsupported stream text channel");
      if(typeof text!=="string")throw new TypeError("stream text must be a string");
      if(!text)return true;
      if(channel==="content")content+=text;
      else thinking+=text;
      schedule();
      return true;
    }

    function flush(){
      if(disposed)return {content:"",thinking:""};
      if(frameHandle!==null){
        cancelFrame(frameHandle);
        frameHandle=null;
      }
      return drain();
    }

    function cancel(){
      if(frameHandle!==null){
        cancelFrame(frameHandle);
        frameHandle=null;
      }
      content="";
      thinking="";
      disposed=true;
    }

    return {
      push,
      flush,
      cancel,
      get flushCount(){return flushCount;},
      get pendingChars(){return content.length+thinking.length;}
    };
  }

  return {createFrameTextBuffer};
});
