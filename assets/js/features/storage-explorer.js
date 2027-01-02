// Explorador de discos e mapa de armazenamento.
import {lucideSvg} from "../core/icons.js";
import {$, bytes, esc} from "../core/dom.js";
import {groupInventoryModels, modelName, modelSource} from "../inventory/model-groups.js";

let storageRefreshTimer=null;
let storageCurrentPath="";
let storageCurrentVolume=null;
let storageCurrentSize=0;
let storageBrowseSequence=0;
async function storageRequest(url){
  const response=await fetch(url,{headers:{"X-IAlocal-Client":"web-v1"},cache:"no-store"});
  if(!response.ok)throw new Error(response.status===403?"Acesso fora dos volumes montados.":response.status===404?"O caminho não está mais disponível.":"Falha ao consultar o armazenamento ("+response.status+").");
  return response.json();
}
function renderStorageOverviewSummary(disks,volumes){
  const target=$("storageOverviewSummary");if(!target)return;
  const mounted=[...new Map((Array.isArray(volumes)?volumes:[]).map((volume,index)=>[
    String(volume.disk_name||"")+":"+String(volume.partition_name||index),volume
  ])).values()];
  const total=disks.reduce((sum,disk)=>sum+Math.max(0,Number(disk.size_bytes)||0),0);
  const used=mounted.reduce((sum,volume)=>sum+Math.max(0,Number(volume.used_bytes)||0),0);
  const free=mounted.reduce((sum,volume)=>sum+Math.max(0,Number(volume.free_bytes)||0),0);
  const stats=[
    ["Discos físicos",String(disks.length),disks.length===1?"dispositivo identificado":"dispositivos identificados"],
    ["Capacidade instalada",bytes(total),"somatório dos dispositivos"],
    ["Em uso",bytes(used),"em partições montadas"],
    ["Espaço livre",bytes(free),"em partições montadas"]
  ];
  target.innerHTML=stats.map(stat=>'<article class="storage-stat-card"><span class="storage-stat-label">'+esc(stat[0])+'</span><strong>'+esc(stat[1])+'</strong><small>'+esc(stat[2])+'</small></article>').join("");
}
function renderStorageDisks(disks){
  const target=$("storageDiskList");if(!target)return;
  const volumes=storageOverviewCache?.volumes||[];
  renderStorageOverviewSummary(disks,volumes);
  const volumeIndexFor=(diskName,partitionName)=>volumes.findIndex(volume=>volume.disk_name===diskName&&volume.partition_name===partitionName);
  target.innerHTML=disks.length?disks.map(disk=>{
    const partitions=Array.isArray(disk.partitions)?disk.partitions:[];
    const diskSize=Math.max(1,Number(disk.size_bytes)||1);
    const partitionTotal=partitions.reduce((total,part)=>total+Math.max(0,Number(part.size_bytes)||0),0);
    const unallocated=Math.max(0,(Number(disk.size_bytes)||0)-partitionTotal);
    const segments=partitions.map((part,index)=>{
      const size=Math.max(0,Number(part.size_bytes)||0);
      const percent=size/diskSize*100;
      const hue=(205+index*47)%360;
      return '<span class="storage-partition-segment" style="flex:0 0 '+percent.toFixed(6)+'%;--tile-hue:'+hue+'" title="'+esc(part.name||"Partição")+' · '+esc(bytes(size))+'" aria-hidden="true"></span>';
    }).join("")+(unallocated>0?'<span class="storage-partition-segment is-unallocated" style="flex:0 0 '+(unallocated/diskSize*100).toFixed(6)+'%" title="Espaço não particionado · '+esc(bytes(unallocated))+'" aria-hidden="true"></span>':"");
    const cards=partitions.map((part,index)=>{
      const volumeIndex=volumeIndexFor(disk.name,part.name);
      const volume=volumeIndex>=0?volumes[volumeIndex]:null;
      const paths=Array.isArray(part.mountpoints)?part.mountpoints:[];
      const mountpoint=volume?.mountpoint||part.primary_mountpoint||paths[0]||"";
      const aliases=paths.filter(path=>path&&path!==mountpoint);
      const usedPercent=volume&&volume.total_bytes?Math.min(100,Math.max(0,volume.used_bytes/volume.total_bytes*100)):0;
      const active=!!(storageCurrentVolume&&storageCurrentVolume.disk_name===disk.name&&storageCurrentVolume.partition_name===part.name);
      const hue=(205+index*47)%360;
      const pathText=mountpoint||"Não montada";
      const openButton=volume?'<button type="button" class="storage-partition-open" data-storage-volume="'+volumeIndex+'" aria-label="Explorar '+esc(part.name)+' em '+esc(mountpoint)+'"><span>Explorar</span><span aria-hidden="true">→</span></button>':'<span class="storage-partition-unmounted">Não montada</span>';
      const aliasDetails=aliases.length?'<details class="storage-mountpoint-details"><summary>Outros pontos ('+aliases.length+')</summary>'+aliases.map(path=>'<button type="button" data-storage-volume-path="'+esc(path)+'" data-storage-volume-index="'+volumeIndex+'">'+esc(path)+'</button>').join("")+'</details>':"";
      const usage=volume?'<div class="storage-partition-usage"><div class="storage-partition-usage-heading"><span>Uso do volume</span><strong>'+usedPercent.toFixed(0)+'%</strong></div><div class="storage-partition-progress" role="progressbar" aria-label="Uso de '+esc(part.name)+'" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+usedPercent.toFixed(0)+'" aria-valuetext="'+usedPercent.toFixed(1)+'% usado"><span style="width:'+usedPercent.toFixed(2)+'%"></span></div><div class="storage-partition-capacity"><span><strong>'+esc(bytes(volume.used_bytes))+'</strong> usados</span><span><strong>'+esc(bytes(volume.free_bytes))+'</strong> livres</span></div></div>':"";
      return '<article class="storage-partition-card'+(active?' is-active':'')+'"><div class="storage-partition-heading"><div class="storage-partition-ident"><span class="storage-partition-color" style="--tile-hue:'+hue+'" aria-hidden="true"></span><strong>'+esc(part.name||"Partição")+'</strong></div><span class="storage-partition-size">'+esc(bytes(part.size_bytes))+'</span></div><div class="storage-partition-meta"><span class="storage-partition-filesystem">'+esc(part.filesystem||"Sistema de arquivos não identificado")+'</span><span class="storage-partition-mountpoint">'+esc(pathText)+'</span></div>'+usage+'<div class="storage-partition-actions">'+openButton+aliasDetails+'</div></article>';
    }).join("");
    return '<article class="storage-disk-card"><div class="storage-disk-heading"><div class="storage-disk-heading-main"><span class="storage-disk-icon">'+lucideSvg("hard-drive")+'</span><div class="storage-disk-info"><strong>'+esc(disk.name||disk.path||"Disco")+'</strong><span>'+esc(disk.model||"Modelo não identificado")+' · '+esc(disk.transport||"transporte desconhecido")+'</span></div></div><div class="storage-disk-capacity"><strong>'+esc(bytes(disk.size_bytes))+'</strong><small>CAPACIDADE</small></div></div><div class="storage-disk-map-heading"><span>Distribuição das partições</span><span>'+partitions.length+' '+(partitions.length===1?"partição":"partições")+'</span></div><div class="storage-disk-track" role="img" aria-label="Distribuição proporcional das partições do disco '+esc(disk.name)+'">'+(segments||'<span class="storage-partition-segment is-unallocated" style="flex:1"></span>')+'</div><div class="storage-disk-partitions">'+(cards||'<div class="empty-state">Nenhuma partição identificada neste disco.</div>')+'</div></article>';
  }).join(""):'<div class="empty-state">Nenhum dispositivo de bloco foi identificado.</div>';

  if(!target.dataset.bound){
    target.dataset.bound="1";
    target.addEventListener("click",event=>{
      const alias=event.target.closest("[data-storage-volume-path]");
      if(alias){
        const index=Number(alias.dataset.storageVolumeIndex);
        const volume=storageOverviewCache?.volumes?.[index];
        const path=alias.dataset.storageVolumePath;
        if(volume&&path)browseStoragePath(path,volume.used_bytes,{...volume,mountpoint:path});
        return;
      }
      const button=event.target.closest("[data-storage-volume]");
      if(!button||!storageOverviewCache)return;
      const volume=storageOverviewCache.volumes[Number(button.dataset.storageVolume)];
      if(volume)browseStoragePath(volume.mountpoint,volume.used_bytes,volume);
    });
  }
}
let storageOverviewCache=null;
function storagePathMatchesMountpoint(path,mountpoint){
  const normalized=String(mountpoint||"").replace(/\/+$/,"")||"/";
  return !!path&&(path===normalized||path.startsWith(normalized==="/"?"/":normalized+"/"));
}
function storageVolumeForPath(path,fallback=storageCurrentVolume){
  const volumes=storageOverviewCache?.volumes||[];
  let best=null;
  for(const volume of volumes){
    const mountpoints=Array.isArray(volume.mountpoints)?volume.mountpoints:[volume.mountpoint];
    for(const root of mountpoints){
      if(root&&storagePathMatchesMountpoint(path,root)&&(!best||root.length>best.root.length)){
        best={volume,root};
      }
    }
  }
  return best?{...best.volume,mountpoint:best.root}:fallback;
}
async function browseStoragePath(path,sizeHint=0,volume=storageCurrentVolume){
  if(!path)return;
  volume=storageVolumeForPath(path,volume);
  const sequence=++storageBrowseSequence;
  const status=$("storageBrowseStatus");
  if(status)status.textContent="Lendo metadados das pastas…";
  try{
    const data=await storageRequest("http://127.0.0.1:47653/v1/storage/browse?path="+encodeURIComponent(path)+"&limit=250");
    if(sequence!==storageBrowseSequence)return;
    storageCurrentPath=data.path;storageCurrentSize=sizeHint||0;storageCurrentVolume=volume||storageCurrentVolume;
    renderStorageDisks(storageOverviewCache?.disks||[]);
    renderStorageDirectory(data);
  }catch(error){
    if(sequence!==storageBrowseSequence)return;
    if(status)status.textContent=error.message||"Não foi possível abrir esta localização.";
    const map=$("storageTreemap");if(map)map.innerHTML="";
    const list=$("storageEntryList");if(list)list.innerHTML="";const count=$("storageEntryCount");if(count)count.textContent="— itens";
  }
}
function storageSquarify(items){
  const valid=(Array.isArray(items)?items:[])
    .map(item=>({...item,area:Math.max(0,Number(item.weightBytes)||0)}))
    .filter(item=>item.area>0)
    .sort((a,b)=>b.area-a.area);
  const total=valid.reduce((sum,item)=>sum+item.area,0);
  if(!valid.length||total<=0)return [];
  valid.forEach(item=>{item.area=item.area/total*10000;});
  const placed=[];
  let remaining=valid.slice();
  let rect={x:0,y:0,w:100,h:100};
  const sumArea=row=>row.reduce((sum,item)=>sum+item.area,0);
  function worst(row,side){
    if(!row.length||side<=0)return Infinity;
    const sum=sumArea(row);
    let min=Infinity,max=0;
    for(const item of row){min=Math.min(min,item.area);max=Math.max(max,item.area);}
    if(min<=0||sum<=0)return Infinity;
    const side2=side*side,sum2=sum*sum;
    return Math.max(side2*max/sum2,sum2/(side2*min));
  }
  function placeRow(row){
    if(!row.length||rect.w<=0||rect.h<=0)return;
    const area=sumArea(row);
    if(rect.w>=rect.h){
      const stripWidth=Math.min(rect.w,area/rect.h);
      let cursorY=rect.y;
      for(const item of row){
        const itemHeight=stripWidth>0?item.area/stripWidth:0;
        placed.push({item,x:rect.x,y:cursorY,w:stripWidth,h:itemHeight});
        cursorY+=itemHeight;
      }
      rect={x:rect.x+stripWidth,y:rect.y,w:Math.max(0,rect.w-stripWidth),h:rect.h};
    }else{
      const stripHeight=Math.min(rect.h,area/rect.w);
      let cursorX=rect.x;
      for(const item of row){
        const itemWidth=stripHeight>0?item.area/stripHeight:0;
        placed.push({item,x:cursorX,y:rect.y,w:itemWidth,h:stripHeight});
        cursorX+=itemWidth;
      }
      rect={x:rect.x,y:rect.y+stripHeight,w:rect.w,h:Math.max(0,rect.h-stripHeight)};
    }
  }
  let row=[];
  while(remaining.length){
    const candidate=remaining[0];
    const side=Math.min(rect.w,rect.h);
    if(!row.length||worst(row.concat(candidate),side)<=worst(row,side)){
      row.push(remaining.shift());
    }else{
      placeRow(row);
      row=[];
    }
  }
  placeRow(row);
  return placed.map(part=>({...part,areaPercent:part.w*part.h/100}));
}
function renderStorageDirectory(data){
  const volume=storageCurrentVolume;
  const title=$("storageCurrentTitle"),map=$("storageTreemap"),list=$("storageEntryList"),status=$("storageBrowseStatus");
  if(title)title.textContent=data.path.split("/").filter(Boolean).pop()||data.path;
  const parent=$("storageUpButton");if(parent)parent.disabled=!volume||data.path===volume.mountpoint;
  const crumb=$("storageBreadcrumb");
  if(crumb&&volume){
    const relative=data.path===volume.mountpoint?[]:data.path.slice(volume.mountpoint.length).split("/").filter(Boolean);
    let cursor=volume.mountpoint;
    const parts=['<button type="button" data-storage-crumb="'+esc(cursor)+'">'+esc(volume.mountpoint)+'</button>'];
    relative.forEach(part=>{cursor=cursor.replace(/\/$/,"")+"/"+part;parts.push('<span aria-hidden="true">/</span><button type="button" data-storage-crumb="'+esc(cursor)+'">'+esc(part)+'</button>');});
    crumb.innerHTML=parts.join("");
    if(!crumb.dataset.bound){
      crumb.dataset.bound="1";
      crumb.addEventListener("click",event=>{const button=event.target.closest("[data-storage-crumb]");if(button)browseStoragePath(button.dataset.storageCrumb,0,storageCurrentVolume);});
    }
  }
  const entries=Array.isArray(data.entries)?data.entries:[];
  const entryCount=$("storageEntryCount");
  if(entryCount)entryCount.textContent=(data.truncated?entries.length+"+":String(entries.length))+" "+(entries.length===1?"item":"itens");
  const sum=entries.reduce((total,item)=>total+Math.max(0,Number(item.size_bytes)||0),0);
  const atRoot=!!volume&&data.path===volume.mountpoint;
  const denominator=atRoot?Math.max(1,Number(volume.total_bytes)||1):Math.max(1,Number(storageCurrentSize)||sum);
  const knownUsed=atRoot?Math.max(0,Number(volume.used_bytes)||0):denominator;
  const displayedSum=Math.min(sum,knownUsed);
  const scale=sum>knownUsed&&sum>0?knownUsed/sum:1;
  const unknown=Math.max(0,knownUsed-displayedSum);
  const free=atRoot?Math.max(0,Number(volume.free_bytes)||0):0;
  const mapItems=entries.map(item=>{
    const measured=Math.max(0,Number(item.size_bytes)||0);
    return {kind:item.kind==="directory"?"directory":item.kind==="symlink"?"symlink":"file",
      name:item.name,sizeBytes:measured,weightBytes:measured*scale,
      complete:item.size_complete!==false,item};
  }).filter(item=>item.weightBytes>0);
  if(unknown>0){
    const unknownEntries=entries.filter(item=>item.kind==="directory"&&item.size_complete===false&&!(Number(item.size_bytes)>0)).length;
    const unknownName=data.truncated?"Itens não listados":unknownEntries?"Tamanho não medido":"Não detalhado";
    mapItems.push({kind:"unknown",name:unknownName,sizeBytes:unknown,weightBytes:unknown,complete:false,
      detail:unknownEntries?unknownEntries+" diretório(s) sem medição completa":"Espaço sem detalhamento individual"});
  }
  if(free>0)mapItems.push({kind:"free",name:"Espaço livre",sizeBytes:free,weightBytes:free,complete:true,detail:"Capacidade livre no volume"});
  const layout=storageSquarify(mapItems);
  const tiles=layout.map(({item,x,y,w,h,areaPercent})=>{
    const density=areaPercent>=12?"is-large":areaPercent>=3.5?"is-medium":areaPercent>=1.1?"is-compact":"is-micro";
    const style='left:'+x.toFixed(4)+'%;top:'+y.toFixed(4)+'%;width:'+w.toFixed(4)+'%;height:'+h.toFixed(4)+'%;--tile-hue:207';
    const area='data-storage-area-bytes="'+Math.round(item.weightBytes)+'" data-storage-area-percent="'+areaPercent.toFixed(4)+'"';
    const label=item.kind==="unknown"?(item.detail||"Espaço sem detalhamento"):item.kind==="free"?"Capacidade livre":item.name;
    const detail=item.kind==="unknown"?"Área residual do volume":item.kind==="free"?"Livre":item.complete?"Tamanho medido":"Estimativa parcial";
    const titleText=esc(label)+" · "+esc(bytes(item.sizeBytes))+" · "+detail;
    if(item.kind==="directory"){
      const showName=areaPercent>=.8?esc(item.name):"";
      const showSize=areaPercent>=2.2?'<small class="storage-tile-size">'+esc(bytes(item.sizeBytes))+(item.complete?"":" · parcial")+'</small>':"";
      const showIcon=areaPercent>=2.2?'<span class="storage-tile-icon">'+lucideSvg("folder")+'</span>':"";
      const action=areaPercent>=12?'<span class="storage-tile-open">Explorar pasta <span aria-hidden="true">→</span></span>':"";
      return '<button type="button" class="storage-map-tile is-directory '+density+'" data-storage-open="'+esc(item.name)+'" data-storage-size="'+Math.round(item.sizeBytes)+'" data-storage-complete="'+item.complete+'" '+area+' style="'+style+'" title="'+titleText+'" aria-label="Abrir pasta '+esc(item.name)+', '+esc(bytes(item.sizeBytes))+'"><span class="storage-tile-kicker">PASTA</span>'+showIcon+'<strong class="storage-tile-name">'+showName+'</strong>'+showSize+action+'</button>';
    }
    if(item.kind==="file"||item.kind==="symlink"){
      const icon=areaPercent>=2.2?'<span class="storage-tile-icon">'+lucideSvg(item.kind==="symlink"?"link":"file")+'</span>':"";
      const showName=areaPercent>=1.2?esc(item.name):"";
      const showSize=areaPercent>=2.2?'<small class="storage-tile-size">'+esc(bytes(item.sizeBytes))+'</small>':"";
      return '<div class="storage-map-tile is-file '+density+'" '+area+' style="'+style+'" title="'+titleText+'"><span class="storage-tile-kicker">'+(item.kind==="symlink"?"LINK":"ARQUIVO")+'</span>'+icon+'<strong class="storage-tile-name">'+showName+'</strong>'+showSize+'</div>';
    }
    const className=item.kind==="free"?"is-free":"is-unknown";
    const showName=areaPercent>=1.2?esc(item.name):"";
    const showSize=areaPercent>=2.2?'<small class="storage-tile-size">'+esc(bytes(item.sizeBytes))+'</small>':"";
    return '<div class="storage-map-tile '+className+' '+density+'" '+area+' style="'+style+'" title="'+titleText+'"><span class="storage-tile-kicker">VOLUME</span><strong class="storage-tile-name">'+showName+'</strong>'+showSize+'</div>';
  }).join("");
  if(map){
    map.innerHTML=tiles||'<div class="storage-map-empty"><strong>Nenhum item para exibir</strong><span>Esta pasta está vazia ou não contém itens legíveis.</span></div>';
    map.setAttribute("aria-label","Treemap proporcional do conteúdo de "+data.path);
    if(!map.dataset.bound){
      map.dataset.bound="1";
      map.addEventListener("click",event=>{
        const button=event.target.closest("[data-storage-open]");
        if(!button||!storageCurrentPath)return;
        const size=Number(button.dataset.storageSize)||0;
        browseStoragePath(storageCurrentPath.replace(/\/$/,"")+"/"+button.dataset.storageOpen,button.dataset.storageComplete==="true"?size:0,storageCurrentVolume);
      });
    }
  }
  if(list){
    list.innerHTML=entries.length?entries.map(item=>{
      const directory=item.kind==="directory",symlink=item.kind==="symlink";
      const kindLabel=directory?"Pasta":symlink?"Link simbólico":"Arquivo";
      const detail=symlink?"Destino não seguido por segurança":item.size_complete===false?"Tamanho estimado":"Leitura somente · metadados";
      const sizeLabel=bytes(item.size_bytes);
      return '<div class="storage-entry-row"><span class="storage-entry-kind">'+(directory?lucideSvg("folder"):symlink?lucideSvg("link"):lucideSvg("file"))+'</span><span class="storage-entry-main"><strong class="storage-entry-name">'+esc(item.name)+'</strong><small>'+kindLabel+' · '+detail+'</small></span><span class="storage-entry-size"><strong>'+esc(sizeLabel)+'</strong><small>'+(item.size_complete===false?"Parcial":"Tamanho")+'</small></span>'+(directory?'<button type="button" class="storage-entry-open" data-storage-open="'+esc(item.name)+'" data-storage-size="'+Math.round(item.size_bytes||0)+'" data-storage-complete="'+(item.size_complete!==false)+'">Abrir <span aria-hidden="true">→</span></button>':'<span class="storage-entry-readonly">'+(symlink?"Não seguido":"Somente leitura")+'</span>')+'</div>';
    }).join(""):'<div class="storage-map-empty"><strong>Nenhum item nesta pasta</strong><span>Não há arquivos ou subpastas legíveis no caminho selecionado.</span></div>';
    if(!list.dataset.bound){
      list.dataset.bound="1";
      list.addEventListener("click",event=>{
        const button=event.target.closest("[data-storage-open]");
        if(!button||!storageCurrentPath)return;
        const size=Number(button.dataset.storageSize)||0;
        browseStoragePath(storageCurrentPath.replace(/\/$/,"")+"/"+button.dataset.storageOpen,button.dataset.storageComplete==="true"?size:0,storageCurrentVolume);
      });
    }
  }
  const partial=entries.some(item=>item.size_complete===false)||data.truncated;
  if(status)status.textContent=(partial?"Leitura parcial · itens sem tamanho concluído são agrupados na área não detalhada. ":"Leitura concluída. ")+entries.length+(entries.length===1?" item exibido.":" itens exibidos.");
  const updated=$("storageUpdatedAt");if(updated)updated.textContent="Atualizado às "+new Date(data.generated_at||Date.now()).toLocaleTimeString();
}
async function refreshStorageExplorer(){
  try{
    const overview=await storageRequest("http://127.0.0.1:47653/v1/storage/overview");
    storageOverviewCache=overview;
    renderStorageDisks(overview.disks||[]);
    if(!overview.volumes?.length){
      const map=$("storageTreemap");if(map)map.innerHTML="";
      const list=$("storageEntryList");if(list)list.innerHTML="";
      const status=$("storageBrowseStatus");if(status)status.textContent="Nenhuma partição montada de disco físico está disponível para navegação.";
      return;
    }
    let volume=overview.volumes.find(item=>storageCurrentVolume&&item.disk_name===storageCurrentVolume.disk_name&&item.partition_name===storageCurrentVolume.partition_name);
    if(!volume)volume=overview.volumes.find(item=>Array.isArray(item.mountpoints)&&item.mountpoints.includes("/"));
    if(!volume)volume=[...overview.volumes].sort((a,b)=>(Number(b.partition_size_bytes)||Number(b.total_bytes)||0)-(Number(a.partition_size_bytes)||Number(a.total_bytes)||0))[0];
    if(storageCurrentPath)volume=storageVolumeForPath(storageCurrentPath,volume);
    const path=storageCurrentPath&&storagePathMatchesMountpoint(storageCurrentPath,volume.mountpoint)?storageCurrentPath:volume.mountpoint;
    const hint=path===volume.mountpoint?volume.used_bytes:storageCurrentSize;
    await browseStoragePath(path,hint,volume);
  }catch(error){
    const status=$("storageBrowseStatus");if(status)status.textContent=error.message||"Agente local indisponível para consultar os discos.";
  }
}
function startStorageExplorer(){
  const refresh=$("storageRefreshButton");
  if(refresh&&!refresh.dataset.bound){refresh.dataset.bound="1";refresh.addEventListener("click",refreshStorageExplorer);}
  const up=$("storageUpButton");
  if(up&&!up.dataset.bound){up.dataset.bound="1";up.addEventListener("click",()=>{
    if(!storageCurrentVolume||!storageCurrentPath||storageCurrentPath===storageCurrentVolume.mountpoint)return;
    const parent=storageCurrentPath.replace(/\/$/,"").split("/").slice(0,-1).join("/")||"/";
    browseStoragePath(parent,0,storageCurrentVolume);
  });}
  if(storageRefreshTimer)clearInterval(storageRefreshTimer);
  refreshStorageExplorer();
  storageRefreshTimer=window.setInterval(refreshStorageExplorer,10000);
}
export function renderStorage(data){
  const models=groupInventoryModels(data.models||[]),modelTarget=$("storageModelList");
  if(modelTarget){
    modelTarget.innerHTML=models.length?models.map(model=>{
      const locations=Array.isArray(model.locations)?model.locations:[model.path].filter(Boolean);
      return '<div class="resource-row"><div><div class="resource-name">'+esc(modelName(model))+'</div><div class="resource-meta">'+esc(bytes(model.size_bytes))+' · '+esc(modelSource(model))+'</div></div><span class="resource-value">'+locations.length+' local(is)</span></div>'+locations.map(path=>'<div class="hardware-row"><strong>Localização</strong><span>'+esc(path)+'</span></div>').join("");
    }).join(""):'<div class="empty-state">Nenhum armazenamento de modelos identificado.</div>';
  }
  startStorageExplorer();
}
