/* Scoped review bridge. No credentials, cookies or direct network access. */
(()=>{'use strict';
  const pending=new Map(),listeners=new Set();let latest=null;const retries=new Map();
  const send=(op,data={})=>new Promise((resolve,reject)=>{
    const id=crypto.randomUUID(),timer=setTimeout(()=>{pending.delete(id);reject(Error('No se pudo guardar. El texto permanece aquí; intenta de nuevo.'));},20000);
    pending.set(id,{resolve,reject,timer});parent.postMessage({bottifact:1,id,op,data},'*');
  });
  const embedVersion=new URLSearchParams(location.search).get('version');
  let picking=null;
  function captureContext(){
    picking?.();document.querySelector('[data-host-point-picker]')?.remove();
    const abort=new AbortController();picking=()=>stop();const focusBefore=document.activeElement;
    const excluded='.revision-ui,[data-revision],.bottifact-toolbar,.barra,[data-apariencia-menu],dialog';
    const selector='img,svg,canvas,video,audio,iframe,td,th,p,h1,h2,h3,h4,li,figure,pre,article,section,div,main';
    const root=document.querySelector('main')||document.body;
    const targetAt=node=>{const el=node?.nodeType===1?node:node?.parentElement;return el&&root.contains(el)&&!el.closest(excluded)?el.closest('svg')||el.closest(selector)||el:null;};
    const stop=()=>{abort.abort();picking=null;hint.remove();document.documentElement.removeAttribute('data-revisando');for(const [node,old] of focused)old===null?node.removeAttribute('tabindex'):node.setAttribute('tabindex',old);document.dispatchEvent(new CustomEvent('bottifact:review-mode',{detail:{active:false}}));};
    const hint=document.createElement('button');hint.type='button';hint.dataset.hostPointPicker='';hint.className='bf-controls-status revision-ui';hint.textContent='Elige dónde comentar · Cancelar';hint.addEventListener('click',()=>{stop();focusBefore?.focus?.();});
    const focused=new Map();
    function capture(target,selection='',coords){const r=target.getBoundingClientRect(),text=(target.textContent?.trim()||target.getAttribute('alt')||target.getAttribute('aria-label')||target.getAttribute('title')||'').replace(/\s+/g,' ').slice(0,4000);stop();send('context',{reference:target.closest('[id]')?.id||'documento',tag:target.tagName,text,quote:(selection||text||target.tagName).slice(0,1200),page:document.title.slice(0,300),section:target.closest('section')?.querySelector('h2,h3')?.textContent?.slice(0,300)||'',x:coords&&r.width?Math.max(0,Math.min(1,(coords.x-r.left)/r.width)):.5,y:coords&&r.height?Math.max(0,Math.min(1,(coords.y-r.top)/r.height)):.5}).catch(()=>{});}
    const selection=getSelection(),text=selection?.toString().trim(),selected=targetAt(selection?.anchorNode);
    if(text&&selected){capture(selected,text);return;}
    document.body.append(hint);document.documentElement.setAttribute('data-revisando','');document.dispatchEvent(new CustomEvent('bottifact:review-mode',{detail:{active:true}}));
    root.querySelectorAll(selector).forEach(node=>{if(node.closest(excluded)||!node.getClientRects().length)return;focused.set(node,node.getAttribute('tabindex'));node.tabIndex=0;});
    document.addEventListener('click',event=>{const target=targetAt(event.target);if(!target)return;event.preventDefault();event.stopImmediatePropagation();capture(target,'',{x:event.clientX,y:event.clientY});},{capture:true,signal:abort.signal});
    document.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();stop();focusBefore?.focus?.();}else if(event.key==='Enter'&&focused.has(event.target)){event.preventDefault();capture(event.target);}},{signal:abort.signal});
  }
  addEventListener('message',event=>{
    if(event.source!==parent||!event.data||event.data.bottifact!==1)return;
    const message=event.data;
    if(message.op==='capture-context'){
      captureContext();return;
    }
    if(message.op==='embed-closed'){document.dispatchEvent(new CustomEvent('margen:embed-closed'));return;}
    if(message.op==='review-action'){if(['comment','note','next','previous','resolved','agent','list'].includes(message.name))document.dispatchEvent(new CustomEvent('bottifact:review-action',{detail:{name:message.name}}));return;}
    if(message.op==='focus-thread'){document.dispatchEvent(new CustomEvent('bottifact:focus-thread',{detail:message.thread}));return;}
    if(message.op==='snapshot'){latest=message.data;listeners.forEach(fn=>fn(latest));return;}
    const request=pending.get(message.id);if(!request)return;
    clearTimeout(request.timer);pending.delete(message.id);
    if(message.error)request.reject(Error(message.error));else request.resolve(message.data);
  });
  window.BottifactReviewBridge={
    action:name=>send('action',{name}),
    preferences:value=>send('preferences',value),
    controlsReady:(data={})=>send('controls-ready',data).catch(()=>{}),
    commit:async data=>{const key=JSON.stringify(data),id=retries.get(key)||crypto.randomUUID();retries.set(key,id);const result=await send('commit',{...data,id});retries.delete(key);latest=result;listeners.forEach(fn=>fn(result));return result;},
    subscribe:fn=>{listeners.add(fn);if(latest)fn(latest);return()=>listeners.delete(fn);},
    identify:()=>send('identify').catch(()=>{}),
    exportPrompt:scope=>send('export',{scope}),
    // Sólo proveedor + ID; el portal construye la URL y monta el reproductor fuera de este documento.
    embed:spec=>send('embed',{...spec,version:embedVersion}),
    openSource:spec=>send('open-source',{...spec,version:embedVersion}),
  };
  document.addEventListener('click',event=>{
    const a=event.target.closest?.('a');if(!a)return;
    const href=a.getAttribute('href')||'',base=href.split('#')[0].split('?')[0];
    const mapped=window.BottifactArchiveLinks?.[base]||window.BottifactArchiveLinks?.[base.replace(/^\.\//,'')];
    const path=mapped?(mapped+(href.includes('#')?('#'+href.split('#').slice(1).join('#')):'')):(a.hasAttribute('data-bottifact-link')?href:null);
    if(path){event.preventDefault();send('navigate',{path}).catch(()=>{});return;}
    // Cualquier otro enlace navegaría este iframe y perdería el documento: lo resuelve el portal, que muestra el destino
    // y sólo sale tras un clic en su propio diálogo. Quedan aquí las anclas internas, javascript: y las descargas.
    // Las fuentes de publicaciones insertadas usan su propia operación exacta (data-embed-source).
    if(a.hasAttribute('data-embed-source')||a.hasAttribute('download')||!href||href.startsWith('#')||/^\s*javascript:/i.test(href))return;
    event.preventDefault();if(event.isTrusted)send('external',{href:href.trim(),version:embedVersion}).catch(()=>{});
  },true);
  // The host backs the frame with the document's own surface. Only a parsed opaque RGB triple leaves; null keeps the host default.
  // The version this document is, so the host never paints a replaced version's report.
  let surface;const version=new URLSearchParams(location.search).get('version');
  const root=document.documentElement;
  const opaque=node=>{const m=/^rgba?\((\d{1,3}), (\d{1,3}), (\d{1,3})(?:, ([\d.]+))?\)$/.exec(getComputedStyle(node).backgroundColor);return m&&(m[4]===undefined||m[4]==='1')?[+m[1],+m[2],+m[3]]:null;};
  // An opaque root for Margen paper, kept only when it paints exactly what the body would propagate.
  // A body image (gradient, texture, fixed) would stop reaching the canvas once the root has a background.
  const backRoot=()=>{
    root.removeAttribute('data-margen-surface');
    const body=document.body&&!opaque(root)&&getComputedStyle(document.body).backgroundImage==='none'&&opaque(document.body);
    if(!body)return;
    root.setAttribute('data-margen-surface','');
    if(String(opaque(root))!==String(body))root.removeAttribute('data-margen-surface');
  };
  const reportSurface=()=>{
    backRoot();
    const color=opaque(root)||(document.body&&opaque(document.body));
    if(String(color)===surface)return;surface=String(color);send('surface',{color,version}).catch(()=>{});
  };
  document.addEventListener('nota:tema',()=>requestAnimationFrame(reportSurface));
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener('change',()=>requestAnimationFrame(reportSurface));
  addEventListener('load',reportSurface,{once:true});
  addEventListener('DOMContentLoaded',reportSurface,{once:true});
  addEventListener('DOMContentLoaded',()=>send('ready',{pins:!!document.querySelector('script[data-nota-modulo="packages/core/components/review.js"]')}).then(value=>{latest=value;listeners.forEach(fn=>fn(value));}).catch(()=>{}),{once:true});
})();
