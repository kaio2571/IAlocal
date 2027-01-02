// Catálogo RWKV-7 em GGUF: gerações, tamanhos e arquivos publicados por shoumenchougou no Hugging Face.
// Fonte: https://huggingface.co/shoumenchougou — lista de arquivos conferida em 02/01/2027.
export const RWKV_PUBLISHER="shoumenchougou";
export const RWKV_LICENSE="Apache 2.0";
export const RWKV_MIN_OLLAMA="0.33.2";

// Tamanho aproximado de cada arquivo em GiB. Varia pouco entre gerações do mesmo porte.
export const RWKV_FILE_SIZES_GIB={
  "0.1B":{Q4_K_M:0.12,Q5_K_M:0.14,Q6_K:0.16,Q8_0:0.20,FP16:0.36},
  "0.4B":{Q4_K_M:0.28,Q5_K_M:0.32,Q6_K:0.37,Q8_0:0.47,FP16:0.85},
  "1.5B":{Q4_K_M:0.95,Q5_K_M:1.09,Q6_K:1.24,Q8_0:1.58,FP16:2.87},
  "2.9B":{Q4_K_M:1.79,Q5_K_M:2.08,Q6_K:2.39,Q8_0:3.03,FP16:5.53},
  "7.2B":{Q4_K_M:4.27,Q5_K_M:5.02,Q6_K:5.81,Q8_0:7.39,FP16:13.48},
  "13.3B":{Q4_K_M:7.88,Q5_K_M:9.31,Q6_K:10.83,Q8_0:13.72,FP16:24.91}
};

// [geração, porte, sufixo do arquivo de 16 bits, sufixo extra de Q4/Q5]
// O sufixo traz a data de publicação e o contexto declarado; "" indica que o arquivo não existe.
const RELEASES=[
  ["G1o","1.5B","20261231-ctx65536-FP16"],["G1o","2.9B","20261231-ctx65536-FP16"],["G1o","7.2B","20261231-ctx65536-FP16"],["G1o","13.3B","20261231-ctx65536-FP16"],
  ["G1n","1.5B","20261212-ctx65536-FP16"],["G1n","2.9B","20261212-ctx65536-FP16"],["G1n","7.2B","20261212-ctx65536-FP16"],["G1n","13.3B","20261212-ctx65536-FP16"],
  ["G1m","1.5B","20261130-ctx65536-FP16"],["G1m","2.9B","20261130-ctx65536-FP16"],["G1m","7.2B","20261130-ctx65536-FP16"],["G1m","13.3B","20261130-ctx65536-FP16"],
  ["G1l","1.5B","20261031-ctx34304-FP16"],["G1l","2.9B","20261031-ctx34304-FP16"],["G1l","7.2B","20261031-ctx34304-FP16"],["G1l","13.3B","20261031-ctx34304-FP16"],
  ["G1k","1.5B","20260930-ctx25600-FP16"],["G1k","2.9B","20260930-ctx25600-FP16"],["G1k","7.2B","20260930-ctx25600-FP16"],["G1k","13.3B","20260930-ctx25600-FP16"],
  ["G1j","1.5B","20260831-ctx16384-FP16"],["G1j","2.9B","20260831-ctx16384-FP16"],["G1j","7.2B","20260831-ctx16384-FP16"],["G1j","13.3B","20260831-ctx16384-FP16"],
  ["G1i","1.5B","20260805-ctx16384-FP16"],["G1i","2.9B","20260805-ctx16384-FP16"],["G1i","7.2B","20260805-ctx16384-FP16"],["G1i","13.3B","20260805-ctx16384-FP16"],
  ["G1h","1.5B","20260710-ctx10240-FP16"],["G1h","2.9B","20260710-ctx10240-FP16"],["G1h","7.2B","20260710-ctx10240-FP16"],["G1h","13.3B","20260710-ctx10240-FP16"],
  ["G1g","1.5B","20260526-ctx8192-FP16"],["G1g","2.9B","20260526-ctx8192-FP16"],["G1g","7.2B","20260523-ctx8192-FP16"],["G1g","13.3B","20260523-ctx8192-FP16"],
  ["G1f","1.5B","20260419-ctx8192-FP16"],["G1f","2.9B","20260420-ctx8192-FP16"],["G1f","7.2B","20260414-ctx8192-FP16"],["G1f","13.3B","20260415-ctx8192-FP16"],
  ["G1e","1.5B","20260309-ctx8192-FP16","better_quantization-20260319"],["G1e","2.9B","20260312-ctx8192-FP16","better_quantization-20260319"],
  ["G1e","7.2B","20260301-ctx8192-FP16","better_quantization-20260319"],["G1e","13.3B","20260309-ctx8192-FP16","better_quantization-20260319"],
  ["G1d","0.1B","20260129-ctx8192-FP16","better_quantization-20260326"],["G1d","0.4B","20260210-ctx8192-FP16","better_quantization-20260326"],
  ["G1d","1.5B","20260212-ctx8192-FP16"],["G1d","2.9B","20260131-ctx8192-FP16"],["G1d","7.2B","20260131-ctx8192-FP16"],["G1d","13.3B","20260131-ctx8192-FP16"],
  ["G1c","1.5B","20260110-ctx8192-FP16"],["G1c","2.9B","20251231-ctx8192-FP16"],["G1c","7.2B","20251231-ctx8192-FP16"],["G1c","13.3B","20251231-ctx8192-FP16"],
  ["G1b","1.5B","20251202-ctx8192-FP16"],["G1b","2.9B","20251205-ctx8192-FP16"],
  ["G1a4","2.9B","20251118-ctx8192-FP16"],
  ["G1a3","1.5B","20251015-fp16"],["G1a3","2.9B","20251103-ctx8192-fp16"],
  ["G1a2","1.5B",""],
  ["G1a","0.1B","FP16"],["G1a","0.4B","FP16"],["G1a","1.5B","FP16"],["G1a","2.9B","FP16"],
  ["G0b","7.2B","20251220-ctx8192-FP16"],["G0b","13.3B","20251130-ctx8192-FP16"],
  ["G0a4","7.2B","20251208-ctx8192-FP16"],["G0a4","13.3B","20251114-ctx8192-FP16"],
  ["G0a3","7.2B","20251029-ctx8192-FP16"],["G0a3","13.3B","20251031-ctx4096-fp16"],
  ["G0a2","7.2B","20251005-fp16"]
];
// Dois repositórios usam "b" minúsculo no nome.
const LOWERCASE_REPOSITORIES=new Set(["G1e 2.9B","G1e 13.3B"]);

