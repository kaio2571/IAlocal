// Monitor flutuante de recursos do Chat e dos Agentes.
import {page} from "../core/dom.js";

const RESOURCE_MONITOR_REFRESH_INTERVAL_MS = 1250;
export function setupFloatingResourceMonitor(){
  if(document.getElementById("ialocalResourceMonitor")||!["chat","agents"].includes(page))return;
  const root=document.createElement("section");
  root.id="ialocalResourceMonitor";
  root.className="resource-monitor-dock";
  root.dataset.state="connecting";
  root.setAttribute("aria-label","Monitor compartilhado de recursos do computador");
  root.innerHTML=`
    <div class="resource-monitor-fan-compact" data-resource-fan-compact aria-hidden="true"></div>
    <button id="resourceMonitorToggle" class="resource-monitor-toggle" type="button"
      aria-expanded="false" aria-controls="resourceMonitorContent" aria-label="Expandir monitor de recursos">
      <span class="resource-monitor-mark" aria-hidden="true"><span></span></span>
      <span class="resource-monitor-pill-metric" data-resource-tone="cpu"><small>CPU</small><strong data-resource-value="cpu">—</strong></span>
      <span class="resource-monitor-pill-divider" aria-hidden="true"></span>
      <span class="resource-monitor-pill-metric" data-resource-tone="gpu"><small>GPU</small><strong data-resource-value="gpu">—</strong></span>
      <span class="resource-monitor-pill-divider" aria-hidden="true"></span>
      <span class="resource-monitor-pill-metric" data-resource-tone="memory"><small>RAM</small><strong data-resource-value="memory">—</strong></span>
      <span class="resource-monitor-pill-divider" aria-hidden="true"></span>
      <span class="resource-monitor-pill-metric" data-resource-tone="temperature"><small>TEMP</small><strong data-resource-value="temperature">—</strong></span>
      <span class="resource-monitor-close-mark" aria-hidden="true">×</span>
    </button>
    <div id="resourceMonitorContent" class="resource-monitor-content" aria-live="polite">
      <header class="resource-monitor-heading">
        <div><span class="resource-monitor-kicker">RECURSOS DO SISTEMA</span><h2>Monitor em tempo real</h2></div>
        <span class="resource-monitor-live"><i></i> LOCAL</span>
      </header>
      <div class="resource-monitor-grid">
        <article class="resource-monitor-card" data-resource-card="cpu">
          <div class="resource-monitor-card-heading"><span class="resource-monitor-card-icon">C</span><strong>CPU</strong><b data-resource-detail="cpu">—</b></div>
        </article>
        <article class="resource-monitor-card" data-resource-card="gpu">
          <div class="resource-monitor-card-heading"><span class="resource-monitor-card-icon">G</span><strong>GPU</strong><b data-resource-detail="gpu">—</b></div>
        </article>
        <article class="resource-monitor-card" data-resource-card="memory">
          <div class="resource-monitor-card-heading"><span class="resource-monitor-card-icon">R</span><strong>RAM</strong><b data-resource-detail="memory">—</b></div>
        </article>
        <article class="resource-monitor-card" data-resource-card="temperature">
          <div class="resource-monitor-card-heading"><span class="resource-monitor-card-icon">°</span><strong>TEMP. GPU</strong><b data-resource-detail="temperature">—</b></div>
        </article>
      </div>
      <section class="resource-monitor-fan-panel" data-resource-card="fan" data-available="false" aria-label="Rotação da ventoinha da GPU">
        <span class="resource-monitor-fan-label">VENTOINHA GPU</span>
        <div class="resource-monitor-fan-gauge" data-resource-fan-gauge>
          <svg viewBox="0 0 120 120" role="presentation" aria-hidden="true">
            <circle class="resource-monitor-fan-track" cx="60" cy="60" r="47"></circle>
            <circle class="resource-monitor-fan-progress" data-resource-fan-ring cx="60" cy="60" r="47"
              stroke-dasharray="295.31" stroke-dashoffset="295.31"></circle>
          </svg>
          <div class="resource-monitor-fan-center">
            <svg class="resource-monitor-fan-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
              stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M12 10.1c-1.2-1.4-1.8-3.2-1.2-4.9.4-1.2 1.8-1.6 2.7-.7 1.2 1.2.9 3.5-.3 5.4"></path>
              <path d="M13.8 12c1.8-.7 3.7-.4 5 .8.9.9.6 2.3-.5 2.7-1.6.6-3.7-.5-5.1-2.5"></path>
              <path d="M10.8 13.2c-.6 1.9-2 3.1-3.8 3.4-1.3.2-2.3-.9-1.8-2.1.6-1.7 2.7-2.7 5.4-2.5"></path>
              <circle cx="12" cy="12" r="1.55"></circle>
            </svg>
            <strong data-resource-fan-rpm>— RPM</strong>
            <small data-resource-fan-percent>—</small>
          </div>
        </div>
      </section>
      <footer class="resource-monitor-footer"><span data-resource-status role="status">Conectando ao IAlocal Agent…</span><span>Coleta local · somente leitura</span></footer>
    </div>`;
  document.body.appendChild(root);
  const compactFanHost=root.querySelector("[data-resource-fan-compact]");
  const expandedFanGauge=root.querySelector("[data-resource-fan-gauge]");
  const compactFanGauge=expandedFanGauge.cloneNode(true);
  compactFanGauge.classList.add("resource-monitor-fan-gauge-compact");
  compactFanGauge.removeAttribute("aria-label");
  compactFanHost.appendChild(compactFanGauge);
  window.requestAnimationFrame(()=>root.classList.add("is-visible"));

  const toggle=root.querySelector("#resourceMonitorToggle");
  const content=root.querySelector("#resourceMonitorContent");
  const composerId=page==="agents"?"agentTeamRunForm":"chatForm";
  const workbench=page==="agents"?document.getElementById("agentTeamConsole"):null;
  let hovered=false,focused=false,pinned=false,hoverSuppressed=false,refreshing=false;
  let hoverOriginRect=null,hoverHandoffRect=null;
  let pollTimer=null,requestController=null,resizeObserver=null,observedComposer=null;
  const valueNodes=new Map(Array.from(root.querySelectorAll("[data-resource-value]")).map(node=>[node.dataset.resourceValue,node]));
  const detailNodes=new Map(Array.from(root.querySelectorAll("[data-resource-detail]")).map(node=>[node.dataset.resourceDetail,node]));
  const statusNode=root.querySelector("[data-resource-status]");
  const fanCard=root.querySelector('[data-resource-card="fan"]');
  const fanGauges=Array.from(root.querySelectorAll("[data-resource-fan-gauge]"));
  const fanRings=Array.from(root.querySelectorAll("[data-resource-fan-ring]"));
  const fanRpmNodes=Array.from(root.querySelectorAll("[data-resource-fan-rpm]"));
  const fanPercentNodes=Array.from(root.querySelectorAll("[data-resource-fan-percent]"));
  const fanCircumference=2*Math.PI*47;
  const endpoint="http://127.0.0.1:47653/v1/telemetry/resources";

  function pointInsideRect(rect,x,y){
    return Boolean(rect&&Number.isFinite(x)&&Number.isFinite(y)
      &&x>=rect.left-1&&x<=rect.right+1&&y>=rect.top-1&&y<=rect.bottom+1);
  }
  function unionRects(first,second){
    if(!first)return second?{...second}:null;
    if(!second)return {...first};
    return {
      left:Math.min(first.left,second.left),
      top:Math.min(first.top,second.top),
      right:Math.max(first.right,second.right),
      bottom:Math.max(first.bottom,second.bottom)
    };
  }
  function clearHoverHandoff(){
    hoverOriginRect=null;
    hoverHandoffRect=null;
  }
  function handleHoverHandoff(event){
    if(!hoverHandoffRect||pinned||focused||event.pointerType==="touch")return;
    const currentRect=root.getBoundingClientRect();
    hoverHandoffRect=unionRects(hoverHandoffRect,currentRect);
    if(pointInsideRect(currentRect,event.clientX,event.clientY)){
      clearHoverHandoff();
      hovered=true;
      return;
    }
    if(pointInsideRect(hoverHandoffRect,event.clientX,event.clientY))return;
    clearHoverHandoff();
    hovered=false;
    hoverSuppressed=false;
    syncExpanded();
  }

  function resolveComposer(){
    const current=document.getElementById(composerId);
    if(current!==observedComposer){
      if(resizeObserver&&observedComposer)resizeObserver.unobserve(observedComposer);
      observedComposer=current;
      if(resizeObserver&&observedComposer)resizeObserver.observe(observedComposer);
    }
    return observedComposer;
  }
  function syncDockPosition(){
    // Agents initialization can replace the composer node after this dock
    // is mounted. Resolve the live element on every geometry pass instead
    // of retaining a detached node from the first render.
    const composer=resolveComposer();
    const desktopDock=window.matchMedia("(min-width: 1240px)").matches;
    const agentsDock=page==="agents"&&window.matchMedia("(min-width: 960px)").matches;
    const sidePlacement=(page==="chat"&&desktopDock)||agentsDock;
    const progressRail=page==="agents"&&workbench
      ?workbench.querySelector(".agents-team-progress-rail:not([hidden])"):null;
    const hasTeamProgress=Boolean(progressRail);
    root.dataset.placement=sidePlacement?"side":"center";
    root.dataset.agentsMode=String(page==="agents");
    root.dataset.agentsProgress=String(hasTeamProgress);

    // On active Agent sessions, fit the floating resource dock inside the
    // monitor's right-hand lane so it never spills over the conversation.
    // The lower resource lane exists only while the team rail is beside the
    // conversation. On stacked/mobile layouts, the resource dock follows the
    // same centered sizing and viewport clearance as the normal Chat page.
    const sideProgressRail=sidePlacement?progressRail:null;
    if(sideProgressRail){
      const railRect=sideProgressRail.getBoundingClientRect();
      const viewportRight=document.documentElement.clientWidth||window.innerWidth;
      const resourceWidth=Math.max(180,Math.floor(railRect.width-24));
      const endInset=Math.max(12,Math.ceil(viewportRight-railRect.right+12));
      document.body.style.setProperty("--agents-resource-monitor-width",resourceWidth+"px");
      document.body.style.setProperty("--agents-resource-monitor-end-inset",endInset+"px");
    }else if(page==="agents"){
      document.body.style.removeProperty("--agents-resource-monitor-width");
      document.body.style.removeProperty("--agents-resource-monitor-end-inset");
      document.body.style.removeProperty("--agents-resource-monitor-max-height");
      document.body.style.removeProperty("--agents-resource-monitor-rail-max-height");
    }

    const rect=composer&&composer.getBoundingClientRect();
    // Keep Chat's established visibility threshold; Agents also needs the
    // exact viewport intersection because short landscape screens can place
    // the sticky composer in the final 60px of the viewport.
    const composerInView=Boolean(rect&&rect.top>120&&rect.top<window.innerHeight-60);
    const composerVisible=Boolean(rect&&rect.bottom>0&&rect.top<window.innerHeight);
    const expandedDock=root.classList.contains("is-expanded");
    const composerClearance=12;
    // Always evaluate the dock at its natural bottom anchor first. Measuring
    // its previous inline offset can produce a false "no overlap" after a
    // resize, then move the dock back over the composer in the same pass.
    let bottom=18;
    const applyDockBottom=()=>{
      root.style.insetBlockEnd="calc("+bottom+"px + env(safe-area-inset-bottom,0px))";
    };
    applyDockBottom();
    const dockRect=root.getBoundingClientRect();
    // Include the intended 12px visual gutter. Strict rectangle intersection
    // misses the common case where the side dock starts exactly at the
    // composer's right edge, leaving two controls visually touching.
    const sideDockSharesComposerLane=Boolean(
      page==="agents"&&rect
      &&dockRect.left<rect.right+composerClearance
      &&dockRect.right>rect.left-composerClearance
    );
    const dockOverlapsComposer=Boolean(
      rect&&dockRect.left<rect.right&&dockRect.right>rect.left
      &&dockRect.top<rect.bottom&&dockRect.bottom>rect.top
    );
    const dockNearComposer=Boolean(
      rect&&dockRect.left<rect.right+composerClearance
      &&dockRect.right>rect.left-composerClearance
      &&dockRect.top<rect.bottom+composerClearance
      &&dockRect.bottom>rect.top-composerClearance
    );
    const expandedSideDockNeedsLane=Boolean(
      sideDockSharesComposerLane&&composerVisible&&expandedDock
    );
    // Move the side dock when it enters the composer's 12px clearance zone,
    // even if the two boxes only touch at one edge. This is especially
    // important on low-height landscape viewports.
    const shouldAvoid=page==="agents"
      ?dockOverlapsComposer||expandedSideDockNeedsLane||dockNearComposer||(!sidePlacement&&composerVisible)
      :composerInView&&!sidePlacement;
    if(shouldAvoid)bottom=Math.max(18,window.innerHeight-rect.top+composerClearance);
    applyDockBottom();

    if(shouldAvoid&&page==="agents"){
      const placedDockBottom=root.getBoundingClientRect().bottom;
      const currentComposerTop=composer.getBoundingClientRect().top;
      const clearanceCorrection=Math.ceil(placedDockBottom-currentComposerTop+12);
      if(clearanceCorrection>0){
        bottom+=clearanceCorrection;
        applyDockBottom();
      }
    }

    // Preserve the team's 50vh upper lane. The floating resource monitor
    // yields the lower lane and scrolls internally if its content is taller.
    if(sideProgressRail){
      const dockAfterPlacement=root.getBoundingClientRect();
      const railRect=sideProgressRail.getBoundingClientRect();
      const overlapsHorizontally=dockAfterPlacement.left<railRect.right&&dockAfterPlacement.right>railRect.left;
      if(overlapsHorizontally){
        const availableHeight=Math.max(0,Math.floor(window.innerHeight-railRect.bottom-18-16));
        document.body.style.setProperty("--agents-resource-monitor-max-height",availableHeight+"px");
      }else{
        document.body.style.removeProperty("--agents-resource-monitor-max-height");
      }
      document.body.style.removeProperty("--agents-resource-monitor-rail-max-height");
    }
  }
  let dockPositionSyncFrame=0;
  function scheduleDockPositionSync(){
    if(dockPositionSyncFrame)window.cancelAnimationFrame(dockPositionSyncFrame);
    dockPositionSyncFrame=window.requestAnimationFrame(()=>{
      dockPositionSyncFrame=window.requestAnimationFrame(()=>{
        dockPositionSyncFrame=0;
        syncDockPosition();
      });
    });
  }
  function measureExpandedHeight(){
    const borderHeight=Math.max(0,root.offsetHeight-root.clientHeight)||2;
    root.style.setProperty("--resource-monitor-expanded-height",Math.max(58,Math.ceil(content.scrollHeight+borderHeight))+"px");
  }
  function syncExpanded(){
    const expanded=hovered||focused||pinned;
    const wasExpanded=root.classList.contains("is-expanded");
    if(expanded&&!wasExpanded){
      root.style.height="58px";
      root.classList.add("is-expanded");
      measureExpandedHeight();
      void root.offsetHeight;
      root.style.removeProperty("height");
    }else if(!expanded&&wasExpanded){
      root.classList.remove("is-expanded");
    }
    toggle.setAttribute("aria-expanded",String(expanded));
    toggle.setAttribute("aria-label",expanded?"Recolher monitor de recursos":"Expandir monitor de recursos");
    if(expanded!==wasExpanded)syncDockPosition();
  }
  function closePanel(){
    clearHoverHandoff();
    pinned=false;hovered=false;focused=false;
    // Suppress hover only while the pointer is physically inside the panel.
    // Programmatic and keyboard closes must not leave hover disabled forever.
    hoverSuppressed=root.matches(":hover");
    if(document.activeElement&&root.contains(document.activeElement))document.activeElement.blur();
    syncExpanded();
  }
  root.addEventListener("pointerenter",event=>{
    if(event.pointerType==="touch"||hoverSuppressed)return;
    clearHoverHandoff();
    hoverOriginRect=root.getBoundingClientRect();
    hovered=true;syncExpanded();
  });
  root.addEventListener("pointerleave",event=>{
    // Expanding can move the dock away from the stationary pointer to clear
    // the composer. Treat the old trigger and its new position as one hover
    // region until the pointer reaches the panel or actually leaves that region.
    if(event.pointerType!=="touch"&&!pinned&&!focused
      &&pointInsideRect(hoverOriginRect,event.clientX,event.clientY)){
      const currentRect=root.getBoundingClientRect();
      if(!pointInsideRect(currentRect,event.clientX,event.clientY)){
        hoverHandoffRect=unionRects(hoverOriginRect,currentRect);
        return;
      }
    }
    clearHoverHandoff();
    hovered=false;hoverSuppressed=false;syncExpanded();
  });
  document.addEventListener("pointermove",handleHoverHandoff,{passive:true});
  root.addEventListener("focusin",()=>{clearHoverHandoff();focused=true;syncExpanded();});
  root.addEventListener("focusout",event=>{
    if(event.relatedTarget&&root.contains(event.relatedTarget))return;
    focused=false;syncExpanded();
  });
  toggle.addEventListener("click",()=>{
    if(pinned){closePanel();toggle.blur();}
    else{clearHoverHandoff();pinned=true;hoverSuppressed=false;syncExpanded();}
  });
  root.addEventListener("keydown",event=>{
    if(event.key!=="Escape")return;
    event.preventDefault();closePanel();toggle.blur();
  });
  document.addEventListener("pointerdown",event=>{
    if(!root.contains(event.target)&&root.classList.contains("is-expanded"))closePanel();
  });
  if(typeof ResizeObserver==="function"){
    resizeObserver=new ResizeObserver(()=>{
      if(root.classList.contains("is-expanded"))measureExpandedHeight();
      syncDockPosition();
    });
    resizeObserver.observe(root);
    resizeObserver.observe(content);
    resolveComposer();
    const progressRail=workbench&&workbench.querySelector(".agents-team-progress-rail");
    if(progressRail)resizeObserver.observe(progressRail);
  }
  window.addEventListener("resize",()=>{
    syncDockPosition();
    scheduleDockPositionSync();
  },{passive:true});
  window.addEventListener("scroll",scheduleDockPositionSync,{passive:true,capture:true});
  document.addEventListener("transitionend",scheduleDockPositionSync,true);
  let workbenchObserver=null;
  if(workbench&&typeof MutationObserver==="function"){
    workbenchObserver=new MutationObserver(records=>{
      const previousComposer=observedComposer;
      const currentComposer=resolveComposer();
      const composerChanged=currentComposer!==previousComposer;
      const layoutAttributeChanged=records.some(record=>record.type==="attributes");
      // Child-list changes can move the composer without resizing it (for
      // example, when conversation history is inserted above it).
      if(composerChanged||layoutAttributeChanged||records.some(record=>record.type==="childList"))scheduleDockPositionSync();
    });
    workbenchObserver.observe(workbench,{
      attributes:true,
      attributeFilter:["class"],
      childList:true,
      subtree:true
    });
    const progressRail=workbench.querySelector(".agents-team-progress-rail");
    if(progressRail)workbenchObserver.observe(progressRail,{attributes:true,attributeFilter:["hidden"]});
  }

  const readFiniteMetric=value=>{
    if(value===null||value===undefined||value===""||(typeof value!=="number"&&typeof value!=="string"))return NaN;
    return Number(value);
  };
  const formatPercent=value=>{
    const number=readFiniteMetric(value);
    return !Number.isFinite(number)||number<0||number>100
      ?"—":Math.round(number)+"%";
  };
  const formatTemperature=value=>{
    const number=readFiniteMetric(value);
    return !Number.isFinite(number)||number<0||number>150
      ?"—":number.toLocaleString("pt-BR",{maximumFractionDigits:1})+"°C";
  };
  function renderPercent(key,value){
    const text=formatPercent(value);
    valueNodes.get(key).textContent=text;
    detailNodes.get(key).textContent=text;
    const number=readFiniteMetric(value);
    const valid=Number.isFinite(number)&&number>=0&&number<=100;
    const card=root.querySelector('[data-resource-card="'+key+'"]');
    if(card)card.dataset.available=String(valid);
  }
  function renderFanSnapshot(fan){
    const rpm=readFiniteMetric(fan&&fan.rpm);
    const maxRpm=readFiniteMetric(fan&&fan.max_rpm);
    const hasRpm=Number.isFinite(rpm)&&rpm>=0;
    const hasCeiling=Number.isFinite(maxRpm)&&maxRpm>0;
    const percentage=hasRpm&&hasCeiling?(rpm/maxRpm)*100:NaN;
    const hasPercentage=Number.isFinite(percentage)&&percentage>=0;
    const rpmLabel=hasRpm?Math.round(rpm).toLocaleString("pt-BR")+" RPM":"— RPM";
    const percentageLabel=hasPercentage
      ?percentage.toLocaleString("pt-BR",{maximumFractionDigits:1})+"% do teto"
      :hasRpm?"Teto de RPM indisponível":"Tacômetro indisponível";
    const boundedPercentage=hasPercentage?Math.min(100,Math.max(0,percentage)):0;
    const dashOffset=String(fanCircumference*(1-boundedPercentage/100));
    const gaugeLabel=hasPercentage
      ?Math.round(rpm).toLocaleString("pt-BR")+" RPM, "+percentage.toLocaleString("pt-BR",{maximumFractionDigits:1})+"% do teto configurado"
      :percentageLabel;
    fanRpmNodes.forEach(node=>{node.textContent=rpmLabel;});
    fanPercentNodes.forEach(node=>{node.textContent=percentageLabel;});
    fanRings.forEach(ring=>{ring.setAttribute("stroke-dashoffset",dashOffset);});
    fanGauges.forEach(gauge=>{
      gauge.dataset.available=String(hasRpm&&hasCeiling);
      gauge.dataset.overLimit=String(hasPercentage&&percentage>100);
      gauge.setAttribute("aria-label",gaugeLabel);
    });
    fanCard.dataset.available=String(hasRpm&&hasCeiling);
    fanCard.dataset.overLimit=String(hasPercentage&&percentage>100);
  }
  function renderSnapshot(data){
    const cpu=data.cpu||{},gpu=data.gpu||null,memory=data.memory||{};
    renderPercent("cpu",cpu.usage_percent);
    renderPercent("gpu",gpu?gpu.utilization_percent:null);
    renderPercent("memory",memory.usage_percent);
    const gpuCard=root.querySelector('[data-resource-card="gpu"]');
    if(gpuCard){
      const detail=[];
      const vramUsed=readFiniteMetric(gpu&&gpu.vram_used_bytes);
      const vramTotal=readFiniteMetric(gpu&&gpu.vram_total_bytes);
      const vramFree=readFiniteMetric(gpu&&gpu.vram_available_bytes);
      const gttUsed=readFiniteMetric(gpu&&gpu.gtt_used_bytes);
      const gttTotal=readFiniteMetric(gpu&&gpu.gtt_total_bytes);
      const formatGiB=value=>(value/1073741824).toLocaleString("pt-BR",{minimumFractionDigits:2,maximumFractionDigits:2})+" GiB";
      if(Number.isFinite(vramUsed)&&vramUsed>=0&&Number.isFinite(vramTotal)&&vramTotal>0){
        detail.push("VRAM "+formatGiB(vramUsed)+" / "+formatGiB(vramTotal)+
          (Number.isFinite(vramFree)&&vramFree>=0?" · livre "+formatGiB(vramFree):""));
      }
      if(Number.isFinite(gttUsed)&&gttUsed>=0&&Number.isFinite(gttTotal)&&gttTotal>0){
        detail.push("GTT "+formatGiB(gttUsed)+" / "+formatGiB(gttTotal));
      }
      const gpuClock=readFiniteMetric(gpu&&gpu.gpu_clock_mhz);
      const memoryClock=readFiniteMetric(gpu&&gpu.memory_clock_mhz);
      if(Number.isFinite(gpuClock)&&gpuClock>0)detail.push("SCLK "+Math.round(gpuClock)+" MHz");
      if(Number.isFinite(memoryClock)&&memoryClock>0)detail.push("MCLK "+Math.round(memoryClock)+" MHz");
      const power=readFiniteMetric(gpu&&gpu.power_w);
      if(Number.isFinite(power)&&power>=0)detail.push(power.toLocaleString("pt-BR",{maximumFractionDigits:1})+" W");
      const sensors=Array.isArray(gpu&&gpu.temperature_sensors)?gpu.temperature_sensors:[];
      const memorySensor=sensors.find(sensor=>sensor&&sensor.label==="mem");
      const memoryTemperature=readFiniteMetric(memorySensor&&memorySensor.temperature_celsius);
      if(Number.isFinite(memoryTemperature)&&memoryTemperature>=0&&memoryTemperature<=150){
        detail.push("VRAM temp "+formatTemperature(memoryTemperature));
      }
      const detailText=detail.length?detail.join(" · "):"Telemetria detalhada indisponível";
      gpuCard.title=detailText;
      gpuCard.setAttribute("aria-label","GPU · "+detailText);
    }
    const rawTemperature=gpu&&gpu.temperature_celsius;
    const temperatureValue=readFiniteMetric(rawTemperature);
    const temperature=formatTemperature(rawTemperature);
    valueNodes.get("temperature").textContent=temperature;
    detailNodes.get("temperature").textContent=temperature;
    const tempCard=root.querySelector('[data-resource-card="temperature"]');
    tempCard.dataset.available=String(Number.isFinite(temperatureValue)&&temperatureValue>=0&&temperatureValue<=150);
    renderFanSnapshot(data.fan||null);
    const generated=Date.parse(data.generated_at||"");
    const time=Number.isFinite(generated)?new Date(generated).toLocaleTimeString("pt-BR"):"";
    statusNode.textContent="Atualizado"+(time?" às "+time:"")+" · Agent local";
    root.dataset.state="online";
  }
  async function refresh(){
    if(refreshing||document.hidden)return;
    refreshing=true;
    requestController=new AbortController();
    const timeout=window.setTimeout(()=>requestController&&requestController.abort(),2200);
    try{
      const response=await fetch(endpoint,{
        method:"GET",mode:"cors",credentials:"omit",cache:"no-store",signal:requestController.signal,
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"
      });
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      if(!data||data.scope!=="local-read-only"||!data.cpu||!data.memory)throw new Error("invalid_resource_telemetry");
      renderSnapshot(data);
    }catch(error){
      statusNode.textContent=error&&error.name==="AbortError"
        ?"Agent local demorou a responder":"Telemetria indisponível · verifique o Agent local";
      root.dataset.state="offline";
      for(const key of ["cpu","gpu","memory"]){
        valueNodes.get(key).textContent="—";detailNodes.get(key).textContent="—";
        const card=root.querySelector('[data-resource-card="'+key+'"]');
        if(card)card.dataset.available="false";
      }
      valueNodes.get("temperature").textContent="—";detailNodes.get("temperature").textContent="—";
      root.querySelector('[data-resource-card="temperature"]').dataset.available="false";
      renderFanSnapshot(null);
    }finally{
      window.clearTimeout(timeout);requestController=null;refreshing=false;
    }
  }
  syncDockPosition();
  scheduleDockPositionSync();
  pollTimer=window.setInterval(()=>void refresh(),RESOURCE_MONITOR_REFRESH_INTERVAL_MS);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)void refresh();});
  window.addEventListener("beforeunload",()=>{
    if(pollTimer!==null)window.clearInterval(pollTimer);
    if(requestController)requestController.abort();
    document.removeEventListener("pointermove",handleHoverHandoff);
    if(resizeObserver)resizeObserver.disconnect();
    if(workbenchObserver)workbenchObserver.disconnect();
  },{once:true});
  syncExpanded();
  void refresh();
}
