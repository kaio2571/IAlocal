// Página Biblioteca: busca, prévia e exclusão.
import {$} from "../core/dom.js";
import {
  clearGeneratedLibrary,
  deleteGeneratedLibraryFile,
  listGeneratedLibraryFiles,
  migrateChatFilesToLibrary,
  subscribeGeneratedLibraryChanges
} from "./generated-library.js";
import {downloadChatCodeFile, parseChatCodeInfo} from "../chat/code-artifacts.js";

export function setupLibrary(){
  const list=$("generatedLibraryList"),search=$("generatedLibrarySearch"),filter=$("generatedLibraryFilter");
  const sort=$("generatedLibrarySort"),count=$("generatedLibraryCount"),notice=$("generatedLibraryNotice");
  const bytesValue=$("generatedLibraryBytes"),clear=$("generatedLibraryClear");
  if(!list)return;
  let files=[];
  const collator=new Intl.Collator("pt-BR",{numeric:true,sensitivity:"base"});
  const fileName=file=>String(file.filename||"arquivo");
  const extensionOf=file=>{
    const match=fileName(file).match(/\.([^.]+)$/);
    return match?match[1].toLowerCase():"txt";
  };
  const contentOf=file=>String(file.content??"");
  const fileBytes=file=>new TextEncoder().encode(contentOf(file)).byteLength;
  const dateValue=file=>{
    const value=new Date(file.createdAt).getTime();
    return Number.isFinite(value)?value:0;
  };
  const formatSize=bytes=>{
    const value=Math.max(0,Number(bytes)||0);
    if(value<1024)return value+" B";
    const units=["KiB","MiB","GiB","TiB"];
    let size=value/1024,index=0;
    while(size>=1024&&index<units.length-1){size/=1024;index++;}
    return size.toLocaleString("pt-BR",{maximumFractionDigits:1})+" "+units[index];
  };
  function setNotice(message,kind=""){
    if(!notice)return;
    notice.textContent=message||"";
    notice.className="page-status"+(kind?" "+kind:"");
    notice.hidden=!message;
  }
  function appendDetailRow(container,label,value){
    if(!value)return;
    const row=document.createElement("div");
    row.className="library-detail-item";
    const term=document.createElement("dt");
    term.textContent=label;
    const description=document.createElement("dd");
    description.textContent=String(value);
    row.append(term,description);
    container.appendChild(row);
  }

  const HTML_PREVIEW_MAX_BYTES=256*1024;
  const HTML_PREVIEW_ASSET_MAX_BYTES=256*1024;
  const HTML_PREVIEW_VIEWPORT_WIDTH=1600;
  const HTML_PREVIEW_VIEWPORT_HEIGHT=900;
  function sanitizePreviewCss(value){
    return String(value||"")
      .replace(/@import\b[^;]*;?/gi,"")
      .replace(/(?:-webkit-)?image-set\([^)]*\)/gi,"none")
      .replace(/url\(\s*[^)]*\)/gi,"none");
  }
  function previewAttribute(attributes,name){
    const match=String(attributes||"").match(new RegExp("(?:^|\\s)"+name+"\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)'|([^\\s>]+))","i"));
    return match?String(match[1]??match[2]??match[3]??"").trim():"";
  }
  function buildPreviewAssetMap(file,libraryFiles){
    const assets=new Map();
    if(!file?.conversationId)return assets;
    for(const candidate of libraryFiles||[]){
      if(!candidate||candidate.id===file.id||candidate.conversationId!==file.conversationId)continue;
      const filename=String(candidate.filename||"").replace(/\\/g,"/").split("/").pop();
      const extension=filename.match(/\.([^.]+)$/)?.[1]?.toLowerCase()||"";
      if(!filename||!["css","js","mjs"].includes(extension))continue;
      const size=new TextEncoder().encode(contentOf(candidate)).byteLength;
      if(!size||size>HTML_PREVIEW_ASSET_MAX_BYTES)continue;
      const key=filename.toLocaleLowerCase("en-US");
      if(!assets.has(key))assets.set(key,candidate);
    }
    return assets;
  }
  function resolvePreviewAsset(reference,assets,allowedExtensions){
    const raw=String(reference||"").trim();
    if(!raw||/^(?:[a-z][a-z0-9+.-]*:|\\\\|\/\/)/i.test(raw))return null;
    let decoded=raw;
    try{decoded=decodeURIComponent(raw);}catch{return null;}
    const path=decoded.split(/[?#]/,1)[0].replace(/\\/g,"/");
    const filename=path.split("/").pop();
    if(!filename||filename==="."||filename==="..")return null;
    const asset=assets?.get(filename.toLocaleLowerCase("en-US"));
    if(!asset)return null;
    const extension=String(asset.filename||"").split(".").pop().toLowerCase();
    return allowedExtensions.includes(extension)?asset:null;
  }
  function safePreviewScriptType(attributes){
    const type=previewAttribute(attributes,"type");
    return type&&/^[a-z0-9.+/-]+$/i.test(type)?' type="'+type+'"':"";
  }
  function inlineLocalPreviewAssets(source,assets){
    let remaining=HTML_PREVIEW_ASSET_MAX_BYTES;
    let prepared=String(source||"").replace(/<link\b([^>]*)>/gi,(_tag,attributes)=>{
      const rel=previewAttribute(attributes,"rel").toLowerCase().split(/\s+/);
      if(!rel.includes("stylesheet"))return "";
      const asset=resolvePreviewAsset(previewAttribute(attributes,"href"),assets,["css"]);
      if(!asset)return "";
      const css=contentOf(asset);
      const size=new TextEncoder().encode(css).byteLength;
      if(size>remaining)return "";
      remaining-=size;
      return "<style>"+sanitizePreviewCss(css).replace(/<\/style/gi,"<\\/style")+"</style>";
    });
    prepared=prepared.replace(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi,(_tag,attributes,inlineCode)=>{
      const src=previewAttribute(attributes,"src");
      if(!src)return "<script"+safePreviewScriptType(attributes)+">"+String(inlineCode||"").replace(/<\/script/gi,"<\\/script")+"</script>";
      const asset=resolvePreviewAsset(src,assets,["js"]);
      if(!asset)return "";
      const script=contentOf(asset);
      const size=new TextEncoder().encode(script).byteLength;
      if(size>remaining)return "";
      remaining-=size;
      return '<script type="application/x-ialocal-preview-script">'+script.replace(/<\/script/gi,"<\\/script")+"</script>";
    });
    return prepared;
  }
  function sanitizeHtmlPreviewSource(source,{interactive=false}={}){
    const activeElementPattern=interactive
      ?/<(iframe|frame|fencedframe|portal|object|embed)\b[^>]*>[\s\S]*?<\/\1\s*>/gi
      :/<(script|iframe|frame|fencedframe|portal|object|embed)\b[^>]*>[\s\S]*?<\/\1\s*>/gi;
    const activeTagPattern=interactive
      ?/<(?:iframe|frame|fencedframe|portal|object|embed|link|base)\b[^>]*\/?>/gi
      :/<(?:script|iframe|frame|fencedframe|portal|object|embed|link|base)\b[^>]*\/?>/gi;
    let safe=String(source||"")
      .replace(activeElementPattern,"")
      .replace(activeTagPattern,"")
      .replace(/<meta\b(?=[^>]*\bhttp-equiv\s*=\s*(?:"refresh"|'refresh'|refresh\b))[^>]*>/gi,"")
      .replace(/<meta\b(?=[^>]*\bhttp-equiv\s*=\s*(?:"content-security-policy"|'content-security-policy'|content-security-policy\b))[^>]*>/gi,"")
      .replace(/<meta\b(?=[^>]*\bname\s*=\s*(?:"viewport"|'viewport'|viewport\b))[^>]*>/gi,"");
    if(!interactive)safe=safe.replace(/\s+on[a-z][\w:-]*\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi,"");
    const scriptBlocks=[];
    if(interactive){
      safe=safe.replace(/<script\b[^>]*>[\s\S]*?<\/script\s*>/gi,block=>{
        const token="__IALOCAL_PREVIEW_SCRIPT_BLOCK_"+scriptBlocks.length+"__";
        scriptBlocks.push(block);
        return token;
      });
    }
    safe=safe
      .replace(/(<style\b[^>]*>)([\s\S]*?)(<\/style\s*>)/gi,(_match,open,css,close)=>open+sanitizePreviewCss(css)+close)
      .replace(/\sstyle\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/gi,(_match,doubleQuoted,singleQuoted,unquoted)=>' style="'+sanitizePreviewCss(doubleQuoted??singleQuoted??unquoted??"")+'"')
      .replace(/\s+(src|srcset|href|xlink:href|poster|data|action|formaction|background|cite|longdesc|manifest|ping|imagesrcset|imagesizes)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/gi,(attribute,name,doubleQuoted,singleQuoted,unquoted)=>{
        const value=String(doubleQuoted??singleQuoted??unquoted??"").trim();
        return name.toLowerCase()==="src"&&/^data:image\/(?:png|jpeg|gif|webp);base64,/i.test(value)?attribute:"";
      });
    if(interactive&&scriptBlocks.length){
      safe=safe.replace(/__IALOCAL_PREVIEW_SCRIPT_BLOCK_(\d+)__/g,(_match,index)=>scriptBlocks[Number(index)]||"");
    }
    return safe;
  }
  function previewBackgroundCoverBootstrap(){
    return "(()=>{const runBundledScripts=()=>{const placeholders=[...document.querySelectorAll('script[type=\"application/x-ialocal-preview-script\"]')];for(const placeholder of placeholders){const executable=document.createElement('script');executable.textContent=placeholder.textContent;if(document.body)document.body.dataset.previewBundleSource=placeholder.textContent;try{placeholder.replaceWith(executable);}catch(error){if(document.body){document.body.dataset.previewBundleError=String(error);document.body.dataset.previewBundleSource=placeholder.textContent;}}}};const apply=()=>{const root=document.documentElement,body=document.body;if(!root||!body)return;const nodes=[body,...body.querySelectorAll('*')].slice(0,1200);let winner=null,bestArea=0;const white=value=>{const normalized=String(value||'').replace(/\\s+/g,'').toLowerCase();return !normalized||normalized==='transparent'||normalized==='rgba(0,0,0,0)'||normalized==='rgb(255,255,255)'||normalized==='rgba(255,255,255,1)';};for(const node of nodes){if(!(node instanceof Element))continue;const style=getComputedStyle(node),image=style.backgroundImage,color=style.backgroundColor;if(image==='none'&&white(color))continue;const rect=node.getBoundingClientRect(),width=Math.max(0,Math.min(rect.right,innerWidth)-Math.max(0,rect.left)),height=Math.max(0,Math.min(rect.bottom,innerHeight)-Math.max(0,rect.top)),area=width*height;if(area<innerWidth*innerHeight*.3||area<=bestArea)continue;bestArea=area;winner={node,image,color};}if(!winner)return;if(winner.node!==body&&bestArea<innerWidth*innerHeight*.98){winner.node.style.setProperty('position','fixed','important');winner.node.style.setProperty('inset','0','important');winner.node.style.setProperty('width','100vw','important');winner.node.style.setProperty('height','100vh','important');winner.node.style.setProperty('min-width','100vw','important');winner.node.style.setProperty('min-height','100vh','important');winner.node.style.setProperty('max-width','none','important');winner.node.style.setProperty('max-height','none','important');winner.node.style.setProperty('margin','0','important');winner.node.style.setProperty('box-sizing','border-box','important');winner.node.style.setProperty('background-size','cover','important');winner.node.style.setProperty('background-position','center center','important');winner.node.style.setProperty('background-repeat','no-repeat','important');}root.style.setProperty('background-image',winner.image,'important');root.style.setProperty('background-color',winner.color,'important');root.style.setProperty('background-size','cover','important');root.style.setProperty('background-position','center center','important');root.style.setProperty('background-repeat','no-repeat','important');root.style.setProperty('background-attachment','fixed','important');if(winner.node!==body){const bodyStyle=getComputedStyle(body);if(white(bodyStyle.backgroundColor))body.style.setProperty('background-color','transparent','important');if(bodyStyle.backgroundImage==='none')body.style.setProperty('background-image','none','important');}};runBundledScripts();apply();document.addEventListener('keydown',event=>{if(event.key!=='Escape'||event.defaultPrevented)return;event.preventDefault();window.parent.postMessage({type:'ialocal-preview-close'},'*');});const schedule=()=>requestAnimationFrame(()=>requestAnimationFrame(apply));if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',schedule,{once:true});else schedule();})();";
  }
  function buildHtmlPreviewDocument(source,{interactive=false,assets=new Map()}={}){
    const policy=interactive
      ?"default-src 'none'; script-src 'unsafe-inline'; script-src-attr 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'; media-src 'none'; object-src 'none'; frame-src 'none'; child-src 'none'; worker-src 'none'; manifest-src 'none'; form-action 'none'; base-uri 'none'; navigate-to 'none'"
      :"default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'; media-src 'none'; object-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'";
    const pointerPolicy=interactive?"auto":"none";
    const selectionPolicy=interactive?"auto":"none";
    const runtimeHead='<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'+policy+'"><meta name="viewport" content="width=1600,initial-scale=1"><style>html{position:relative!important;box-sizing:border-box!important;width:1600px!important;height:900px!important;min-width:1600px!important;min-height:900px!important;margin:0!important;overflow:hidden!important}body{position:fixed!important;inset:0!important;box-sizing:border-box!important;width:100vw!important;height:100vh!important;min-width:100vw!important;min-height:100vh!important;margin:0!important;overflow:hidden!important;pointer-events:'+pointerPolicy+'!important;user-select:'+selectionPolicy+'!important;background-attachment:fixed!important;background-position:center center!important;background-size:cover!important;background-repeat:no-repeat!important}</style>';
    const prepared=inlineLocalPreviewAssets(source,assets);
    const safeSource=sanitizeHtmlPreviewSource(prepared,{interactive});
    const headMatch=/<head\b[^>]*>/i.exec(safeSource);
    let documentSource;
    if(headMatch){
      const position=headMatch.index+headMatch[0].length;
      documentSource=safeSource.slice(0,position)+runtimeHead+safeSource.slice(position);
    }else{
      const htmlMatch=/<html\b[^>]*>/i.exec(safeSource);
      if(htmlMatch){
        const position=htmlMatch.index+htmlMatch[0].length;
        documentSource=safeSource.slice(0,position)+"<head>"+runtimeHead+"</head>"+safeSource.slice(position);
      }else{
        documentSource='<!doctype html><html lang="pt-BR"><head>'+runtimeHead+'</head><body>'+safeSource+'</body></html>';
      }
    }
    if(interactive){
      const bootstrap="<script>"+previewBackgroundCoverBootstrap()+"</script>";
      const bodyClose=documentSource.toLowerCase().lastIndexOf("</body>");
      if(bodyClose>=0)documentSource=documentSource.slice(0,bodyClose)+bootstrap+documentSource.slice(bodyClose);
      else documentSource+=bootstrap;
    }
    return documentSource;
  }
  function readHtmlPreviewSource(file){
    const bytes=new TextEncoder().encode(contentOf(file));
    return {
      source:new TextDecoder().decode(bytes.subarray(0,HTML_PREVIEW_MAX_BYTES)),
      truncated:bytes.byteLength>HTML_PREVIEW_MAX_BYTES
    };
  }
  function createHtmlPreviewFrame(source,filename,className,loading="lazy",options={}){
    const interactive=!!options.interactive;
    const frame=document.createElement("iframe");
    frame.className=className;
    frame.width=String(HTML_PREVIEW_VIEWPORT_WIDTH);
    frame.height=String(HTML_PREVIEW_VIEWPORT_HEIGHT);
    frame.setAttribute("sandbox",interactive?"allow-scripts":"");
    frame.setAttribute("referrerpolicy","no-referrer");
    frame.setAttribute("loading",loading);
    frame.setAttribute("title","Prévia desktop 1600 por 900 de "+filename);
    frame.tabIndex=interactive?0:-1;
    frame.srcdoc=buildHtmlPreviewDocument(source,{interactive,assets:options.assets||new Map()});
    return frame;
  }
  function openHtmlPreviewFullscreen(filename,trigger,source,assets){
    if(document.querySelector(".library-preview-dialog"))return;
    const dialog=document.createElement("dialog");
    dialog.className="library-preview-dialog";
    dialog.setAttribute("aria-labelledby","libraryPreviewDialogTitle");

    const header=document.createElement("header");
    header.className="library-preview-dialog-header";
    const heading=document.createElement("div");
    heading.className="library-preview-dialog-heading";
    const title=document.createElement("h2");
    title.id="libraryPreviewDialogTitle";
    title.textContent=filename;
    const subtitle=document.createElement("span");
    subtitle.textContent="Prévia interativa · JavaScript local isolado · sem rede externa";
    heading.append(title,subtitle);

    const close=document.createElement("button");
    close.type="button";
    close.className="library-preview-dialog-close";
    close.setAttribute("aria-label","Fechar prévia");
    close.textContent="Fechar";
    close.addEventListener("click",()=>dialog.close());
    header.append(heading,close);

    const stage=document.createElement("div");
    stage.className="library-preview-dialog-stage";
    stage.setAttribute("aria-label","Visualização ampliada do arquivo");
    const canvas=document.createElement("div");
    canvas.className="library-preview-dialog-canvas";
    const frame=createHtmlPreviewFrame(source,filename,"library-preview-dialog-frame","eager",{interactive:true,assets});
    const handlePreviewMessage=event=>{
      if(event.source!==frame.contentWindow||event.data?.type!=="ialocal-preview-close")return;
      dialog.close();
    };
    window.addEventListener("message",handlePreviewMessage);
    canvas.appendChild(frame);
    stage.appendChild(canvas);
    dialog.append(header,stage);

    dialog.addEventListener("click",event=>{
      if(event.target===dialog)dialog.close();
    });
    dialog.addEventListener("close",()=>{
      window.removeEventListener("message",handlePreviewMessage);
      dialog.remove();
      if(trigger?.isConnected)trigger.focus({preventScroll:true});
    },{once:true});

    document.body.appendChild(dialog);
    dialog.showModal();
    close.focus({preventScroll:true});
  }
  function createHtmlFilePreview(file,filename,libraryFiles){
    const {source,truncated}=readHtmlPreviewSource(file);
    const assets=buildPreviewAssetMap(file,libraryFiles);
    const preview=document.createElement("section");
    preview.className="library-file-preview";
    preview.setAttribute("role","button");
    preview.tabIndex=0;
    preview.setAttribute("aria-haspopup","dialog");
    preview.setAttribute("aria-label","Ampliar prévia de "+filename+" em tela cheia");
    const heading=document.createElement("div");
    heading.className="library-file-preview-heading";
    const label=document.createElement("strong");
    label.textContent="Prévia HTML";
    const note=document.createElement("span");
    note.textContent=truncated
      ?"Miniatura limitada a 256 KiB · clique para JS local"
      :"Prévia estática · clique para executar JS local isolado";
    heading.append(label,note);
    const viewport=document.createElement("div");
    viewport.className="library-file-preview-viewport";
    const canvas=document.createElement("div");
    canvas.className="library-file-preview-canvas";
    const frame=createHtmlPreviewFrame(source,filename,"library-file-preview-frame","lazy",{assets});
    canvas.appendChild(frame);
    viewport.appendChild(canvas);
    preview.append(heading,viewport);
    const open=()=>openHtmlPreviewFullscreen(filename,preview,source,assets);
    preview.addEventListener("click",open);
    preview.addEventListener("keydown",event=>{
      if(event.key!=="Enter"&&event.key!==" ")return;
      event.preventDefault();
      open();
    });
    return preview;
  }
  function render(){
    const query=String(search?.value||"").trim().toLocaleLowerCase("pt-BR");
    const type=filter?.value||"all";
    const sortBy=sort?.value||"newest";
    const visible=files.filter(file=>{
      const extension=extensionOf(file);
      const searchable=[fileName(file),file.conversationTitle,file.model,file.language,extension]
        .filter(Boolean).join(" ").toLocaleLowerCase("pt-BR");
      return (type==="all"||extension===type)&&searchable.includes(query);
    });
    const totalBytes=files.reduce((sum,file)=>sum+fileBytes(file),0);
    visible.sort((a,b)=>{
      if(sortBy==="oldest")return dateValue(a)-dateValue(b);
      if(sortBy==="name")return collator.compare(fileName(a),fileName(b));
      if(sortBy==="largest")return fileBytes(b)-fileBytes(a);
      return dateValue(b)-dateValue(a);
    });
    const filtered=!!query||type!=="all";
    const totalLabel=files.length===1?"arquivo":"arquivos";
    count.textContent=files.length===0?"0 arquivos":filtered
      ?visible.length+" de "+files.length+" "+totalLabel
      :files.length+" "+totalLabel;
    if(bytesValue)bytesValue.textContent=formatSize(totalBytes)+" no acervo";
    if(clear)clear.disabled=files.length===0;
    list.replaceChildren();
    if(!visible.length){
      const empty=document.createElement("div");
      empty.className="empty-state library-empty-state";
      const title=document.createElement("strong");
      title.textContent=files.length?"Nenhum arquivo encontrado":"Sua biblioteca está vazia";
      const description=document.createElement("p");
      description.textContent=files.length
        ?"Ajuste a pesquisa ou o formato selecionado para encontrar seus arquivos."
        :"Os arquivos gerados nas conversas aparecerão aqui automaticamente.";
      empty.append(title,description);
      list.appendChild(empty);
      return;
    }
    visible.forEach(file=>{
      const filename=fileName(file);
      const extension=extensionOf(file);
      const size=fileBytes(file);
      const date=dateValue(file);
      const row=document.createElement("article");
      row.className="library-file-row";
      row.dataset.extension=extension;

      const main=document.createElement("div");
      main.className="library-file-main";
      const kind=document.createElement("span");
      kind.className="library-file-kind";
      kind.textContent=extension.toUpperCase();
      kind.setAttribute("aria-hidden","true");
      const info=document.createElement("div");
      info.className="library-file-info";
      const name=document.createElement("strong");
      name.className="library-file-name";
      name.textContent=filename;
      name.title=filename;
      const meta=document.createElement("p");
      meta.className="library-file-subtitle";
      const metaParts=[extension.toUpperCase(),formatSize(size)];
      if(date)metaParts.push(new Date(date).toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"}));
      meta.textContent=metaParts.join(" · ");
      info.append(name,meta);
      main.append(kind,info);

      const actions=document.createElement("div");
      actions.className="library-file-actions";
      const download=document.createElement("button");
      download.type="button";
      download.className="library-action library-action-download";
      download.textContent="Baixar";
      download.addEventListener("click",()=>{
        downloadChatCodeFile(contentOf(file),filename,parseChatCodeInfo(file.language,0).mimeType);
        download.textContent="Baixado";
        download.disabled=true;
        window.setTimeout(()=>{download.textContent="Baixar";download.disabled=false;},1400);
      });
      const remove=document.createElement("button");
      remove.type="button";
      remove.className="library-action library-action-delete";
      remove.textContent="Excluir";
      remove.addEventListener("click",async()=>{
        if(!window.confirm("Excluir "+filename+" da biblioteca local?"))return;
        remove.disabled=true;
        try{
          await deleteGeneratedLibraryFile(file.id);
          files=files.filter(item=>item.id!==file.id);
          render();
          setNotice("Arquivo removido da biblioteca.");
        }catch(error){
          remove.disabled=false;
          setNotice(error.message||"Não foi possível excluir o arquivo.","error");
        }
      });
      actions.append(download,remove);

      const details=document.createElement("details");
      details.className="library-file-details";
      const summary=document.createElement("summary");
      summary.textContent="Mostrar detalhes";
      const detailBody=document.createElement("div");
      detailBody.className="library-file-detail-body";
      const definition=document.createElement("dl");
      definition.className="library-file-metadata";
      appendDetailRow(definition,"Conversa",file.conversationTitle);
      appendDetailRow(definition,"Modelo",file.model);
      appendDetailRow(definition,"Criado em",date?new Date(date).toLocaleString("pt-BR"):"");
      const contentHeading=document.createElement("p");
      contentHeading.className="library-content-heading";
      contentHeading.textContent="Conteúdo do arquivo";
      const pre=document.createElement("pre");
      pre.className="library-file-content";
      const code=document.createElement("code");
      code.textContent=contentOf(file);
      pre.appendChild(code);
      if(definition.childElementCount)detailBody.appendChild(definition);
      detailBody.append(contentHeading,pre);
      details.append(summary,detailBody);
      row.append(main,actions,details);
      if(extension==="html"||extension==="htm")row.appendChild(createHtmlFilePreview(file,filename,files));
      list.appendChild(row);
    });
  }
  let libraryRefreshTimer=null;
  async function refreshLibraryView(){
    try{
      files=await listGeneratedLibraryFiles();
      render();
    }catch(error){
      setNotice(error.message||"Não foi possível atualizar a Biblioteca local.","error");
    }
  }
  const unsubscribeLibraryChanges=subscribeGeneratedLibraryChanges(()=>{
    if(libraryRefreshTimer!==null)window.clearTimeout(libraryRefreshTimer);
    libraryRefreshTimer=window.setTimeout(()=>{
      libraryRefreshTimer=null;
      void refreshLibraryView();
    },90);
  });
  window.addEventListener("pagehide",()=>{
    unsubscribeLibraryChanges();
    if(libraryRefreshTimer!==null)window.clearTimeout(libraryRefreshTimer);
  },{once:true});
  async function load(){
    setNotice("Carregando arquivos da biblioteca…");
    try{
      await migrateChatFilesToLibrary();
      files=await listGeneratedLibraryFiles();
      render();
      setNotice("");
    }catch(error){
      setNotice(error.message||"Não foi possível abrir a biblioteca local.","error");
      const empty=document.createElement("div");
      empty.className="empty-state library-empty-state";
      empty.textContent="Não foi possível carregar os arquivos. Verifique o armazenamento do navegador e tente novamente.";
      list.replaceChildren(empty);
    }
  }
  search?.addEventListener("input",render);
  filter?.addEventListener("change",render);
  sort?.addEventListener("change",render);
  clear?.addEventListener("click",async()=>{
    if(!files.length||!window.confirm("Excluir todos os arquivos da biblioteca local? Essa ação não remove os arquivos dos históricos do chat."))return;
    clear.disabled=true;
    try{
      await clearGeneratedLibrary();
      files=[];
      render();
      setNotice("Biblioteca esvaziada.");
    }catch(error){
      setNotice(error.message||"Falha ao limpar a biblioteca.","error");
    }finally{
      clear.disabled=files.length===0;
    }
  });
  load();
}
