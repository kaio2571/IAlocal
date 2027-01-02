// Arquivos de código gerados nas respostas: extração, download e prévia.
import {lucideSvg} from "../core/icons.js";

const CHAT_CODE_FORMATS = Object.freeze({
  html:{extension:"html",mimeType:"text/html;charset=utf-8"},
  htm:{extension:"html",mimeType:"text/html;charset=utf-8"},
  css:{extension:"css",mimeType:"text/css;charset=utf-8"},
  js:{extension:"js",mimeType:"text/javascript;charset=utf-8"},
  javascript:{extension:"js",mimeType:"text/javascript;charset=utf-8"},
  mjs:{extension:"mjs",mimeType:"text/javascript;charset=utf-8"},
  ts:{extension:"ts",mimeType:"text/plain;charset=utf-8"},
  typescript:{extension:"ts",mimeType:"text/plain;charset=utf-8"},
  jsx:{extension:"jsx",mimeType:"text/javascript;charset=utf-8"},
  tsx:{extension:"tsx",mimeType:"text/plain;charset=utf-8"},
  py:{extension:"py",mimeType:"text/x-python;charset=utf-8"},
  python:{extension:"py",mimeType:"text/x-python;charset=utf-8"},
  rs:{extension:"rs",mimeType:"text/plain;charset=utf-8"},
  rust:{extension:"rs",mimeType:"text/plain;charset=utf-8"},
  sh:{extension:"sh",mimeType:"text/x-shellscript;charset=utf-8"},
  bash:{extension:"sh",mimeType:"text/x-shellscript;charset=utf-8"},
  shell:{extension:"sh",mimeType:"text/x-shellscript;charset=utf-8"},
  zsh:{extension:"zsh",mimeType:"text/x-shellscript;charset=utf-8"},
  json:{extension:"json",mimeType:"application/json;charset=utf-8"},
  yaml:{extension:"yaml",mimeType:"text/yaml;charset=utf-8"},
  yml:{extension:"yaml",mimeType:"text/yaml;charset=utf-8"},
  toml:{extension:"toml",mimeType:"text/plain;charset=utf-8"},
  md:{extension:"md",mimeType:"text/markdown;charset=utf-8"},
  markdown:{extension:"md",mimeType:"text/markdown;charset=utf-8"},
  sql:{extension:"sql",mimeType:"text/plain;charset=utf-8"},
  xml:{extension:"xml",mimeType:"application/xml;charset=utf-8"},
  svg:{extension:"svg",mimeType:"image/svg+xml;charset=utf-8"},
  c:{extension:"c",mimeType:"text/plain;charset=utf-8"},
  h:{extension:"h",mimeType:"text/plain;charset=utf-8"},
  cpp:{extension:"cpp",mimeType:"text/plain;charset=utf-8"},
  "c++":{extension:"cpp",mimeType:"text/plain;charset=utf-8"},
  java:{extension:"java",mimeType:"text/plain;charset=utf-8"},
  go:{extension:"go",mimeType:"text/plain;charset=utf-8"},
  php:{extension:"php",mimeType:"text/plain;charset=utf-8"},
  rb:{extension:"rb",mimeType:"text/plain;charset=utf-8"},
  ruby:{extension:"rb",mimeType:"text/plain;charset=utf-8"},
  swift:{extension:"swift",mimeType:"text/plain;charset=utf-8"},
  kt:{extension:"kt",mimeType:"text/plain;charset=utf-8"},
  kotlin:{extension:"kt",mimeType:"text/plain;charset=utf-8"},
  dart:{extension:"dart",mimeType:"text/plain;charset=utf-8"},
  lua:{extension:"lua",mimeType:"text/plain;charset=utf-8"},
  r:{extension:"r",mimeType:"text/plain;charset=utf-8"},
  txt:{extension:"txt",mimeType:"text/plain;charset=utf-8"},
  text:{extension:"txt",mimeType:"text/plain;charset=utf-8"}
});
export function sanitizeChatFilename(value,extension,index){
  let filename=String(value||"").trim().replace(/\\/g,"/").split("/").pop()||"";
  filename=filename.replace(/[\u0000-\u001f\u007f<>:"|?*]/g,"_").replace(/^\.+/,"").trim().slice(0,100);
  if(!filename)filename=index>0?"codigo-"+(index+1):"codigo";
  if(!/\.[a-z0-9]{1,12}$/i.test(filename))filename+="."+extension;
  return filename;
}
export function parseChatCodeInfo(info,index){
  const source=String(info||"").trim();
  const match=source.match(/^([^\s{]+)/);
  const language=match?match[1].toLowerCase():"";
  const format=CHAT_CODE_FORMATS[language]||{extension:"txt",mimeType:"text/plain;charset=utf-8"};
  const named=source.match(/(?:filename|file|title)\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s}]+))/i);
  const requested=named?(named[1]||named[2]||named[3]):"";
  return {
    language,
    filename:sanitizeChatFilename(requested,format.extension,index),
    mimeType:format.mimeType
  };
}
export function extractChatCodeArtifacts(markdown){
  const source=String(markdown||"");
  const files=[];
  let precedingText="",lastFenceEnd=0,totalCharacters=0;
  const fencePattern=/^ {0,3}(\x60{3,}|~{3,})([^\r\n]*)\r?\n([\s\S]*?)^ {0,3}\1[ \t]*$/gm;
  for(const match of source.matchAll(fencePattern)){
    precedingText+=source.slice(lastFenceEnd,match.index);
    lastFenceEnd=match.index+match[0].length;
    const info=String(match[2]||"").trim();
    const languageToken=info.match(/^([^\s{]+)/);
    const language=languageToken?languageToken[1].toLowerCase():"";
    if(!language||["math","latex","tex","formula"].includes(language)
      ||!Object.prototype.hasOwnProperty.call(CHAT_CODE_FORMATS,language))continue;
    if((language==="txt"||language==="text")&&!/(?:filename|file|title)\s*=/i.test(info))continue;
    const details=parseChatCodeInfo(info,files.length);
    const explicitFilename=/(?:filename|file|title)\s*=/i.test(info);
    if(!explicitFilename){
      const candidates=Array.from(precedingText.matchAll(/\b([a-zA-Z0-9][a-zA-Z0-9._-]*\.([a-z0-9]{1,12}))\b/gi));
      const extension=details.filename.split(".").pop().toLowerCase();
      const exact=candidates.slice().reverse().find(candidate=>candidate[2].toLowerCase()===extension);
      if(exact)details.filename=sanitizeChatFilename(exact[1],extension,files.length);
      else if(candidates.length){
        const base=candidates[candidates.length-1][1].replace(/\.[^.]+$/,"");
        details.filename=sanitizeChatFilename(base+"."+extension,extension,files.length);
      }else if(/\bcalculadora\b/i.test(precedingText)){
        details.filename="calculadora."+extension;
      }else if(language==="html"||language==="htm"){
        details.filename=files.length?"index-"+(files.length+1)+".html":"index.html";
      }else if(language==="python"||language==="py"){
        details.filename=files.length?"main-"+(files.length+1)+".py":"main.py";
      }else if(language==="javascript"||language==="js"){
        details.filename=files.length?"script-"+(files.length+1)+".js":"script.js";
      }
    }
    const content=String(match[3]||"").replace(/\r\n?/g,"\n");
    if(!content.trim())continue;
    if(files.some(file=>file.filename.toLowerCase()===details.filename.toLowerCase()&&file.content===content))continue;
    if(files.some(file=>file.filename.toLowerCase()===details.filename.toLowerCase())){
      const dot=details.filename.lastIndexOf(".");
      const base=dot>0?details.filename.slice(0,dot):details.filename;
      const extension=dot>0?details.filename.slice(dot):"";
      let suffix=2,candidate="";
      do{candidate=base+"-"+suffix+extension;suffix++;}while(files.some(file=>file.filename.toLowerCase()===candidate.toLowerCase()));
      details.filename=sanitizeChatFilename(candidate,extension.replace(/^\./,"")||"txt",files.length);
    }
    if(files.length>=12||totalCharacters+content.length>1200000)continue;
    files.push({filename:details.filename,language:details.language||details.filename.split(".").pop()||"text",content});
    totalCharacters+=content.length;
  }
  return files;
}
export function extractChatArtifactSummary(markdown){
  const source=String(markdown||"");
  const fencePattern=/^ {0,3}(\x60{3,}|~{3,})([^\r\n]*)\r?\n([\s\S]*?)^ {0,3}\1[ \t]*$/gm;
  return source.replace(fencePattern," ")
    .replace(/^\s{0,3}#{1,6}\s+/gm,"")
    .replace(/^\s*[-*+]\s+/gm,"")
    .replace(/[\*_]/g,"")
    .replace(/\x60/g,"")
    .replace(/\s+/g," ")
    .trim()
    .slice(0,900);
}

export function downloadChatCodeFile(content,filename,mimeType){
  const blob=new Blob([String(content??"")],{type:mimeType||"text/plain;charset=utf-8"});
  const url=URL.createObjectURL(blob);
  const link=document.createElement("a");
  link.href=url;
  link.download=filename;
  link.hidden=true;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1500);
}

function findGeneratedAsset(reference,files){
  const raw=String(reference||"").trim();
  if(!raw||/^(?:[a-z][a-z0-9+.-]*:|\/\/|\/|#)/i.test(raw))return null;
  let path=raw.split(/[?#]/,1)[0];
  try{path=decodeURIComponent(path);}catch{return null;}
  const basename=path.replace(/\\/g,"/").split("/").pop().toLowerCase();
  return files.find(file=>String(file.filename||"").toLowerCase()===basename)||null;
}
export function buildGeneratedPreviewDocument(file,files){
  const parsed=new DOMParser().parseFromString(String(file.content||""),"text/html");
  parsed.querySelectorAll("base,meta[http-equiv='refresh']").forEach(node=>node.remove());
  // Keep preview navigation inside its sandbox; fragment links remain usable.
  parsed.querySelectorAll("a[href]").forEach(link=>{
    const href=String(link.getAttribute("href")||"").trim();
    if(!href.startsWith("#"))link.removeAttribute("href");
  });
  // Resolve sibling assets generated in the same response, so multi-file web projects preview locally.
  parsed.querySelectorAll('link[rel~="stylesheet"][href]').forEach(link=>{
    const asset=findGeneratedAsset(link.getAttribute("href"),files);
    if(!asset||!/\.(?:css)$/i.test(asset.filename))return;
    const style=parsed.createElement("style");
    style.textContent=asset.content;
    link.replaceWith(style);
  });
  parsed.querySelectorAll("script[src]").forEach(script=>{
    const asset=findGeneratedAsset(script.getAttribute("src"),files);
    if(!asset||!/\.(?:js|mjs)$/i.test(asset.filename))return;
    const inline=parsed.createElement("script");
    if(script.type)inline.type=script.type;
    inline.textContent=asset.content;
    script.replaceWith(inline);
  });
  const policy=parsed.createElement("meta");
  policy.httpEquiv="Content-Security-Policy";
  policy.content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:; connect-src 'none'; form-action 'none'; object-src 'none'; frame-src 'none'; worker-src 'none'; manifest-src 'none'; base-uri 'none'; navigate-to 'none'";
  parsed.head.insertBefore(policy,parsed.head.firstChild);
  const referrer=parsed.createElement("meta");
  referrer.name="referrer";
  referrer.content="no-referrer";
  parsed.head.insertBefore(referrer,policy.nextSibling);
  return "<!doctype html>\n"+parsed.documentElement.outerHTML;
}
export function renderGeneratedFiles(target,files,summary){
  const intro=document.createElement("p");
  intro.className="chat-files-summary";
  intro.textContent=summary||"Arquivos prontos. Selecione um para abrir no ambiente à direita.";
  target.appendChild(intro);
  const group=document.createElement("div");
  group.className="chat-generated-files";
  files.forEach((file,index)=>{
    const details=parseChatCodeInfo(file.language,index);
    const filename=sanitizeChatFilename(file.filename,details.filename.split(".").pop(),index);
    const extension=filename.split(".").pop().toLowerCase();
    const language=String(file.language||extension||"text").toUpperCase();
    const lineCount=String(file.content||"").split(/\r\n|\r|\n/).length;
    const card=document.createElement("section");
    card.className="chat-generated-file";
    card.dataset.filename=filename;
    card.dataset.fileType=extension;
    const head=document.createElement("div");
    head.className="chat-generated-file-head";
    const meta=document.createElement("div");
    meta.className="chat-generated-file-meta";
    const icon=document.createElement("span");
    icon.className="chat-generated-file-icon";
    icon.textContent=extension.slice(0,4).toUpperCase()||"FILE";
    icon.setAttribute("aria-hidden","true");
    const nameBox=document.createElement("div");
    nameBox.className="chat-generated-file-namebox";
    const kicker=document.createElement("span");
    kicker.className="chat-generated-file-kicker";
    kicker.textContent=file.edit?.mode==="surgical"?"ARQUIVO ATUALIZADO":"ARQUIVO GERADO";
    const name=document.createElement("strong");
    name.className="chat-generated-file-name";
    name.textContent=filename;
    const languageMeta=document.createElement("span");
    languageMeta.className="chat-generated-file-language";
    const editCount=Number(file.edit?.operation_count)||0;
    languageMeta.textContent=language+" · "+file.content.length.toLocaleString("pt-BR")+" caracteres · "+lineCount.toLocaleString("pt-BR")+" linhas"+(editCount?" · "+editCount.toLocaleString("pt-BR")+" alteração(ões) pontual(is)":"");
    nameBox.append(kicker,name,languageMeta);
    meta.append(icon,nameBox);
    const actions=document.createElement("div");
    actions.className="chat-generated-file-actions";
    const open=document.createElement("button");
    open.className="chat-generated-file-select";
    open.type="button";
    const openIcon=document.createElement("span");
    openIcon.className="chat-code-action-icon";
    openIcon.setAttribute("aria-hidden","true");
    openIcon.innerHTML=lucideSvg("eye","chat-code-action-icon-svg");
    const openText=document.createElement("span");
    openText.textContent="Abrir à direita";
    open.append(openIcon,openText);
    open.title="Abrir este arquivo no ambiente de execução";
    open.setAttribute("aria-label","Abrir "+filename+" no ambiente de execução");
    open.addEventListener("click",()=>{
      window.dispatchEvent(new CustomEvent("ialocal:select-artifact",{detail:{file,files}}));
      card.scrollIntoView({block:"nearest",behavior:"smooth"});
    });
    const download=document.createElement("button");
    download.className="chat-code-download";
    download.type="button";
    const downloadIcon=document.createElement("span");
    downloadIcon.className="chat-code-action-icon";
    downloadIcon.setAttribute("aria-hidden","true");
    downloadIcon.innerHTML=lucideSvg("download","chat-code-action-icon-svg");
    const downloadText=document.createElement("span");
    downloadText.textContent="Baixar arquivo";
    download.append(downloadIcon,downloadText);
    download.title="Baixar "+filename;
    download.setAttribute("aria-label","Baixar "+filename);
    download.addEventListener("click",()=>{
      downloadChatCodeFile(file.content,filename,details.mimeType);
      downloadText.textContent="Arquivo baixado";
      download.disabled=true;
      setTimeout(()=>{downloadText.textContent="Baixar arquivo";download.disabled=false;},1500);
    });
    actions.append(open,download);
    head.append(meta,actions);
    card.appendChild(head);
    const source=document.createElement("details");
    source.className="chat-code-preview";
    const label=document.createElement("summary");
    label.textContent="Código-fonte";
    const sourceMeta=document.createElement("span");
    sourceMeta.className="chat-generated-file-source-meta";
    sourceMeta.textContent=lineCount.toLocaleString("pt-BR")+" linhas";
    label.appendChild(sourceMeta);
    const pre=document.createElement("pre");
    const code=document.createElement("code");
    code.className="language-"+String(file.language||"text").toLowerCase();
    code.textContent=file.content;
    pre.appendChild(code);
    source.append(label,pre);
    card.appendChild(source);
    group.appendChild(card);
  });
  target.appendChild(group);
}
export function buildJavaScriptPreviewDocument(source){
  const safeSource=String(source||"").replace(/<\/script/gi,"<\\/script");
  return '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data: blob:; connect-src \'none\'; object-src \'none\'; frame-src \'none\'; worker-src \'none\'; form-action \'none\'; base-uri \'none\'"><style>body{margin:0;padding:20px;background:#fff;color:#222;font:14px system-ui}#status{color:#666;font-size:12px}</style></head><body><div id="status">JavaScript em execução isolada</div><script>const send=(type,args)=>parent.postMessage({type:"ialocal-runtime-console",kind:type,text:args.map(x=>{try{return typeof x==="string"?x:JSON.stringify(x)}catch{return String(x)}}).join(" ")},"*");console.log=(...a)=>send("log",a);console.error=(...a)=>send("error",a);window.onerror=(m)=>send("error",[m]);</script><script>'+safeSource+'</script></body></html>';
}
function inferChatCodeDetails(code,pre,index){
  const explicitInfo=code.getAttribute("data-chat-code-info")||"";
  const languageClass=Array.from(code.classList).find(name=>name.startsWith("language-"))||"";
  const language=languageClass.replace(/^language-/,"");
  const info=explicitInfo||language;
  const details=parseChatCodeInfo(info,index);
  const filenameIsExplicit=/(?:filename|file|title)\s*=/i.test(explicitInfo);
  if(filenameIsExplicit)return details;

  const context=[];
  for(let node=pre.previousElementSibling;node;node=node.previousElementSibling){
    if(node.matches("p,h1,h2,h3,h4,h5,h6,li"))context.unshift(node.textContent||"");
  }
  const before=context.join("\n");
  const candidates=Array.from(before.matchAll(/\b([a-zA-Z0-9][a-zA-Z0-9._-]*\.([a-z0-9]{1,10}))\b/gi));
  const exact=candidates.slice().reverse().find(match=>match[2].toLowerCase()===details.filename.split(".").pop().toLowerCase());
  if(exact){
    details.filename=sanitizeChatFilename(exact[1],details.filename.split(".").pop(),index);
    return details;
  }
  const other=candidates.slice().reverse()[0];
  if(other){
    const base=other[1].replace(/\.[^.]+$/,"");
    details.filename=sanitizeChatFilename(base+"."+details.filename.split(".").pop(),details.filename.split(".").pop(),index);
    return details;
  }
  if(/\bcalculadora\b/i.test(before))details.filename="calculadora."+details.filename.split(".").pop();
  else if(details.language==="html")details.filename="index.html";
  else if(details.language==="python")details.filename="main.py";
  else if(details.language==="javascript"||details.language==="js")details.filename="script.js";
  return details;
}
const CHAT_NON_FILE_CODE_LANGUAGES=new Set(["math","latex","tex","formula"]);
function chatCodeLanguage(code){
  const info=code.getAttribute("data-chat-code-info")||"";
  const languageClass=Array.from(code.classList).find(name=>name.startsWith("language-"))||"";
  return (info.split(/\s+/)[0]||languageClass.replace(/^language-/,"")).toLowerCase();
}
export function attachChatCodeDownloads(target){
  // Treat each supported fenced block as a file so HTML can be previewed
  // with sibling CSS/JS blocks from the same assistant response.
  const artifacts=Array.from(target.querySelectorAll("pre > code"))
    .filter(code=>{
      const pre=code.parentElement;
      return pre?.parentNode&&!pre.closest(".chat-code-artifact")
        &&!CHAT_NON_FILE_CODE_LANGUAGES.has(chatCodeLanguage(code));
    })
    .map((code,index)=>{
      const pre=code.parentElement;
      const details=inferChatCodeDetails(code,pre,index);
      const extension=details.filename.split(".").pop().toLowerCase();
      return {
        code,pre,details,extension,
        file:{
          filename:details.filename,
          language:details.language||extension,
          content:code.textContent
        }
      };
    });
  const responseFiles=artifacts.map(item=>item.file);
  artifacts.forEach(({code,pre,details,extension,file})=>{
    const parent=pre.parentNode;
    if(!parent)return;
    const wrapper=document.createElement("div");
    wrapper.className="chat-code-artifact";
    const toolbar=document.createElement("div");
    toolbar.className="chat-code-toolbar";
    const fileMeta=document.createElement("div");
    fileMeta.className="chat-code-file-meta";
    const fileKind=document.createElement("span");
    fileKind.className="chat-code-file-kind";
    fileKind.textContent=extension.slice(0,4).toUpperCase()||"FILE";
    fileKind.setAttribute("aria-hidden","true");
    const fileDetails=document.createElement("div");
    fileDetails.className="chat-code-file-details";
    const fileLabel=document.createElement("strong");
    fileLabel.className="chat-code-filename";
    fileLabel.textContent=details.filename;
    fileLabel.title=details.filename;
    const lineCount=String(code.textContent||"").split(/\r\n|\r|\n/).length;
    const languageLabel=String(details.language||extension||"text").toUpperCase();
    const fileLanguage=document.createElement("span");
    fileLanguage.className="chat-code-file-language";
    fileLanguage.textContent=languageLabel+" · "+lineCount.toLocaleString("pt-BR")+" linhas";
    fileDetails.append(fileLabel,fileLanguage);
    fileMeta.append(fileKind,fileDetails);
    const actions=document.createElement("div");
    actions.className="chat-code-actions";
    if(["html","htm"].includes(extension)){
      const previewButton=document.createElement("button");
      previewButton.className="chat-generated-file-select chat-code-action chat-code-action-preview";
      previewButton.type="button";
      previewButton.title="Abrir "+details.filename+" no preview local";
      previewButton.setAttribute("aria-label","Visualizar "+details.filename+" no ambiente local");
      const previewIcon=document.createElement("span");
      previewIcon.className="chat-code-action-icon";
      previewIcon.setAttribute("aria-hidden","true");
      previewIcon.innerHTML=lucideSvg("eye","chat-code-action-icon-svg");
      const previewText=document.createElement("span");
      previewText.textContent="Visualizar";
      previewButton.append(previewIcon,previewText);
      previewButton.addEventListener("click",()=>{
        window.dispatchEvent(new CustomEvent("ialocal:select-artifact",{
          detail:{file,files:responseFiles}
        }));
        const runtimeDock=document.getElementById("chatRuntimeDock");
        if(runtimeDock&&window.matchMedia("(max-width: 850px)").matches){
          runtimeDock.scrollIntoView({block:"nearest",behavior:"smooth"});
        }
      });
      actions.appendChild(previewButton);
    }
    const button=document.createElement("button");
    button.className="chat-code-download chat-code-action chat-code-action-download";
    button.type="button";
    button.title="Baixar "+details.filename;
    button.setAttribute("aria-label","Baixar "+details.filename);
    const downloadIcon=document.createElement("span");
    downloadIcon.className="chat-code-action-icon";
    downloadIcon.setAttribute("aria-hidden","true");
    downloadIcon.innerHTML=lucideSvg("download","chat-code-action-icon-svg");
    const downloadText=document.createElement("span");
    downloadText.textContent="Baixar arquivo";
    button.append(downloadIcon,downloadText);
    button.addEventListener("click",()=>{
      downloadChatCodeFile(code.textContent,details.filename,details.mimeType);
      downloadText.textContent="Download iniciado";
      button.disabled=true;
      setTimeout(()=>{downloadText.textContent="Baixar arquivo";button.disabled=false;},1400);
    });
    actions.appendChild(button);
    toolbar.append(fileMeta,actions);
    const preview=document.createElement("details");
    preview.className="chat-code-preview";
    const previewLabel=document.createElement("summary");
    previewLabel.textContent="Mostrar código";
    // Insert the wrapper beside <pre> before moving <pre> inside the preview.
    // Moving it first would make preview the parent and create an ancestor cycle.
    parent.insertBefore(wrapper,pre);
    preview.append(previewLabel,pre);
    wrapper.append(toolbar,preview);
  });
}
