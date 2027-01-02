// Painel flutuante de downloads da Loja.
import {$} from "../core/dom.js";

export function setupStoreDownloadOverlay(){
  const center=$("storeDownloadCenter"),toggle=$("storeDownloadToggle"),content=$("storeDownloadContent");
  if(!center||!toggle||!content||center.dataset.overlayBound==="true")return;
  center.dataset.overlayBound="true";
  let hovered=false,focused=false,pinned=false,hoverSuppressed=false;
  function measureExpandedHeight(){
    const borderHeight=Math.max(0,center.offsetHeight-center.clientHeight)||2;
    const targetHeight=Math.max(54,Math.ceil(content.scrollHeight+borderHeight));
    center.style.setProperty("--store-download-expanded-height",targetHeight+"px");
  }
  function sync(){
    const expanded=hovered||focused||pinned;
    const wasExpanded=center.classList.contains("is-expanded");
    if(expanded&&!wasExpanded){
      center.style.height="54px";
      center.classList.add("is-expanded");
      measureExpandedHeight();
      void center.offsetHeight;
      center.style.removeProperty("height");
    }else if(!expanded&&wasExpanded){
      center.classList.remove("is-expanded");
    }
    document.body.classList.toggle("download-center-expanded",expanded);
    toggle.setAttribute("aria-expanded",String(expanded));
    toggle.setAttribute("aria-label",expanded?"Recolher painel de downloads":"Expandir painel de downloads");
  }
  center.addEventListener("pointerenter",event=>{
    if(event.pointerType==="touch"||hoverSuppressed)return;
    hovered=true;sync();
  });
  center.addEventListener("pointerleave",()=>{
    hovered=false;hoverSuppressed=false;sync();
  });
  center.addEventListener("focusin",()=>{focused=true;sync();});
  center.addEventListener("focusout",event=>{
    if(event.relatedTarget&&center.contains(event.relatedTarget))return;
    focused=false;sync();
  });
  toggle.addEventListener("click",()=>{
    if(pinned||hovered){
      pinned=false;hovered=false;focused=false;hoverSuppressed=true;
      toggle.blur();
    }else{
      pinned=true;hoverSuppressed=false;
    }
    sync();
  });
  center.addEventListener("keydown",event=>{
    if(event.key!=="Escape")return;
    event.preventDefault();
    pinned=false;hovered=false;focused=false;hoverSuppressed=true;
    document.activeElement?.blur?.();
    toggle.blur();sync();
  });
  if(typeof ResizeObserver==="function"){
    const observer=new ResizeObserver(()=>{
      if(center.classList.contains("is-expanded"))measureExpandedHeight();
    });
    observer.observe(content);
  }
  sync();
}