function buildRelease([generation,size,fullPrecision,suffix=""]){
  const repositorySize=LOWERCASE_REPOSITORIES.has(generation+" "+size)?size.toLowerCase():size;
  const repository=RWKV_PUBLISHER+"/RWKV7-"+generation+"-"+repositorySize+"-GGUF";
  const prefix="rwkv7-"+generation.toLowerCase()+"-"+size.toLowerCase()+"-";
  const date=/^\d{8}/.exec(fullPrecision)?.[0]||"";
  const files=Object.entries(RWKV_FILE_SIZES_GIB[size]).filter(([quantization])=>quantization!=="FP16"||fullPrecision).map(([quantization,sizeGib])=>{
    // Nomes fora do padrão usam o arquivo completo como tag, forma aceita pelo Hugging Face no Ollama.
    const special=quantization==="FP16"?fullPrecision:suffix&&/^Q[45]/.test(quantization)?quantization+"-"+suffix:"";
    return {quantization,sizeGib,model:"hf.co/"+repository+":"+(special?prefix+special+".gguf":quantization)};
  });
  return {
    generation,size,files,repository,
    published:date?date.slice(6)+"/"+date.slice(4,6)+"/"+date.slice(0,4):"",
    contextTokens:Number(/ctx(\d+)/.exec(fullPrecision)?.[1])||0,
    recommended:parseFloat(size)<=1.5?"Q6_K":"Q4_K_M"
  };
}
export const RWKV_RELEASES=RELEASES.map(buildRelease);
export const RWKV_GENERATIONS=[...new Set(RWKV_RELEASES.map(release=>release.generation))];
export const RWKV_SIZES=Object.keys(RWKV_FILE_SIZES_GIB);

// Pesos mais uma folga para estado e buffers. O estado recorrente não cresce com o contexto.
export function rwkvRequirements(release,file){
  return {
    ramGb:Number((file.sizeGib+1.5).toFixed(1)),vramGb:Number((file.sizeGib*1.05+0.4).toFixed(1)),
    cpuFallback:true,quantization:file.quantization,contextTokens:release.contextTokens||8192,amdBackendUnverified:true
  };
}
