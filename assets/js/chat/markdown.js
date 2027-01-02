// Markdown, matemática e conteúdo das mensagens.
import {esc} from "../core/dom.js";
import {attachChatCodeDownloads, parseChatCodeInfo} from "./code-artifacts.js";

// Chat response renderer: Markdown + syntax highlighting + TeX/LaTeX.
// Raw HTML and remote Markdown images are disabled; KaTeX runs with trust:false.
export function createChatMarkdownRenderer(){
  if(typeof window.markdownit!=="function")return null;
  const parser=window.markdownit({
    html:false,
    breaks:true,
    linkify:true,
    typographer:false,
    highlight:(code,language)=>{
      const name=String(language||"").trim().split(/\s+/)[0].toLowerCase();
      if(name&&window.hljs&&window.hljs.getLanguage(name)){
        try{return window.hljs.highlight(code,{language:name,ignoreIllegals:true}).value;}catch{}
      }
      return esc(code);
    }
  });
  parser.disable(["image"]);
  parser.renderer.rules.fence=function(tokens,index,options){
    const token=tokens[index];
    const details=parseChatCodeInfo(token.info,index);
    const languageClass=details.language?' class="language-'+esc(details.language)+'"':"";
    const highlighted=options.highlight?options.highlight(token.content,details.language,token.info):"";
    const codeHtml=highlighted||esc(token.content);
    return '<pre><code data-chat-code="true" data-chat-code-info="'+esc(token.info)+'"'+languageClass+'>'+codeHtml+'</code></pre>\n';
  };
  const defaultLinkOpen=parser.renderer.rules.link_open||
    function(tokens,index,options,env,self){return self.renderToken(tokens,index,options);};
  parser.renderer.rules.link_open=function(tokens,index,options,env,self){
    tokens[index].attrSet("target","_blank");
    tokens[index].attrSet("rel","noopener noreferrer");
    return defaultLinkOpen(tokens,index,options,env,self);
  };
  return parser;
}
function isChatMathExpression(expression){
  const value=String(expression||"").trim();
  if(!value||value.length>1600)return false;
  if(/[.!?]\s+[A-ZÁÉÍÓÚÃÕÇ]/u.test(value))return false;
  return /\\[A-Za-z]+/.test(value)||
    /[_^=<>≤≥≠≈±×÷∑∫√]/.test(value)||
    /\b(?:sin|cos|tan|log|ln|lim)\s*_?\{?/.test(value)||
    /\d\s*[+\-*/]\s*\d/.test(value);
}
function normalizeChatMath(source){
  const equations=[];
  const makePlaceholder=(expression,display)=>{
    const value=String(expression||"").trim();
    if(!value)return "";
    const token="IALOCALMATH"+String(equations.length).padStart(5,"0")+"TOKEN";
    equations.push({token,expression:value,display:Boolean(display)});
    return token;
  };
  function normalizeSegment(segment){
    segment=segment.replace(/\\begin\{(equation|align)\}([\s\S]+?)\\end\{\1\}/g,
      (_,environment,expression)=>makePlaceholder(expression,true));
    segment=segment.replace(/\$\$([\s\S]+?)\$\$/g,
      (_,expression)=>makePlaceholder(expression,true));
    segment=segment.replace(/\\\[([\s\S]+?)\\\]/g,
      (_,expression)=>makePlaceholder(expression,true));
    segment=segment.replace(/\\\(([\s\S]+?)\\\)/g,
      (_,expression)=>makePlaceholder(expression,false));
    segment=segment.replace(/(^|[^\\])\$([^\n$]+)\$/g,(full,prefix,expression)=>{
      return isChatMathExpression(expression)?prefix+makePlaceholder(expression,false):full;
    });
    segment=segment.replace(/^([ \t]*(?:(?:[-*+]|\d+\.)[ \t]+)?)\[([^\]\n]+)\]([ \t]*)$/gm,
      (full,prefix,expression,suffix)=>{
        return isChatMathExpression(expression)?prefix+makePlaceholder(expression,true)+suffix:full;
      });
    segment=segment.replace(/\(([^()\n]{2,320})\)/g,(full,expression)=>{
      return isChatMathExpression(expression)?makePlaceholder(expression,false):full;
    });
    return segment;
  }
  const chunks=String(source??"").split(/(\x60{3}[\s\S]*?\x60{3}|\x7e{3}[\s\S]*?\x7e{3}|\x60+[^\x60\n]*\x60+)/g);
  const text=chunks.map((chunk,index)=>index%2===1?chunk:normalizeSegment(chunk)).join("");
  return {text,equations};
}
function restoreChatMath(target,equations){
  if(!equations.length||!window.katex||typeof window.katex.renderToString!=="function")return;
  const lookup=new Map(equations.map(item=>[item.token,item]));
  const walker=document.createTreeWalker(target,NodeFilter.SHOW_TEXT);
  const nodes=[];
  while(walker.nextNode()){
    if(walker.currentNode.nodeValue.includes("IALOCALMATH"))nodes.push(walker.currentNode);
  }
  const tokenPattern=/IALOCALMATH\d{5}TOKEN/g;
  for(const node of nodes){
    const text=node.nodeValue;
    tokenPattern.lastIndex=0;
    let match,lastIndex=0;
    const fragment=document.createDocumentFragment();
    let changed=false;
    while((match=tokenPattern.exec(text))!==null){
      const equation=lookup.get(match[0]);
      if(!equation)continue;
      changed=true;
      if(match.index>lastIndex)fragment.appendChild(document.createTextNode(text.slice(lastIndex,match.index)));
      const holder=document.createElement(equation.display?"div":"span");
      holder.className=equation.display?"chat-math-display":"chat-math-inline";
      try{
        holder.innerHTML=window.katex.renderToString(equation.expression,{
          displayMode:equation.display,
          throwOnError:false,
          strict:"ignore",
          trust:false,
          maxExpand:1000,
          maxSize:20
        });
      }catch(error){
        holder.textContent=equation.expression;
      }
      fragment.appendChild(holder);
      lastIndex=match.index+match[0].length;
    }
    if(changed){
      if(lastIndex<text.length)fragment.appendChild(document.createTextNode(text.slice(lastIndex)));
      node.parentNode.replaceChild(fragment,node);
    }
  }
}
export function renderChatMessageContent(target,content,parser,allowDownloads){
  const source=String(content??"");
  if(!parser){target.textContent=source;return;}
  let equations=[];
  try{
    const math=window.katex&&typeof window.katex.renderToString==="function"
      ?normalizeChatMath(source):{text:source,equations:[]};
    equations=math.equations;
    target.innerHTML=parser.render(math.text);
  }catch(error){
    target.textContent=source;
    return;
  }
  // A math rendering edge case must never suppress the source-file download controls.
  try{restoreChatMath(target,equations);}catch(error){}
  if(allowDownloads){
    try{attachChatCodeDownloads(target);}catch(error){
      console.warn("IAlocal: não foi possível adicionar controles de arquivo ao bloco de código.",error);
    }
  }
}
