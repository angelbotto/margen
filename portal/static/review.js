/* Revisión v2: eventos inmutables por documento. Identidad declarada, sin servidor. */
(()=>{'use strict';
 const text=(v,max)=>typeof v==='string'&&v.length<=max;
 const uid=()=>globalThis.crypto.randomUUID();
 function validate(e){
  if(!e||!text(e.id,80)||!e.id||!text(e.thread,80)||!e.thread||!Number.isSafeInteger(e.time)||e.time<0||!text(e.author,80)||!e.author||!['create','reply','edit','resolve','delete','assign'].includes(e.kind))throw Error('Evento de revisión inválido.');
  if(['create','reply','edit'].includes(e.kind)&&(!text(e.text,4000)||!e.text.trim()))throw Error('Texto de comentario inválido.');
  if(e.agent!==undefined&&(!text(e.agent,80)||!e.agent.trim()))throw Error('Identidad de agente inválida.');
  if(e.kind==='resolve'&&typeof e.resolved!=='boolean')throw Error('Estado inválido.');
  if(e.kind==='assign'&&!text(e.assignee,80))throw Error('Responsable inválido.');
  if(e.kind==='create'){if(e.entry_type!==undefined&&!['comment','note'].includes(e.entry_type))throw Error('Tipo inválido.');if(e.session!==undefined&&!text(e.session,200))throw Error('Sesión demasiado larga.');const a=e.anchor;if(!a||!text(a.reference,200)||!text(a.tag,20)||!text(a.text,4000)||!text(a.quote,1200)||!text(a.page,300)||![a.x,a.y].every(v=>Number.isFinite(v)&&v>=0&&v<=1))throw Error('Contexto de comentario inválido.');}
  return e;
 }
 function create(documentId,storage){
  if(!text(documentId,1000)||!documentId)throw Error('Documento inválido.');
  const prefix='nota-revision-v2:'+encodeURIComponent(documentId)+':';let events=new Map(),persistent=!!storage,lastTime=0;
  function read(){if(!storage)return;try{for(let i=0;i<storage.length;i++){const key=storage.key(i);if(!key?.startsWith(prefix))continue;try{const e=validate(JSON.parse(storage.getItem(key)));if(key!==prefix+e.id)continue;events.set(e.id,e);lastTime=Math.max(lastTime,e.time);}catch{}}}catch{persistent=false;}}
  read();
  function append(kind,thread,author,data={}){read();if(events.size>=2000)throw Error('La revisión alcanzó 2000 eventos. Exporta antes de comenzar otra revisión.');const e=validate({...data,id:uid(),thread:thread||uid(),kind,author:author.trim()||'Sin nombre',time:Math.max(Date.now(),lastTime+1)});if(storage)try{storage.setItem(prefix+e.id,JSON.stringify(e));}catch{persistent=false;}events.set(e.id,e);lastTime=e.time;return e;}
  function state(){read();const ordered=[...events.values()].sort((a,b)=>a.time-b.time||a.id.localeCompare(b.id)),threads=new Map();for(const e of ordered.filter(e=>e.kind==='create'))if(!threads.has(e.thread))threads.set(e.thread,{id:e.thread,text:e.text,author:e.author,actor:e.actor,anchor:e.anchor,entry_type:e.entry_type||'comment',session:e.session||'',version:e.version||'',resolved:false,deleted:false,assignee:'',replies:[],time:e.time,history:[]});for(const e of ordered){const t=threads.get(e.thread);if(!t)continue;t.history.push(e);if(e.kind==='edit'&&(!e.actor||!t.actor||e.actor===t.actor)){t.text=e.text;t.last_edit=e;}if(e.kind==='reply')t.replies.push(e);if(e.kind==='resolve')t.resolved=e.resolved;if(e.kind==='assign')t.assignee=e.assignee;if(e.kind==='delete')t.deleted=true;}return [...threads.values()].filter(t=>!t.deleted);}
  function exportData(){read();return {format:'nota-revision',version:2,document:documentId,events:[...events.values()].sort((a,b)=>a.time-b.time||a.id.localeCompare(b.id))};}
  function importData(value){if(!value||value.format!=='nota-revision'||value.version!==2||value.document!==documentId||!Array.isArray(value.events)||value.events.length>2000)throw Error('El archivo no corresponde a esta revisión o tiene un formato inválido.');read();const merged=new Map(events);for(const raw of value.events){const e=validate(raw);if(merged.has(e.id)&&JSON.stringify(merged.get(e.id))!==JSON.stringify(e))throw Error('Conflicto de identificador: conserva ambos archivos para revisarlos.');merged.set(e.id,e);}if(merged.size>2000)throw Error('La revisión excede 2000 eventos.');const threads=new Set([...merged.values()].filter(e=>e.kind==='create').map(e=>e.thread));if([...merged.values()].some(e=>!threads.has(e.thread)))throw Error('Hay respuestas sin hilo original.');const added=[...merged.values()].filter(e=>!events.has(e.id));if(storage){const written=[];try{for(const e of added){storage.setItem(prefix+e.id,JSON.stringify(e));written.push(prefix+e.id);}}catch{written.forEach(k=>storage.removeItem(k));throw Error('No hay espacio local para importar. Exporta tu revisión antes de continuar.');}}events=merged;lastTime=Math.max(lastTime,...added.map(e=>e.time));return added.length;}
  return {append,state,exportData,importData,read,prefix,get persistent(){return persistent;}};
 }
 globalThis.NotaRevisionStore={create,validate};
})();

