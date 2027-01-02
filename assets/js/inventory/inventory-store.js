// Inventário local: cache, validade e coleta pelo Agent.
import {AGENT_URL, AUTO_INVENTORY_MAX_AGE_MS, INVENTORY_KEY} from "../core/config.js";
import {safeGet, safeSet} from "../core/dom.js";

function getSavedInventory(){
  try{const raw=safeGet(INVENTORY_KEY);return raw?JSON.parse(raw):null;}catch{return null;}
}
export function saveInventory(payload){safeSet(INVENTORY_KEY,JSON.stringify(payload));}
export function getInventory(){
  const saved=getSavedInventory();
  return saved&&saved.data?saved:null;
}
export function isInventoryFresh(payload,now=Date.now()){
  if(!payload||!payload.data)return false;
  const scannedAt=Date.parse(payload.scanned_at||payload.data.generated_at||"");
  const age=now-scannedAt;
  return Number.isFinite(scannedAt)&&scannedAt>0&&age>=0&&age<AUTO_INVENTORY_MAX_AGE_MS;
}
export async function fetchAgentInventory(){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),25000);
  try{
    const response=await fetch(AGENT_URL,{
      method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1"},
      targetAddressSpace:"loopback",signal:controller.signal
    });
    if(!response.ok)throw new Error("HTTP "+response.status);
    return await response.json();
  }finally{clearTimeout(timer);}
}
export async function ensureMediaAgentVersion(){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),3500);
  try{
    const response=await fetch("http://127.0.0.1:47653/health",{
      method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1"},
      targetAddressSpace:"loopback",signal:controller.signal
    });
    if(!response.ok)throw new Error("Não foi possível verificar a versão do IAlocal Agent.");
    const data=await response.json();
    const current=String(data.version||"0").split(".").map(part=>Number(part)||0);
    const required=[0,29,8];
    const older=required.some((value,index)=>{
      for(let i=0;i<index;i++){if(current[i]!==required[i])return current[i]<required[i];}
      return (current[index]||0)<value;
    });
    if(older)throw new Error("Atualize o IAlocal Agent para a versão 0.29.8 ou superior para sincronizar as rotas e o manifesto atual de modelos especializados.");
    return data;
  }catch(error){
    if(error.name==="AbortError")throw new Error("O IAlocal Agent não respondeu à verificação de versão. Inicie ou atualize o Agent e tente novamente.");
    throw error;
  }finally{
    clearTimeout(timer);
  }
}
export async function inspectApi(service){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),1800);
  try{
    const response=await fetch(service.base+service.endpoint,{
      method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
      targetAddressSpace:"loopback",signal:controller.signal
    });
    if(!response.ok)throw new Error("HTTP "+response.status);
    return {service,online:true,models:service.parse(await response.json())};
  }catch{return {service,online:false,models:[]};}
  finally{clearTimeout(timer);}
}
