// Leitura de CPU, RAM e GPU e estimativa de encaixe de um modelo na memória.
const finite=value=>value===null||value===undefined||value===""||!Number.isFinite(Number(value))||Number(value)<0?null:Number(value);
const percent=value=>{const number=finite(value);return number===null?null:Math.min(100,Math.round(number));};
const ratio=(used,total)=>used===null||!total?null:percent(used/total*100);

export function normalizeResources(payload){
  const cpu=payload?.cpu||{},memory=payload?.memory||{};
  const devices=(Array.isArray(payload?.gpu)?payload.gpu:payload?.gpu?[payload.gpu]:[]).map(device=>{
    const total=finite(device.vram_total_bytes??device.vram_bytes),free=finite(device.vram_free_bytes);
    const used=finite(device.vram_used_bytes)??(total!==null&&free!==null?total-free:null);
    return {
      name:String(device.name||device.vendor||"GPU"),total,used,
      busy:percent(device.gpu_busy_percent??device.utilization_percent),temperature:finite(device.temperature_celsius)
    };
  }).sort((a,b)=>(b.total||0)-(a.total||0));
  const ramTotal=finite(memory.total_bytes),ramUsed=finite(memory.used_bytes);
  return {
    cpu:{name:String(cpu.name||"Processador"),busy:percent(cpu.usage_percent),threads:finite(cpu.logical_threads)},
    ram:{total:ramTotal,used:ramUsed,percent:ratio(ramUsed,ramTotal)??percent(memory.usage_percent)},
    gpu:devices[0]?{...devices[0],percent:ratio(devices[0].used,devices[0].total)}:null
  };
}

// Compara o tamanho do arquivo com a capacidade total: a memória livre oscila e o próprio modelo pode já estar carregado.
export function estimateFit(sizeBytes,resources){
  const size=finite(sizeBytes),vram=resources?.gpu?.total||0,ram=resources?.ram?.total||0;
  if(!size||!ram)return {level:"unknown",label:"Sem estimativa",detail:"Falta o tamanho do modelo ou a leitura de memória deste computador.",share:null};
  const share=vram?Math.round(size/vram*100):null;
  if(vram&&size*1.1<=vram*.9)return {level:"good",label:"Cabe na GPU",detail:"O modelo deve caber inteiro na placa de vídeo.",share};
  if(size*1.1<=vram*.9+ram*.7)return {level:"limited",label:vram?"Divide com a RAM":"Usa a RAM",detail:vram?"Parte do modelo deve ir para a RAM, o que deixa as respostas mais lentas.":"Sem VRAM reportada, o modelo deve rodar pela RAM.",share};
  return {level:"blocked",label:"Não deve caber",detail:"O modelo é maior que a memória disponível neste computador.",share};
}
