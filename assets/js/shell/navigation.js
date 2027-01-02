// Menu lateral: fixar, recolher e gaveta no celular. O markup vem de scripts/sync-frontend.mjs.
import {lucideSvg} from "../core/icons.js";
import {$} from "../core/dom.js";
import {localSettings, saveLocalPreference} from "../core/settings-store.js";

function setSidebarToggleIcon(name) {
  const toggle = $("sidebarToggle");
  if (toggle) toggle.innerHTML = lucideSvg(name, "lucide-toggle-icon");
}
export function setupSidebar(){
  const toggle=$("sidebarToggle"),sidebar=$("sidebar"),backdrop=$("mobileBackdrop");
  if(!toggle||!sidebar||!backdrop)return;
  function mobile(){return window.matchMedia("(max-width: 780px)").matches;}
  let pinnedExpanded=false;
  pinnedExpanded=Boolean(localSettings.sidebar_pinned_open);
  let pointerInside=false,focusInside=false,keyboardNavigation=false;
  function isExpanded(){return pinnedExpanded||pointerInside||focusInside;}
  function syncDesktopSidebar(){
    if(mobile())return;
    const expanded=isExpanded();
    document.body.classList.toggle("sidebar-collapsed",!expanded);
    toggle.setAttribute("aria-expanded",String(expanded));
    toggle.setAttribute("aria-label",expanded?"Recolher menu":"Expandir menu");
    toggle.title=expanded?"Recolher menu":"Expandir menu";
    setSidebarToggleIcon(expanded?"panel-left-close":"panel-left-open");
  }
  function closeDrawer(){
    sidebar.classList.remove("open");backdrop.classList.remove("visible");
    if(mobile()){
      toggle.setAttribute("aria-expanded","false");
      toggle.setAttribute("aria-label","Abrir menu");
      toggle.title="Abrir menu";
      setSidebarToggleIcon("menu");
    }
  }
  if(mobile()){
    toggle.setAttribute("aria-expanded","false");
    toggle.setAttribute("aria-label","Abrir menu");
    toggle.title="Abrir menu";
    setSidebarToggleIcon("menu");
  }else{
    syncDesktopSidebar();
  }
  toggle.addEventListener("click",()=>{
    if(mobile()){
      const open=!sidebar.classList.contains("open");
      sidebar.classList.toggle("open",open);backdrop.classList.toggle("visible",open);
      toggle.setAttribute("aria-expanded",String(open));
      toggle.setAttribute("aria-label",open?"Fechar menu":"Abrir menu");
      toggle.title=open?"Fechar menu":"Abrir menu";
      setSidebarToggleIcon(open?"x":"menu");
    }else{
      pinnedExpanded=!isExpanded();
      pointerInside=false;focusInside=false;
      saveLocalPreference("sidebar_pinned_open",pinnedExpanded);
      syncDesktopSidebar();
    }
  });
  sidebar.addEventListener("pointerenter",event=>{
    if(mobile()||event.pointerType==="touch")return;
    pointerInside=true;
    syncDesktopSidebar();
  });
  sidebar.addEventListener("pointerleave",event=>{
    if(mobile()||event.pointerType==="touch")return;
    pointerInside=false;
    syncDesktopSidebar();
  });
  sidebar.addEventListener("focusin",()=>{
    if(mobile()||!keyboardNavigation)return;
    focusInside=true;
    syncDesktopSidebar();
  });
  sidebar.addEventListener("focusout",event=>{
    if(mobile()||!keyboardNavigation)return;
    focusInside=!!event.relatedTarget&&sidebar.contains(event.relatedTarget);
    syncDesktopSidebar();
  });
  backdrop.addEventListener("click",closeDrawer);
  sidebar.querySelectorAll("[data-page-link]").forEach(link=>link.addEventListener("click",()=>{if(mobile())closeDrawer();}));
  document.addEventListener("keydown",event=>{
    if(event.key==="Tab")keyboardNavigation=true;
    if(event.key==="Escape")closeDrawer();
  });
  document.addEventListener("pointerdown",()=>{
    keyboardNavigation=false;focusInside=false;
    if(!mobile())syncDesktopSidebar();
  });
  window.addEventListener("resize",()=>{
    if(!mobile()){
      closeDrawer();
      pointerInside=false;
      focusInside=keyboardNavigation&&sidebar.contains(document.activeElement);
      syncDesktopSidebar();
    }else{
      pointerInside=false;focusInside=false;
      setSidebarToggleIcon("menu");
    }
  });
}