/* Comentarios locales: pines anclados al contenido, composer mínimo y hilos que se leen en el sitio. */
(()=>{'use strict';const instances=new WeakMap();
 const svg=d=>'<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+d+'</svg>';
 const ICON={
  comment:'<path d="M20 11.5a8 8 0 0 1-8 8H5l-3 3V11.5a9 9 0 0 1 18 0Z"/>',
  check:'<path d="m5 12.5 4.5 4.5L19 7"/>',
  send:'<path d="M12 19V5m-6 6 6-6 6 6"/>',
  lock:'<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  more:'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>',
  prev:'<path d="m15 6-6 6 6 6"/>',next:'<path d="m9 6 6 6-6 6"/>',
  agent:'<path d="M12 3.5l1.9 5.1 5.1 1.9-5.1 1.9-1.9 5.1-1.9-5.1-5.1-1.9 5.1-1.9Z"/><path d="M19 16v4m-2-2h4"/>',
  lost:'<path d="M12 21s-6-5.5-6-11a6 6 0 0 1 12 0c0 5.5-6 11-6 11Z"/><path d="M10 8.5l4 3m0-3-4 3"/>'
 };
 const initials=name=>(name||'?').trim().split(/\s+/).map(x=>x[0]).slice(0,2).join('').toUpperCase();
 const rtf=typeof Intl?.RelativeTimeFormat==='function'?new Intl.RelativeTimeFormat('es',{numeric:'auto'}):null;
 function ago(time){const s=Math.round((time-Date.now())/1000),a=Math.abs(s);if(!rtf)return new Date(time).toLocaleDateString('es');if(a<45)return 'ahora';for(const [unit,size] of [['minute',60],['hour',3600],['day',86400],['week',604800]])if(a<size*(unit==='week'?5:unit==='day'?7:unit==='hour'?24:60))return rtf.format(Math.round(s/size),unit);return new Date(time).toLocaleDateString('es',{day:'numeric',month:'short'});}
 function init(root=document){return [...(root.matches?.('[data-revision]')?[root]:[]),...root.querySelectorAll('[data-revision]')].map(el=>{
  if(instances.has(el))return instances.get(el);
  const editor=el.querySelector('[data-revision-editor]'),panel=el.querySelector('[data-revision-panel]'),input=el.querySelector('[data-revision-texto]'),context=el.querySelector('[data-revision-contexto]'),list=el.querySelector('[data-revision-notas]'),prompt=el.querySelector('[data-revision-prompt]'),status=el.querySelector('[data-revision-estado]');
  if(!editor||!panel||!input||!context||!list||!prompt||!status)return null;
  const originalEditor=editor.innerHTML,originalStatus=status.textContent,originalPrompt=prompt.textContent;
  const abort=new AbortController(),notes=[],addedIDs=new Set(),focusTargets=new Map();
  let rowsAbort=new AbortController(),threadAbort=new AbortController(),mode=false,pending=null,active=null,activeGroup=null,hover=null,showResolved=false,choosingType='comment',serial=0,saving=false,draft=null,returnFocus=null,suppressClick=0;
  const listen=(node,type,fn,options={})=>node.addEventListener(type,fn,{...options,signal:abort.signal}),make=(tag,text)=>{const node=document.createElement(tag);node.textContent=text;return node;};
  const iconButton=(name,label,className)=>{const b=make('button','');b.type='button';b.innerHTML=svg(ICON[name]);b.setAttribute('aria-label',label);b.title=label;if(className)b.className=className;return b;};
  const documentId=document.querySelector('meta[name="nota-documento"]')?.content||(document.querySelector('meta[name="nota-titulo-anterior"]')?.content||document.title)+'@'+location.pathname;
  const bridge=globalThis.BottifactReviewBridge;let remote=null,unsubscribe=null;
  let storage;if(!bridge)try{storage=localStorage;}catch{}let store=NotaRevisionStore.create(documentId,storage);
  let author='';try{author=storage?.getItem('nota-revision-autor')||'';}catch{}
  const who=()=>bridge?(remote?.author||''):author;
  // Authorship is the recorded event author, never the viewer; an agent token is named as the agent acting for that account.
  const identityText=v=>typeof v==='string'?v.replace(/[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g,' ').replace(/\s+/g,' ').trim():'';
  const byline=e=>e.agent?identityText(e.agent)+' (agente de '+identityText(e.author)+')':identityText(e.author),identityKind=e=>!bridge?'identidad local declarada':e.agent?'conexión de agente':e.verified===true?'correo verificado':e.verified===false?'invitado':'verificación no registrada';

  /* Permisos: el portal decide; en local todo está permitido. */
  const canCreate=kind=>!bridge||!!remote&&(kind==='note'?!!remote.verified:!!remote.permissions?.comment);
  const canReply=n=>!bridge||n.entry_type==='note'||!!remote?.permissions?.comment;
  const canManage=n=>!bridge||n.entry_type==='note'||!!remote?.permissions?.edit;
  const canEdit=n=>!bridge||(!!remote?.actor&&n.history[0]?.actor===remote.actor);

  /* Barra flotante: comentar, resueltos, sin ubicar, enviar al agente y la cuenta. */
  const bar=make('div',''),layer=make('div',''),pop=make('div',''),peek=make('div',''),toastBox=make('p','');
  bar.className='revision-barra revision-ui';bar.setAttribute('role','group');bar.setAttribute('aria-label','Comentarios');layer.className='revision-capa revision-ui';
  pop.className='rv-thread revision-ui';pop.setAttribute('role','dialog');pop.setAttribute('aria-label','Hilo de comentarios');pop.hidden=true;
  peek.className='rv-peek revision-ui';peek.hidden=true;peek.setAttribute('aria-hidden','true');
  toastBox.className='rv-toast revision-ui';toastBox.setAttribute('role','status');toastBox.hidden=true;
  const modeButton=el.querySelector('[data-revision-modo]').cloneNode(true),listButton=el.querySelector('[data-revision-lista]').cloneNode(true);
  modeButton.innerHTML=svg(ICON.comment);modeButton.setAttribute('aria-label','Comentar (C)');modeButton.title='Comentar · C';modeButton.setAttribute('aria-keyshortcuts','C');
  listButton.textContent='0';listButton.title='Todos los comentarios';listButton.setAttribute('aria-label','Todos los comentarios, 0 abiertos');
  const noteButton=iconButton('lock','Añadir nota privada');noteButton.hidden=true;
  const resolvedButton=iconButton('check','Mostrar resueltos','rv-bar-resolved');resolvedButton.setAttribute('aria-pressed','false');resolvedButton.dataset.reviewAction='resolved';resolvedButton.append(make('span','0'));
  const orphanButton=iconButton('lost','Comentarios sin ubicar','rv-bar-orphans');orphanButton.dataset.reviewAction='orphans';orphanButton.append(make('span','0'));
  const agentButton=iconButton('agent','Enviar pendientes al agente','rv-bar-agent');agentButton.dataset.reviewAction='agent';
  bar.append(modeButton,noteButton,resolvedButton,orphanButton,agentButton,listButton);
  document.body.append(bar,layer,editor,panel,pop,peek,toastBox);
  let toastTimer=0;
  function toast(message,sticky=false){clearTimeout(toastTimer);toastBox.textContent=message;toastBox.hidden=!message;if(message&&!sticky)toastTimer=setTimeout(()=>{toastBox.hidden=true;},2600);}

  /* Panel de visión general: filas compactas que llevan al pin; nada se gestiona aquí. */
  panel.classList.add('revision-panel-v2');panel.querySelector('h2').textContent='Todos los comentarios';const toolbar=make('div','');toolbar.className='revision-utilidades';
  const authorLabel=make('label','Tu nombre'),authorInput=make('input','');authorInput.placeholder='Nombre para esta revisión';authorInput.maxLength=80;authorInput.value=author;authorLabel.append(authorInput);
  const filterLabel=make('label','Mostrar'),filter=make('select','');for(const [value,label] of [['open','Abiertos'],['all','Todos'],['resolved','Resueltos']]){const o=make('option',label);o.value=value;filter.append(o);}filterLabel.append(filter);
  const exportButton=make('button','Exportar revisión'),importLabel=make('label','Importar revisión'),importInput=make('input','');exportButton.type='button';importInput.type='file';importInput.className='sr-only';importInput.accept='.json,application/json';importLabel.className='revision-importar';importLabel.append(importInput);
  const promptPre=prompt.closest('pre'),promptContainer=promptPre.parentElement,promptDetails=make('details','');promptDetails.className='revision-prompt-detalle';promptDetails.append(make('summary','Ver texto completo'),promptPre);promptContainer.append(promptDetails);
  const feedback=make('p','');feedback.className='revision-guardado';feedback.setAttribute('role','status');
  const copyAll=make('button','Copiar todo para IA'),copyOpen=make('button','Copiar pendientes');copyAll.type=copyOpen.type='button';
  const hints=make('p','C comenta · J / K recorre los hilos · Esc cierra');hints.className='rv-hints';
  toolbar.append(authorLabel,filterLabel,exportButton,importLabel,copyAll,copyOpen,feedback,hints);list.before(toolbar);
  if(bridge){authorLabel.hidden=true;importInput.disabled=true;importLabel.hidden=true;}

  /* Composer: una línea que crece. Enter envía, Mayús+Enter salta de línea, Esc cierra. */
  const form=editor.querySelector('form'),saveButton=editor.querySelector('[data-revision-guardar]'),cancelButton=editor.querySelector('[data-revision-cancelar]'),contextDetails=editor.querySelector('.revision-contexto'),label=form.querySelector('label');
  editor.classList.add('rv-composer');form.classList.add('rv-compose');
  const quoteLine=make('p',''),nameInput=make('input',''),composerError=make('p',''),row=make('div',''),privateButton=iconButton('lock','Nota privada: solo tú la ves','rv-private'),keyHint=make('span','↵ enviar');
  quoteLine.className='rv-compose-quote';nameInput.className='rv-compose-name';nameInput.placeholder='Tu nombre';nameInput.maxLength=80;nameInput.setAttribute('aria-label','Tu nombre');nameInput.autocomplete='name';
  composerError.className='rv-compose-error';composerError.setAttribute('role','alert');composerError.hidden=true;row.className='rv-compose-row';keyHint.className='rv-compose-hint';privateButton.setAttribute('aria-pressed','false');
  saveButton.innerHTML=svg(ICON.send);saveButton.title='Enviar · Enter';saveButton.setAttribute('aria-label','Enviar comentario');cancelButton.innerHTML=svg(ICON.close);cancelButton.title='Cerrar · Esc';
  if(label)label.className='sr-only';contextDetails.hidden=true;input.rows=1;input.placeholder=bridge?'Comenta… @ para mencionar':'Escribe un comentario…';
  form.replaceChildren(...[form.querySelector('h2'),contextDetails,label].filter(Boolean),quoteLine,nameInput,input,composerError,row);
  row.append(privateButton,keyHint,cancelButton,saveButton);
  const isPrivate=()=>privateButton.getAttribute('aria-pressed')==='true';
  function setPrivate(value){privateButton.setAttribute('aria-pressed',String(value));editor.dataset.kind=value?'note':'comment';input.placeholder=value?'Nota privada, solo tú la ves…':bridge?'Comenta… @ para mencionar':'Escribe un comentario…';saveButton.setAttribute('aria-label',value?'Guardar nota':'Enviar comentario');}
  listen(privateButton,'click',()=>{if(!canCreate(isPrivate()?'comment':'note'))return;setPrivate(!isPrivate());input.focus();});

  /* Menciones: solo en el portal, donde @correo notifica a la persona. */
  function mentions(field){const box=make('ul','');box.className='rv-mentions';box.hidden=true;box.setAttribute('role','listbox');box.setAttribute('aria-label','Personas');let items=[],index=0;
   const query=()=>{const m=field.value.slice(0,field.selectionStart).match(/(?:^|\s)@([^\s@]*)$/);return m?m[1].toLowerCase():null;};
   const draw=()=>{box.replaceChildren(...items.map((p,i)=>{const li=make('li','');li.setAttribute('role','option');li.setAttribute('aria-selected',String(i===index));const av=make('span',initials(p.name));av.className='rv-avatar';li.append(av,make('strong',p.name),make('span',p.email));li.addEventListener('pointerdown',e=>{e.preventDefault();pick(p);});return li;}));box.hidden=!items.length;position();};
   const update=()=>{const q=query(),people=remote?.people||[];if(q===null||!people.length){box.hidden=true;items=[];return;}items=people.filter(p=>(p.name+' '+p.email).toLowerCase().includes(q)).slice(0,6);index=0;draw();};
   function pick(p){const caret=field.selectionStart,before=field.value.slice(0,caret).replace(/@([^\s@]*)$/,'@'+p.email+' ');field.value=before+field.value.slice(caret);field.selectionStart=field.selectionEnd=before.length;items=[];box.hidden=true;field.dispatchEvent(new Event('input'));field.focus();}
   field.addEventListener('input',update,{signal:abort.signal});
   field.addEventListener('keydown',e=>{if(box.hidden||!items.length)return;if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();index=(index+(e.key==='ArrowDown'?1:-1)+items.length)%items.length;draw();}else if(e.key==='Enter'||e.key==='Tab'){e.preventDefault();e.stopImmediatePropagation();pick(items[index]);}else if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();box.hidden=true;items=[];}},{signal:abort.signal});
   field.addEventListener('blur',()=>setTimeout(()=>{box.hidden=true;},120),{signal:abort.signal});field.after(box);return box;}
  const people=()=>remote?.people||[];
  function richText(text){const p=make('p','');p.className='rv-text';let last=0;for(const m of text.matchAll(/@([\w.+-]+@[\w.-]+\.[A-Za-z]{2,})/g)){const person=people().find(x=>x.email.toLowerCase()===m[1].toLowerCase());p.append(text.slice(last,m.index));const s=make('span','@'+(person?.name||m[1]));s.className='rv-mention';if(person)s.title=person.email;p.append(s);last=m.index+m[0].length;}p.append(text.slice(last));return p;}
  mentions(input);
  const grow=field=>{field.style.height='auto';field.style.height=Math.min(180,Math.max(22,field.scrollHeight))+'px';};
  function sendOnEnter(field,send){field.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();send();}},{signal:abort.signal});field.addEventListener('input',()=>grow(field),{signal:abort.signal});}

  /* Anclaje: el bloque exacto; si cambió, el más parecido dentro de su referencia. */
  const targetSelector='img,svg,canvas,video,audio,iframe,td,th,button,a,input,select,textarea,p,h1,h2,h3,h4,h5,h6,pre,figure,li,article,section,div,main';
  const excluded='.revision-ui,[data-revision],.bottifact-toolbar,.barra,[data-apariencia-menu],dialog';
  const targetAt=node=>{const element=node?.nodeType===1?node:node?.parentElement;if(!element?.closest('main')||element.closest(excluded))return null;return element.closest('svg')||element.closest(targetSelector);};
  const semanticText=node=>{const copy=node.cloneNode(true);copy.querySelectorAll('[aria-hidden="true"],.revision-ui,[data-revision]').forEach(n=>n.remove());return (copy.textContent.trim()||node.getAttribute('alt')||node.getAttribute('aria-label')||node.getAttribute('title')||'').replace(/\s+/g,' ').slice(0,4000);};
  let textCache=new Map();const textOf=n=>{if(!textCache.has(n))textCache.set(n,semanticText(n));return textCache.get(n);};
  const words=s=>new Set(s.toLowerCase().match(/[\p{L}\p{N}]+/gu)||[]);
  function similarity(a,b){const A=words(a),B=words(b);if(!A.size||!B.size)return 0;let same=0;A.forEach(w=>{if(B.has(w))same++;});return same/(A.size+B.size-same);}
  function findTarget(anchor){
   const main=document.querySelector('main');if(!main)return {target:null};const base=document.getElementById(anchor.reference);
   const pool=root=>[root,...root.querySelectorAll(targetSelector)].filter(n=>n.tagName===anchor.tag&&!n.closest('[data-revision],.revision-ui'));
   if(base){const exact=pool(base).filter(n=>textOf(n)===anchor.text);if(exact.length===1)return {target:exact[0],moved:false};}
   const selected=!!anchor.quote&&anchor.quote!==anchor.text;
   const score=n=>{const t=textOf(n);if(selected&&t.includes(anchor.quote))return 2+(anchor.prefix&&t.includes(anchor.prefix+anchor.quote)?1:0);const s=similarity(t,anchor.text);return s>=.5?s:0;};
   for(const [root,min] of [[base,0],[main,.7]]){if(!root)continue;let best=null,top=min,tie=false;for(const n of pool(root)){const s=score(n);if(s>top){best=n;top=s;tie=false;}else if(s&&s===top)tie=true;}if(best&&!tie)return {target:best,moved:true};}
   return {target:null};
  }

  /* Resaltado de la cita sin tocar el DOM del documento (CSS Custom Highlight API). */
  const canHighlight=typeof globalThis.Highlight==='function'&&!!globalThis.CSS?.highlights;
  function quoteRange(target,quote,prefix){
   const walker=document.createTreeWalker(target,NodeFilter.SHOW_TEXT,{acceptNode:n=>n.parentElement?.closest('.revision-ui,[aria-hidden="true"]')?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT});
   let flat='',space=true;const map=[];for(let n=walker.nextNode();n;n=walker.nextNode()){const v=n.nodeValue;for(let i=0;i<v.length;i++){if(/\s/.test(v[i])){if(space)continue;space=true;flat+=' ';}else{space=false;flat+=v[i];}map.push([n,i]);}}
   let at=prefix?flat.indexOf(prefix+quote):-1;at=at>=0?at+prefix.length:flat.indexOf(quote);if(!quote||at<0)return null;
   const range=document.createRange(),end=map[at+quote.length-1];range.setStart(map[at][0],map[at][1]);range.setEnd(end[0],end[1]+1);return range;}
  function paint(){if(!canHighlight)return;const soft=[],strong=[];
   for(const n of [...notes,pending].filter(Boolean)){if(!n.target?.isConnected||n.resolved&&!showResolved&&n!==active)continue;const focused=n===active||n===hover||n===pending,selected=!!n.quote&&n.quote!==n.blockText;if(!selected&&!focused)continue;let range=selected?quoteRange(n.target,n.quote,n.prefix):null;if(!range&&focused&&/^(P|LI|H[1-6]|TD|TH|BLOCKQUOTE|FIGCAPTION|DT|DD|A|BUTTON)$/.test(n.target.tagName)&&n.blockText.length<=600){range=document.createRange();range.selectNodeContents(n.target);}if(range)(focused?strong:soft).push(range);}
   CSS.highlights.set('revision-cita',new Highlight(...soft));CSS.highlights.set('revision-cita-activa',new Highlight(...strong));}

  /* Estado: el log de eventos se proyecta a hilos con su pin. */
  function hydrate(){textCache=new Map();const old=new Map(notes.map(n=>[n.id,n]));notes.splice(0);
   for(const t of store.state()){const previous=old.get(t.id),found=previous?.target?.isConnected?{target:previous.target,moved:previous.moved}:findTarget(t.anchor),target=found.target;
    const n={...t,...t.anchor,text:t.text,blockText:t.anchor.text,target,moved:!!found.moved,marker:previous?.marker||make('button','')};
    if(target&&!target.id){let id;do{id='nota-revision-bloque-'+(++serial);}while(document.getElementById(id));target.id=id;addedIDs.add(target);}
    const m=n.marker;m.type='button';m.className='revision-marca';m.dataset.kind=n.entry_type;m.dataset.thread=n.id;m.toggleAttribute('data-resuelto',n.resolved);
    m.onclick=e=>{e.stopPropagation();const group=m._pinGroup?.map(id=>notes.find(x=>x.id===id)).filter(Boolean);if(active===n&&!pop.hidden){closeThread();return;}openThread(group?.[0]||n,{group});};
    m.onpointerenter=()=>{if(active===n)return;hover=n;showPeek(n);paint();};m.onpointerleave=()=>{hover=null;peek.hidden=true;paint();};
    layer.append(m);notes.push(n);old.delete(t.id);}
   old.forEach(n=>n.marker.remove());
   if(active)active=notes.find(n=>n.id===active.id)||null;if(activeGroup)activeGroup=activeGroup.map(g=>notes.find(n=>n.id===g.id)).filter(Boolean);
   if(!active)closeThread();render();if(active)renderThread();paint();}
  async function mutate(kind,n,data={}){try{if(bridge){const result=await bridge.commit({kind,thread:n?.id,...data});store.importData(result.snapshot);}else store.append(kind,n?.id,who()||'Sin nombre',data);hydrate();return true;}catch(e){toast(e.message);feedback.textContent=e.message;status.textContent=e.message;if(editor.open){composerError.textContent=e.message;composerError.hidden=false;}return false;}}
  listen(authorInput,'change',()=>{author=authorInput.value.trim();try{storage?.setItem('nota-revision-autor',author);}catch{}render();});listen(filter,'change',render);
  listen(window,'storage',e=>{if(e.key?.startsWith(store.prefix))hydrate();});
  function download(value){const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'})),a=make('a','');a.href=url;a.download='revision-nota.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  listen(exportButton,'click',()=>download(store.exportData()));listen(importInput,'change',async()=>{const file=importInput.files[0];if(!file)return;try{if(file.size>2000000)throw Error('El archivo supera 2 MB.');const count=store.importData(JSON.parse(await file.text()));hydrate();feedback.textContent=count+' eventos incorporados. Los duplicados se omiten.';}catch(e){feedback.textContent=e.message;}finally{importInput.value='';}});
  function localPrompt(selected){return 'Revisión de «'+document.title+'»\nDocumento: '+documentId+'\n'+(remote?.artifact?.url||location.href)+'\nConserva el documento-id y verifica el contexto antes de editar.\n\n'+selected.map(n=>'Tipo: '+(n.entry_type==='note'?'nota personal':'comentario')+'\nAutor: '+byline(n.last_edit||n.history[0]||n)+(n.last_edit?'\nAutor original: '+byline(n.history[0]||n)+'\nÚltima edición: '+byline(n.last_edit):'')+'\nTipo de identidad: '+identityKind(n.last_edit||n.history[0]||n)+'\nVersión: '+(n.version||'archivo local')+'\nSesión: '+(n.session||'no registrada')+'\nSección: '+(n.anchor.section||n.page)+' / #'+n.reference+(n.target?'':'\nUbicación: el bloque ya no existe en esta versión')+'\nContexto completo: '+n.blockText+'\nCita: '+n.quote+'\nAjuste: '+n.text+'\nRespuestas: '+n.replies.map(r=>byline(r)+' ['+identityKind(r)+']: '+r.text).join(' | ')).join('\n\n');}
  async function copyPrompt(scope){const selected=notes.filter(n=>scope==='all'||!n.resolved);if(!selected.length){toast('No hay comentarios pendientes.');return;}
   if(bridge){try{await bridge.exportPrompt(scope);toast(selected.length+(selected.length===1?' pendiente copiado':' pendientes copiados')+'. Pégalos en tu agente.');}catch(error){toast(error.message);}return;}
   const text=localPrompt(selected);try{await navigator.clipboard.writeText(text);toast(selected.length+(selected.length===1?' pendiente copiado':' pendientes copiados')+'. Pégalos en tu agente.');}catch{prompt.textContent=text;render();panel.showModal();promptDetails.open=true;prompt.scrollIntoView({block:'center'});feedback.textContent='Selecciona el texto del prompt para copiarlo.';}}
  for(const [button,scope] of [[copyAll,'all'],[copyOpen,'open']])listen(button,'click',()=>copyPrompt(scope));

  /* Modo pin: el siguiente clic (o Tab + Enter) elige el punto. */
  function setMode(value){focusTargets.forEach((old,node)=>old===null?node.removeAttribute('tabindex'):node.setAttribute('tabindex',old));focusTargets.clear();
   if(value)document.querySelectorAll('main').forEach(main=>main.querySelectorAll(targetSelector).forEach(node=>{if(node.closest(excluded)||!node.getClientRects().length)return;focusTargets.set(node,node.getAttribute('tabindex'));node.tabIndex=0;}));
   const changed=mode!==value;mode=value;document.documentElement.toggleAttribute('data-revisando',mode);modeButton.setAttribute('aria-pressed',String(mode));el.querySelector('[data-revision-modo]').setAttribute('aria-pressed',String(mode));
   if(changed){document.dispatchEvent(new CustomEvent('bottifact:review-mode',{detail:{active:mode,kind:choosingType}}));if(mode)toast((choosingType==='note'?'Elige dónde dejar tu nota':'Haz clic donde quieras comentar')+' · Esc cancela',true);else if(!toastBox.hidden&&toastBox.textContent.includes('Esc cancela'))toast('');}
   status.textContent=mode?'Haz clic donde quieras comentar. Tab y Enter también permiten elegir un bloque.':summary();}
  const summary=()=>notes.length+' comentarios · '+(bridge?'revisión compartida.':store.persistent?'guardados en este navegador.':'en memoria: exporta antes de cerrar.');

  /* Geometría: pines, composer y popover siguen al contenido al desplazarse. */
  const view=()=>{const v=globalThis.visualViewport;return {w:v?.width||innerWidth,h:v?.height||innerHeight,x:v?.offsetLeft||0,y:v?.offsetTop||0};};
  const narrow=()=>!!globalThis.matchMedia?.('(max-width: 540px)').matches;
  function point(note){const r=note.target?.isConnected?note.target.getBoundingClientRect():null;if(!r){const b=bar.getBoundingClientRect();return {x:b.left,y:b.top-8};}return {x:r.left+r.width*note.x,y:r.top+r.height*note.y};}
  function place(box,p){if(narrow()){box.style.left=box.style.top='';return;}const v=view(),r=box.getBoundingClientRect();box.style.left=Math.max(v.x+12,Math.min(p.x+18,v.x+v.w-r.width-12))+'px';let top=p.y-10;if(top+r.height>v.y+v.h-12)top=p.y-r.height+10;box.style.top=Math.max(v.y+12,Math.min(top,v.y+v.h-r.height-12))+'px';}
  function position(){const v=view(),groups=[];
   notes.forEach((note,i)=>{note.marker._pinGroup=null;if(note.marker.dataset.count){delete note.marker.dataset.count;note.marker.textContent=String(i+1);note.marker.removeAttribute('title');}const p=point(note);let visible=!!note.target?.isConnected&&(!note.resolved||showResolved)&&note.target.getClientRects().length>0&&p.x>=v.x&&p.x<=v.x+v.w&&p.y>=v.y+54&&p.y<=v.y+v.h;
    for(let a=note.target?.parentElement;visible&&a&&a!==document.body;a=a.parentElement){const s=getComputedStyle(a);if(/auto|scroll|hidden|clip/.test(s.overflowX+' '+s.overflowY)){const r=a.getBoundingClientRect();if(p.x<r.left||p.x>r.right||p.y<r.top||p.y>r.bottom)visible=false;}}
    const m=note.marker;m.hidden=!visible;m.style.left=Math.max(v.x+4,Math.min(v.x+v.w-32,p.x-4))+'px';m.style.top=Math.max(v.y+4,Math.min(v.y+v.h-36,p.y-28))+'px';m.classList.toggle('rv-activo',note===active);
    if(visible){const x=parseFloat(m.style.left),y=parseFloat(m.style.top),group=groups.find(g=>Math.hypot(g.x-x,g.y-y)<36);if(group){group.notes.push(note);m.hidden=true;}else groups.push({x,y,notes:[note]});}});
   groups.forEach(g=>{const first=g.notes[0],m=first.marker;if(g.notes.length===1)return;m._pinGroup=g.notes.map(n=>n.id);m.textContent=String(g.notes.length);m.dataset.count=String(g.notes.length);m.setAttribute('aria-label',g.notes.length+' comentarios en este punto: '+g.notes.map(n=>n.text.slice(0,60)).join(' · '));m.title=g.notes.length+' comentarios en este punto';});
   if(editor.open&&pending)place(editor,point(pending));
   if(active&&!pop.hidden)place(pop,point(active));
   if(!peek.hidden&&hover){const r=hover.marker.getBoundingClientRect();peek.style.left=Math.max(8,Math.min(r.right+8,innerWidth-peek.offsetWidth-8))+'px';peek.style.top=Math.max(8,r.top)+'px';}}
  function showPeek(n){if(narrow())return;peek.replaceChildren();const head=make('p','');head.className='rv-peek-head';head.append(make('strong',byline(n.history[0]||n)),make('span',' · '+ago(n.time)+(n.replies.length?' · '+n.replies.length+(n.replies.length===1?' respuesta':' respuestas'):'')));peek.append(head,make('p',n.text.length>140?n.text.slice(0,140)+'…':n.text));peek.hidden=false;position();}

  /* Lista general (secundaria): cada fila abre el hilo en su punto. */
  function ordered(){const rank=n=>n.target?.isConnected?n.target:null;return [...notes].sort((a,b)=>{const ta=rank(a),tb=rank(b);if(!ta||!tb)return ta?-1:tb?1:a.time-b.time;if(ta===tb)return a.y-b.y||a.time-b.time;return ta.compareDocumentPosition(tb)&Node.DOCUMENT_POSITION_FOLLOWING?-1:1;});}
  function render(){rowsAbort.abort();rowsAbort=new AbortController();list.replaceChildren();
   notes.forEach((note,i)=>{delete note.marker.dataset.count;note.marker.textContent=String(i+1);note.marker.setAttribute('aria-label','Comentario '+(i+1)+(note.resolved?' (resuelto)':'')+': '+note.text.slice(0,80));});
   const shown=ordered().filter(n=>filter.value==='all'||filter.value==='open'&&!n.resolved||filter.value==='resolved'&&n.resolved);
   for(const note of shown){const li=make('li',''),row=make('button','');li.className='revision-hilo';li.dataset.thread=note.id;row.type='button';row.className='rv-row';
    const head=make('span','');head.className='rv-row-head';const first=note.history[0]||note,av=make('span',initials(first.agent||first.author));av.className='rv-avatar';head.append(av,make('strong',byline(first)),make('span',ago(note.time)));
    if(note.entry_type==='note')head.append(make('em','Nota privada'));if(note.resolved)head.append(make('em','Resuelto'));if(!note.target)head.append(make('em','Sin ubicar'));if(note.replies.length)head.append(make('em',note.replies.length+(note.replies.length===1?' respuesta':' respuestas')));
    const quote=make('span',note.quote);quote.className='rv-row-quote';row.append(head,make('span',note.text),quote);
    row.addEventListener('click',()=>{panel.close();if(note.resolved&&!showResolved)toggleResolved(true);openThread(note,{focusReply:false});},{signal:rowsAbort.signal});li.append(row);list.append(li);}
   if(!shown.length)list.append(make('li',notes.length?'No hay comentarios en esta vista.':'Aún no hay comentarios. Pulsa C y elige un punto del documento.'));
   const open=notes.filter(n=>!n.resolved),resolved=notes.length-open.length,orphans=open.filter(n=>!n.target);prompt.textContent=localPrompt(open);
   document.dispatchEvent(new CustomEvent('bottifact:review-count',{detail:{open:open.length,total:notes.length,resolved,orphans:orphans.length}}));
   listButton.textContent=String(open.length);listButton.setAttribute('aria-label','Todos los comentarios, '+open.length+' abiertos');
   resolvedButton.hidden=!resolved;resolvedButton.querySelector('span').textContent=String(resolved);resolvedButton.setAttribute('aria-label',(showResolved?'Ocultar ':'Mostrar ')+resolved+(resolved===1?' resuelto':' resueltos'));resolvedButton.title=resolvedButton.getAttribute('aria-label');
   orphanButton.hidden=!orphans.length;orphanButton.querySelector('span').textContent=String(orphans.length);orphanButton.setAttribute('aria-label',orphans.length+(orphans.length===1?' comentario sin ubicar':' comentarios sin ubicar')+' en esta versión');orphanButton.title=orphanButton.getAttribute('aria-label');
   agentButton.hidden=!open.length;agentButton.setAttribute('aria-label','Enviar '+open.length+(open.length===1?' pendiente':' pendientes')+' al agente');agentButton.title=agentButton.getAttribute('aria-label');
   status.textContent=mode?status.textContent:summary();feedback.textContent=bridge?'Comentarios guardados en el portal.':store.persistent?'Guardado local. Exportar incluye todo el historial, también los hilos archivados.':'Sin almacenamiento persistente. Exporta antes de cerrar.';panel.querySelector('.procedencia').textContent=bridge?'Revisión compartida. El portal verifica permisos e identifica los nombres declarados como invitados.':'Revisión local con historial. Los nombres son declarados; compartir requiere exportar e importar.';position();}
  function toggleResolved(value=!showResolved){showResolved=value;resolvedButton.setAttribute('aria-pressed',String(value));if(!value&&active?.resolved)closeThread();render();paint();}

  /* Hilo en el sitio: se lee, se responde y se marca como hecho sin salir del texto. */
  function reveal(note){const page=note.target?.closest('.pagina');if(page?.hidden)document.querySelector('[data-ir="'+page.id+'"]')?.click();if(!note.target)return;const r=note.target.getBoundingClientRect();if(r.bottom<60||r.top>innerHeight-80)note.target.scrollIntoView({behavior:'instant',block:'center'});}
  function openThread(note,{focusReply=false,group=null}={}){if(!note)return;closeComposer();setMode(false);peek.hidden=true;hover=null;
   if(pop.hidden)returnFocus=document.activeElement;active=note;activeGroup=group&&group.length>1?group:null;reveal(note);renderThread();pop.hidden=false;position();paint();
   // A thread opened by the portal (a link with ?thread=) has no gesture here; focusing then is a permissions-policy violation.
   if(!navigator.userActivation||navigator.userActivation.isActive)(focusReply&&pop.querySelector('.rv-reply textarea')||pop.querySelector('.rv-done')||pop.querySelector('.rv-thread-close'))?.focus({preventScroll:true});}
  function closeThread(restore=false){if(pop.hidden&&!active)return;threadAbort.abort();active=null;activeGroup=null;pop.hidden=true;pop.replaceChildren();notes.forEach(n=>n.marker.classList.remove('rv-activo'));paint();if(restore)(returnFocus?.isConnected?returnFocus:modeButton).focus?.({preventScroll:true});returnFocus=null;}
  function message(entry,isFirst,n){const li=make('li',''),av=make('span',initials(entry.agent||entry.author)),body=make('div',''),head=make('p',''),name=make('bdi',byline(entry)),kind=make('span',identityKind(entry));li.className='rv-message';av.className='rv-avatar';av.setAttribute('aria-hidden','true');head.className='rv-message-head';kind.className='revision-identidad';name.className='rv-name';head.append(name,make('span',ago(entry.time)));if(bridge)head.append(kind);
   if(isFirst&&n.last_edit)head.append(make('span',byline(n.last_edit)===byline(entry)?'editado':'editado por '+byline(n.last_edit)));body.append(head,richText(isFirst?n.text:entry.text));li.append(av,body);return li;}
  function renderThread(){const n=active;if(!n)return;threadAbort.abort();threadAbort=new AbortController();const on=(node,type,fn)=>node.addEventListener(type,fn,{signal:threadAbort.signal});
   pop.replaceChildren();pop.dataset.kind=n.entry_type;pop.toggleAttribute('data-resuelto',n.resolved);
   const head=make('div','');head.className='rv-thread-head';const number=notes.indexOf(n)+1,title=make('span',(n.entry_type==='note'?'Nota privada':'Comentario')+' '+number);title.className='rv-thread-title';head.append(title);
   const set=activeGroup||(n.target?null:notes.filter(x=>!x.target&&(!x.resolved||showResolved)));
   if(set&&set.length>1){const i=set.indexOf(n),nav=make('span','');nav.className='rv-thread-nav';const prev=iconButton('prev','Anterior'),next=iconButton('next','Siguiente');on(prev,'click',()=>openThread(set[(i-1+set.length)%set.length],{group:activeGroup}));on(next,'click',()=>openThread(set[(i+1)%set.length],{group:activeGroup}));nav.append(prev,make('span',(i+1)+'/'+set.length),next);head.append(nav);}
   const tools=make('span','');tools.className='rv-thread-tools';
   if(canManage(n)){const done=make('button','');done.type='button';done.className='rv-done';done.innerHTML=svg(ICON.check);done.append(make('span',n.resolved?'Reabrir':'Hecho'));done.setAttribute('aria-pressed',String(n.resolved));done.title=n.resolved?'Reabrir el hilo':'Marcar como hecho';
    on(done,'click',async()=>{const next=!n.resolved,order=ordered().filter(x=>!x.resolved&&x!==n);if(await mutate('resolve',n,{resolved:next})){if(next&&!showResolved){closeThread();toast('Hecho. Quedan '+order.length+(order.length===1?' pendiente.':' pendientes.'));}}});tools.append(done);}
   const extras=[];if(canEdit(n))extras.push(['Editar',()=>editFirst()]);if(!bridge)extras.push(['Copiar para IA',async()=>{try{await navigator.clipboard.writeText(localPrompt([n]));toast('Hilo copiado para tu agente.');}catch{toast('No se pudo copiar.');}}]);if(canManage(n))extras.push(['Archivar',null]);
   if(extras.length){const more=make('details',''),summaryNode=make('summary',''),menu=make('div','');more.className='rv-more';summaryNode.innerHTML=svg(ICON.more);summaryNode.setAttribute('aria-label','Más acciones');summaryNode.title='Más acciones';menu.className='rv-more-menu';menu.setAttribute('role','menu');
    for(const [text,fn] of extras){const b=make('button',text);b.type='button';b.setAttribute('role','menuitem');if(text==='Archivar'){b.className='rv-danger';on(b,'click',async()=>{if(b.dataset.confirm){more.open=false;if(await mutate('delete',n))toast('Hilo archivado.');return;}b.dataset.confirm='1';b.textContent='¿Archivar? Confirmar';});}else on(b,'click',()=>{more.open=false;fn();});menu.append(b);}more.append(summaryNode,menu);tools.append(more);}
   const close=iconButton('close','Cerrar · Esc','rv-thread-close');on(close,'click',()=>closeThread(true));tools.append(close);head.append(tools);pop.append(head);
   if(n.assignee){const a=make('p','Responsable: '+n.assignee);a.className='rv-thread-meta';pop.append(a);}
   if(n.quote&&(n.quote!==n.blockText||n.quote.length<=160||!n.target)){const q=make('blockquote',n.quote.length>220?n.quote.slice(0,220)+'…':n.quote);q.className='rv-thread-quote';pop.append(q);}
   if(!n.target){const m=make('p','Este punto ya no existe en la versión actual. Arriba está la cita original.');m.className='rv-thread-meta rv-warn';pop.append(m);}else if(n.moved){const m=make('p','El texto cambió desde este comentario.');m.className='rv-thread-meta';pop.append(m);}
   const thread=make('ol','');thread.className='rv-messages';thread.append(message(n.history[0]||n,true,n),...n.replies.map(r=>message(r,false,n)));pop.append(thread);
   function editFirst(){const first=thread.querySelector('.rv-text');if(!first)return;const field=make('textarea','');field.value=n.text;field.maxLength=4000;field.className='rv-edit';field.setAttribute('aria-label','Editar comentario');first.replaceWith(field);grow(field);field.focus();
    const commit=async()=>{const value=field.value.trim();if(!value||value===n.text){renderThread();return;}if(await mutate('edit',n,{text:value}))toast('Comentario editado.');};
    on(field,'keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();commit();}if(e.key==='Escape'){e.preventDefault();e.stopPropagation();renderThread();}});on(field,'input',()=>grow(field));}
   if(canReply(n)){const reply=make('form',''),field=make('textarea',''),send=iconButton('send','Responder · Enter','rv-send');reply.className='rv-reply';field.rows=1;field.maxLength=4000;field.placeholder=n.resolved?'Responder (sigue resuelto)…':'Responder…';field.setAttribute('aria-label','Responder a '+byline(n.history[0]||n));send.type='submit';send.disabled=true;
    reply.append(field,send);pop.append(reply);if(bridge)mentions(field);
    const go=async()=>{const value=field.value.trim();if(!value||saving)return;saving=true;send.disabled=true;try{if(await mutate('reply',n,{text:value}))pop.querySelector('.rv-reply textarea')?.focus({preventScroll:true});}finally{saving=false;}};
    on(reply,'submit',e=>{e.preventDefault();go();});on(field,'input',()=>{send.disabled=!field.value.trim();grow(field);});on(field,'keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();go();}});}
   const foot=make('p','J / K siguiente · Esc cierra');foot.className='rv-thread-foot';pop.append(foot);}
  function step(direction){const list=ordered().filter(n=>n.target&&(!n.resolved||showResolved));if(!list.length){toast(notes.length?'No hay comentarios abiertos.':'Aún no hay comentarios. Pulsa C para empezar.');return;}const i=active?list.indexOf(active):-1;openThread(list[i<0?(direction>0?0:list.length-1):(i+direction+list.length)%list.length]);}

  /* Crear: selección o punto → composer en el sitio. */
  // Con el portal, la identidad llega por el puente después de cargar: una C temprana espera a que llegue y entonces entra.
  let waiting=null;
  function hold(kind){clearTimeout(waiting?.timer);waiting={kind,timer:setTimeout(()=>{waiting=null;toast('La revisión aún no responde. Intenta de nuevo en un momento.');},6000)};}
  function resume(){if(!waiting)return;const {kind}=waiting;clearTimeout(waiting.timer);waiting=null;startComment(kind);}
  function deny(kind='comment'){if(bridge&&!remote){hold(kind);return;}if(bridge&&!remote?.author)bridge.identify?.();else toast('Tu acceso a esta revisión es de lectura.');}
  function choose(target,selection='',coords){if(!targetAt(target))return;if(!canCreate(choosingType)){if(!canCreate('comment')&&canCreate('note'))choosingType='note';else{deny();return;}}
   const page=target.closest('.pagina');let anchor=target;while(anchor&&(!anchor.id||addedIDs.has(anchor)))anchor=anchor.parentElement;
   const blockText=semanticText(target),quote=(selection||blockText||target.getAttribute('aria-label')||target.labels?.[0]?.textContent||target.tagName).trim().replace(/\s+/g,' ').slice(0,1200),r=target.getBoundingClientRect();
   const at=selection?blockText.indexOf(quote):-1,prefix=at>0?blockText.slice(Math.max(0,at-32),at):'',suffix=at>=0?blockText.slice(at+quote.length,at+quote.length+32):'';
   openComposer({target,tag:target.tagName,blockText,reference:anchor?.id||page?.id||'contenido',page:page?.querySelector('h1')?.textContent||document.title,section:target.closest('section')?.querySelector('h2,h3')?.textContent?.slice(0,300)||'',quote,prefix,suffix,text:'',x:coords&&r.width?Math.max(0,Math.min(1,(coords.x-r.left)/r.width)):.5,y:coords&&r.height?Math.max(0,Math.min(1,(coords.y-r.top)/r.height)):.5});}
  function openComposer(anchor){closeThread();setMode(false);if(!editor.open)returnFocus=document.activeElement;pending=anchor;
   const both=canCreate('comment')&&canCreate('note');privateButton.hidden=!both;setPrivate(choosingType==='note'||!canCreate('comment'));
   const short=anchor.quote.length>90?anchor.quote.slice(0,90)+'…':anchor.quote;quoteLine.textContent=short;quoteLine.hidden=!short;context.textContent=anchor.page+' · #'+anchor.reference+' · '+anchor.quote;
   nameInput.hidden=!!bridge||!!author;nameInput.value=author;input.value=draft&&draft.reference===anchor.reference&&draft.quote===anchor.quote?draft.text:'';composerError.hidden=true;
   editor.show();grow(input);saveButton.disabled=!input.value.trim();position();paint();(nameInput.hidden?input:nameInput).focus({preventScroll:true});}
  function closeComposer(restore=false){if(!editor.open)return;if(pending&&input.value.trim())draft={reference:pending.reference,quote:pending.quote,text:input.value};editor.close();pending=null;paint();if(restore)(returnFocus?.isConnected?returnFocus:modeButton).focus?.({preventScroll:true});}
  function startComment(kind='comment'){choosingType=kind;if(!canCreate(kind)){if(kind==='comment'&&canCreate('note'))choosingType='note';else{deny(kind);return;}}if(editor.open){closeComposer();return;}
   const selection=getSelection(),text=selection?.toString().trim(),node=selection?.anchorNode;if(text&&node){const target=targetAt(node);if(target?.closest('main')){choose(target,text);return;}}closeThread();setMode(!mode);}
  async function save(){if(saving||!pending)return;const text=input.value.trim();if(!text){input.focus();return;}
   if(!bridge&&!author){const name=nameInput.value.trim();if(!name){composerError.textContent='Escribe tu nombre para firmar el comentario.';composerError.hidden=false;nameInput.focus();return;}author=name;authorInput.value=name;try{storage?.setItem('nota-revision-autor',name);}catch{}}
   const a=pending;if(a.target&&!a.target.id){let id;do{id='nota-revision-bloque-'+(++serial);}while(document.getElementById(id));addedIDs.add(a.target);a.target.id=id;}
   const anchor={reference:a.reference,tag:a.tag,text:a.blockText,quote:a.quote,page:a.page.slice(0,300),section:a.section||'',x:a.x,y:a.y};if(a.prefix)anchor.prefix=a.prefix.slice(-300);if(a.suffix)anchor.suffix=a.suffix.slice(0,300);
   const before=new Set(notes.map(n=>n.id));saving=true;saveButton.disabled=true;let saved;try{saved=await mutate('create',null,{text,anchor,entry_type:isPrivate()?'note':'comment',session:''});}finally{saving=false;saveButton.disabled=!input.value.trim();}if(!saved)return;
   draft=null;input.value='';closeComposer(true);const created=notes.find(n=>!before.has(n.id));if(created){created.marker.classList.add('rv-nuevo');setTimeout(()=>created.marker.classList.remove('rv-nuevo'),1400);}}
  listen(form,'submit',e=>{e.preventDefault();save();});listen(saveButton,'click',save);listen(cancelButton,'click',()=>closeComposer(true));
  sendOnEnter(input,save);listen(input,'input',()=>{saveButton.disabled=!input.value.trim();composerError.hidden=true;position();});
  listen(nameInput,'keydown',e=>{if(e.key==='Enter'){e.preventDefault();input.focus();}});

  /* Entradas: barra, teclado, clic en modo pin, menú contextual y pulsación larga. */
  [modeButton,el.querySelector('[data-revision-modo]')].forEach(b=>listen(b,'click',()=>startComment('comment')));listen(noteButton,'click',()=>startComment('note'));
  [listButton,el.querySelector('[data-revision-lista]')].forEach(b=>listen(b,'click',()=>{setMode(false);closeComposer();closeThread();render();panel.showModal();}));
  listen(resolvedButton,'click',()=>toggleResolved());listen(orphanButton,'click',()=>{const lost=notes.filter(n=>!n.target&&!n.resolved);openThread(lost[0],{group:lost});});listen(agentButton,'click',()=>copyPrompt('open'));
  listen(document,'bottifact:review-action',e=>{const name=e.detail?.name||e.detail;({comment:()=>startComment('comment'),note:()=>startComment('note'),list:()=>listButton.click(),next:()=>step(1),previous:()=>step(-1),resolved:()=>toggleResolved(),agent:()=>copyPrompt('open'),orphans:()=>orphanButton.click()})[name]?.();});
  listen(document,'click',e=>{if(suppressClick&&Date.now()<suppressClick){e.preventDefault();e.stopImmediatePropagation();suppressClick=0;return;}if(!mode)return;const target=targetAt(e.target);if(!target)return;e.preventDefault();e.stopImmediatePropagation();choose(target,'',{x:e.clientX,y:e.clientY});},{capture:true});
  const typing=t=>!!t?.closest?.('input,textarea,select,[contenteditable]:not([contenteditable="false"])')||!!t?.isContentEditable;
  listen(document,'keydown',e=>{
   if(mode&&e.key==='Enter'&&focusTargets.has(e.target)){e.preventDefault();choose(e.target);return;}
   if(e.key==='Escape'){if(pop.contains(e.target)&&pop.querySelector('.rv-more[open]')){e.preventDefault();pop.querySelector('.rv-more').open=false;return;}if(mode||editor.open||active){e.preventDefault();const wasMode=mode;setMode(false);closeComposer(!wasMode);closeThread(true);}return;}
   if(e.defaultPrevented||e.metaKey||e.ctrlKey||e.altKey||e.isComposing||typing(e.target)||panel.open)return;
   const key=e.key.toLowerCase();if(key==='c'){e.preventDefault();startComment(e.shiftKey?'note':'comment');}else if((key==='j'||key==='k')&&!e.shiftKey&&notes.length){e.preventDefault();step(key==='j'?1:-1);}});
  listen(document,'pointerdown',e=>{if(e.target.closest?.('.revision-ui'))return;if(active&&!pop.contains(e.target))closeThread();if(editor.open&&!editor.contains(e.target)&&!mode)closeComposer();});
  let press=null;const cancelPress=()=>{if(press){clearTimeout(press.timer);press=null;}};
  listen(document,'pointerdown',e=>{if(e.pointerType!=='touch'||mode||editor.open)return;const target=targetAt(e.target);if(!target||e.target.closest('a,button,input,textarea,select,[contenteditable],summary,label'))return;const start={x:e.clientX,y:e.clientY};press={start,timer:setTimeout(()=>{press=null;if(!canCreate('comment')&&!canCreate('note'))return;const text=getSelection()?.toString().trim()||'';suppressClick=Date.now()+600;navigator.vibrate?.(8);choosingType=canCreate('comment')?'comment':'note';choose(target,text&&target.contains(getSelection().anchorNode)?text:'',start);},520)};},{passive:true});
  listen(document,'pointermove',e=>{if(press&&Math.hypot(e.clientX-press.start.x,e.clientY-press.start.y)>10)cancelPress();},{passive:true});listen(document,'pointerup',cancelPress);listen(document,'pointercancel',cancelPress);
  const contextMenu=make('div','');contextMenu.className='review-context-menu revision-ui';contextMenu.hidden=true;contextMenu.setAttribute('role','menu');contextMenu.setAttribute('aria-label','Acciones del punto');
  const contextAction=make('button','Comentar aquí');contextAction.type='button';contextAction.setAttribute('role','menuitem');contextMenu.append(contextAction);document.body.append(contextMenu);let contextPoint=null,contextReturn=null;
  function dismissContext(restore=false){contextMenu.hidden=true;if(restore)contextReturn?.focus?.({preventScroll:true});contextPoint=null;}
  listen(contextAction,'click',()=>{const p=contextPoint;dismissContext();if(!p)return;choosingType=canCreate('comment')?'comment':'note';choose(p.target,'',p.coords);});
  function showContext(e){if(e.shiftKey&&e.type==='contextmenu')return;const target=targetAt(e.target);if(!target||e.target.closest('a,button,input,textarea,select,[contenteditable],pre,code')||getSelection()?.toString().trim())return;
   if(!canCreate('comment')&&!canCreate('note'))return;if(press){e.preventDefault();return;}
   cancelPress();e.preventDefault();dismissContext();contextReturn=document.activeElement;const r=target.getBoundingClientRect(),keyboard=e.type==='keydown'||(!e.clientX&&!e.clientY);const x=keyboard?r.left+r.width/2:e.clientX,y=keyboard?r.top+r.height/2:e.clientY;contextPoint={target,coords:{x,y}};contextAction.textContent=canCreate('comment')?'Comentar aquí · C':'Añadir nota privada aquí';contextMenu.hidden=false;const m=contextMenu.getBoundingClientRect();contextMenu.style.left=Math.max(8,Math.min(innerWidth-m.width-8,x))+'px';contextMenu.style.top=Math.max(8,Math.min(innerHeight-m.height-8,y))+'px';contextAction.focus();}
  listen(document,'contextmenu',showContext);listen(document,'keydown',e=>{if(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10'))showContext(e);if(!contextMenu.hidden&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();dismissContext(true);}if(!contextMenu.hidden&&e.key==='Tab')dismissContext();},{capture:true});
  listen(document,'pointerdown',e=>{if(!contextMenu.contains(e.target))dismissContext();});listen(window,'scroll',()=>dismissContext(),{capture:true,passive:true});listen(window,'resize',()=>dismissContext());
  const newComment=make('button','Añadir comentario · C');newComment.type='button';newComment.className='review-new-comment';toolbar.prepend(newComment);listen(newComment,'click',()=>{panel.close();startComment(canCreate('comment')?'comment':'note');});
  listen(document,'nota:pagina',()=>{setMode(false);closeComposer();closeThread();position();});listen(window,'scroll',position,{capture:true,passive:true});listen(window,'resize',position);if(globalThis.visualViewport){listen(visualViewport,'resize',position);listen(visualViewport,'scroll',position);}
  const resize=new ResizeObserver(position);resize.observe(document.querySelector('main')||document.body);resize.observe(editor);resize.observe(pop);
  listen(panel.querySelector('[data-revision-cerrar]'),'click',()=>panel.close());
  listen(document,'bottifact:focus-thread',event=>{const note=notes.find(n=>n.id===event.detail);if(!note){pendingFocus=event.detail;return;}if(note.resolved&&!showResolved)toggleResolved(true);openThread(note,{focusReply:true});});let pendingFocus=null;
  hydrate();if(bridge)unsubscribe=bridge.subscribe(value=>{try{remote=value;noteButton.hidden=true;copyAll.hidden=copyOpen.hidden=!value.verified;authorInput.value=value.author||'';store=NotaRevisionStore.create(documentId);store.importData(value.snapshot);hydrate();feedback.textContent='Comentarios guardados. '+(value.verified?'Identidad verificada.':'Nombre declarado.');if(pendingFocus){const id=pendingFocus;pendingFocus=null;document.dispatchEvent(new CustomEvent('bottifact:focus-thread',{detail:id}));}resume();}catch(e){status.textContent=e.message;}});
  const instance={exportData:()=>store.exportData(),importData:value=>{if(bridge)throw Error('La importación de archivos locales al portal todavía no está disponible.');const count=store.importData(value);hydrate();return count;},get comments(){return notes.map(({id,text,quote,page,reference,x,y,resolved,replies,assignee,moved,target})=>({id,text,quote,page,reference,x,y,resolved,replies,assignee,moved,located:!!target}));},
   openThread:id=>openThread(notes.find(n=>n.id===id)),destroy(){unsubscribe?.();clearTimeout(waiting?.timer);waiting=null;setMode(false);abort.abort();rowsAbort.abort();threadAbort.abort();resize.disconnect();cancelPress();clearTimeout(toastTimer);if(canHighlight){CSS.highlights.delete('revision-cita');CSS.highlights.delete('revision-cita-activa');}contextMenu.remove();editor.close();panel.close();bar.remove();layer.remove();pop.remove();peek.remove();toastBox.remove();toolbar.remove();editor.innerHTML=originalEditor;editor.classList.remove('rv-composer');delete editor.dataset.kind;promptContainer.append(promptPre);promptDetails.remove();panel.classList.remove('revision-panel-v2');addedIDs.forEach(n=>n.removeAttribute('id'));el.append(editor,panel);status.textContent=originalStatus;prompt.textContent=originalPrompt;list.replaceChildren();instances.delete(el);}};instances.set(el,instance);return instance;
 });}window.NotaRevision={init,get:el=>instances.get(el)};init();
})();
