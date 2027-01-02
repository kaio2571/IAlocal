// Nomes, origem e agrupamento dos modelos do inventário.
export function modelName(model){
  if(model.display_name)return model.display_name;
  if(model.source==="model-file"&&model.relative_path){
    const first=model.relative_path.split("/")[0];
    if(first&&first!=="."&&first!=="model")return first;
  }
  return model.name||"Modelo sem nome";
}
export function modelSource(model){
  const source=String(model.source||"");
  if(source.startsWith("ollama"))return "Ollama";
  if(source==="huggingface-cache")return "Hugging Face";
  if(source==="model-file")return "Arquivo local";
  return model.family||"Modelo local";
}
export function groupInventoryModels(models){
  const groups=new Map();
  const generic=new Set(["downloads","models","model","image","tts","weights","checkpoints","snapshots","hub","huggingface"]);
  for(const model of models||[]){
    if(model.source!=="model-file"||!model.relative_path){
      groups.set("single:"+String(model.source||"")+":"+String(model.name||""),model);
      continue;
    }
    const parts=String(model.relative_path).split("/").filter(Boolean);
    let rootIndex=parts.findIndex(part=>!generic.has(part.toLowerCase()));
    if(rootIndex<0)rootIndex=Math.max(0,parts.length-2);
    if(rootIndex>=parts.length-1&&parts.length>1)rootIndex=parts.length-2;
    const rootParts=parts.slice(0,rootIndex+1);
    const key="file-group:"+rootParts.join("/").toLowerCase();
    let group=groups.get(key);
    if(!group){
      group={...model,name:parts[rootIndex]||model.name,display_name:parts[rootIndex]||model.name,
        relative_path:rootParts.join("/"),locations:[],location_roots:[],artifacts:[],size_bytes:0,artifact_count:0,
        grouped_artifacts:true};
      groups.set(key,group);
    }
    group.artifacts.push(model);
    group.artifact_count++;
    group.size_bytes+=Number(model.size_bytes)||0;
    const fileRelative=String(model.relative_path||"");
    const fileLocations=Array.isArray(model.locations)?model.locations:[model.path].filter(Boolean);
    fileLocations.forEach(filePath=>{
      const absolute=String(filePath||"");
      const suffix="/"+fileRelative;
      if(!fileRelative||!absolute.startsWith("/")||!absolute.endsWith(suffix))return;
      const base=absolute.slice(0,-suffix.length);
      const locationRoot=(base.replace(/\/$/,"")+"/"+rootParts.join("/")).replace(/\/$/,"");
      if(!group.location_roots.includes(locationRoot))group.location_roots.push(locationRoot);
      if(!group.locations.includes(absolute))group.locations.push(absolute);
    });
    if(model.managed_by_ialocal)group.managed_by_ialocal=true;
    if(model.origin_label==="Baixado pelo IAlocal")group.origin_label=model.origin_label;
  }
  return Array.from(groups.values());
}
