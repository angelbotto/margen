import {beforeEach, afterEach, expect, it, vi} from 'vitest';
import {readFileSync} from 'node:fs';
const source=readFileSync('packages/core/components/review.js','utf8');
const markup=readFileSync('packages/core/recipes/review/example.html','utf8');
let instance:any;
const rect=(left:number,top:number,width:number,height:number)=>({x:left,y:top,left,top,width,height,right:left+width,bottom:top+height,toJSON(){return {};}});
beforeEach(()=>{
  localStorage.clear();
  document.body.innerHTML='<main><section id="evidence"><h2>Evidence</h2><p id="claim">Three deliveries need review.</p><p id="second">Costs rose in March.</p></section>'+markup+'</main>';
  Object.defineProperty(window,'visualViewport',{configurable:true,value:null});
  vi.stubGlobal('ResizeObserver',class {observe(){} disconnect(){}});
  HTMLElement.prototype.scrollIntoView=vi.fn();
  HTMLDialogElement.prototype.show=function(){this.open=true;};
  HTMLDialogElement.prototype.showModal=function(){this.open=true;};
  HTMLDialogElement.prototype.close=function(){this.open=false;};
  vi.spyOn(HTMLElement.prototype,'getClientRects').mockReturnValue([rect(0,0,100,20)] as any);
  delete (window as any).BottifactReviewBridge;
});
afterEach(()=>{instance?.destroy();instance=null;vi.unstubAllGlobals();vi.restoreAllMocks();vi.useRealTimers();});
function mount(){window.eval(source);instance=(window as any).NotaRevision.get(document.querySelector('[data-revision]'));}
const editor=()=>document.querySelector('[data-revision-editor]') as HTMLDialogElement;
const draft=()=>editor().querySelector('textarea')!;
const thread=()=>document.querySelector('.rv-thread') as HTMLElement;
const key=(k:string,target:EventTarget=document.body,init:KeyboardEventInit={})=>target.dispatchEvent(new KeyboardEvent('keydown',{key:k,bubbles:true,cancelable:true,...init}));
function open(id='claim'){key('c');(document.getElementById(id) as HTMLElement).click();}
async function write(text:string,init:KeyboardEventInit={}){draft().value=text;draft().dispatchEvent(new Event('input'));key('Enter',draft(),init);await vi.waitFor(()=>expect(editor().open).toBe(false));}
function visible(id:string){(document.getElementById(id) as HTMLElement).getBoundingClientRect=()=>rect(100,100,200,100) as any;window.dispatchEvent(new Event('resize'));}
function pins(){return [...document.querySelectorAll('.revision-marca')].filter(n=>!(n as HTMLElement).hidden) as HTMLElement[];}

it('C opens pin mode and a minimal composer that sends with Enter',async()=>{
  mount();open();
  expect(editor().open).toBe(true);
  expect(editor().querySelector('select')).toBeNull();
  expect(editor().querySelector('.revision-session')).toBeNull();
  expect(editor().querySelector('.rv-compose-name')?.hasAttribute('hidden')).toBe(false);
  (editor().querySelector('.rv-compose-name') as HTMLInputElement).value='Ana';
  await write('Check the exception source.');
  expect(instance.exportData().events[0]).toMatchObject({author:'Ana',entry_type:'comment',text:'Check the exception source.',anchor:{reference:'claim',text:'Three deliveries need review.'}});
  open('second');expect(editor().querySelector('.rv-compose-name')?.hasAttribute('hidden')).toBe(true);
});
it('comments on selected text with its surrounding context and keeps a private note private',async()=>{
  localStorage.setItem('nota-revision-autor','Ana');mount();
  const text=document.querySelector('#claim')!.firstChild!;const range=document.createRange();range.setStart(text,6);range.setEnd(text,16);getSelection()!.removeAllRanges();getSelection()!.addRange(range);
  key('c');expect(editor().open).toBe(true);
  expect(editor().querySelector('.rv-compose-quote')?.textContent).toBe('deliveries');
  (editor().querySelector('.rv-private') as HTMLElement).click();
  await write('Only for me.');
  expect(instance.exportData().events[0]).toMatchObject({entry_type:'note',anchor:{quote:'deliveries',prefix:'Three ',suffix:' need review.'}});
});
it('ignores C while typing in a field',()=>{
  document.querySelector('#evidence')!.insertAdjacentHTML('beforeend','<input id="field">');mount();
  key('c',document.getElementById('field')!);
  expect(document.documentElement.hasAttribute('data-revisando')).toBe(false);
});
it('opens the thread beside its pin, replies with Enter and clears it when done',async()=>{
  localStorage.setItem('nota-revision-autor','Ana');mount();open();await write('First point');visible('claim');
  pins()[0].click();
  expect(thread().hidden).toBe(false);
  expect((document.querySelector('[data-revision-panel]') as HTMLDialogElement).open).toBeFalsy();
  expect(thread().querySelector('.rv-text')?.textContent).toBe('First point');
  const reply=thread().querySelector('.rv-reply textarea') as HTMLTextAreaElement;reply.value='Added the source.';reply.dispatchEvent(new Event('input'));key('Enter',reply);
  await vi.waitFor(()=>expect(thread().querySelectorAll('.rv-message')).toHaveLength(2));
  (thread().querySelector('.rv-done') as HTMLElement).click();
  await vi.waitFor(()=>expect(thread().hidden).toBe(true));
  expect(pins()).toHaveLength(0);
  const resolved=document.querySelector('.rv-bar-resolved') as HTMLElement;expect(resolved.hidden).toBe(false);
  resolved.click();expect(pins()).toHaveLength(1);expect(pins()[0].hasAttribute('data-resuelto')).toBe(true);
});
it('retains a failed shared draft and its context for retry',async()=>{
  const commit=vi.fn().mockRejectedValue(new Error('Connection unavailable'));
  (window as any).BottifactReviewBridge={commit,subscribe:(fn:any)=>{fn({author:'Reviewer',actor:'r',verified:true,permissions:{comment:true,edit:true},snapshot:{format:'nota-revision',version:2,document:document.title+'@'+location.pathname,events:[]}});return ()=>{};}};
  mount();open();
  draft().value='Keep this draft.';key('Enter',draft());
  await vi.waitFor(()=>expect(commit).toHaveBeenCalledOnce());
  expect(editor().open).toBe(true);expect(draft().value).toBe('Keep this draft.');
  expect(editor().querySelector('.rv-compose-error')?.textContent).toContain('Connection unavailable');
});
it('suggests collaborators after @ and inserts the address that notifies them',()=>{
  (window as any).BottifactReviewBridge={commit:vi.fn(),subscribe:(fn:any)=>{fn({author:'Reviewer',actor:'r',verified:true,people:[{name:'Owner Person',email:'owner@example.com'},{name:'Other',email:'other@example.com'}],permissions:{comment:true,edit:true},snapshot:{format:'nota-revision',version:2,document:document.title+'@'+location.pathname,events:[]}});return ()=>{};}};
  mount();open();
  draft().value='Ask @own';draft().selectionStart=draft().selectionEnd=8;draft().dispatchEvent(new Event('input'));
  const list=editor().querySelector('.rv-mentions') as HTMLElement;expect(list.hidden).toBe(false);expect(list.querySelectorAll('li')).toHaveLength(1);
  key('Enter',draft());
  expect(draft().value).toBe('Ask @owner@example.com ');expect(editor().open).toBe(true);
});
it('can be destroyed and mounted again without duplicating the composer',()=>{
  mount();instance.destroy();
  instance=(window as any).NotaRevision.init()[0];open();
  expect(document.querySelectorAll('.rv-compose-row')).toHaveLength(1);
  expect(document.querySelectorAll('[data-revision-cancelar]')).toHaveLength(1);
  expect(document.querySelectorAll('.rv-thread')).toHaveLength(1);
  expect(editor().open).toBe(true);
});
it('groups overlapping pins, steps through them and publishes the open count',async()=>{
  const counts:number[]=[];const receive=(e:any)=>counts.push(e.detail.open);document.addEventListener('bottifact:review-count',receive);
  localStorage.setItem('nota-revision-autor','Ana');mount();
  for(const text of ['First point','Second point']){open();await write(text);}
  visible('claim');
  expect(pins()).toHaveLength(1);expect(pins()[0].textContent).toBe('2');
  pins()[0].click();expect(thread().querySelector('.rv-thread-nav')?.textContent).toContain('1/2');
  (thread().querySelector('.rv-thread-nav button:last-child') as HTMLElement).click();
  expect(thread().querySelector('.rv-text')?.textContent).toBe('Second point');
  expect(counts.at(-1)).toBe(2);
  document.removeEventListener('bottifact:review-count',receive);
});
it('J and K walk the open threads in document order',async()=>{
  localStorage.setItem('nota-revision-autor','Ana');mount();
  open('second');await write('Later block');open('claim');await write('Earlier block');
  key('j');expect(thread().querySelector('.rv-text')?.textContent).toBe('Earlier block');
  key('j');expect(thread().querySelector('.rv-text')?.textContent).toBe('Later block');
  key('k');expect(thread().querySelector('.rv-text')?.textContent).toBe('Earlier block');
  key('Escape');expect(thread().hidden).toBe(true);
});
it('follows edited text to the closest block and keeps removed points reachable',async()=>{
  localStorage.setItem('nota-revision-autor','Ana');mount();open();await write('Watch this number');open('second');await write('Check March');
  instance.destroy();
  document.getElementById('claim')!.textContent='Three deliveries still need review.';document.getElementById('second')!.remove();
  instance=(window as any).NotaRevision.init()[0];
  const [moved,lost]=instance.comments;
  expect(moved).toMatchObject({located:true,moved:true});expect(lost).toMatchObject({located:false});
  const orphans=document.querySelector('.rv-bar-orphans') as HTMLElement;expect(orphans.hidden).toBe(false);
  orphans.click();expect(thread().textContent).toContain('ya no existe');
});
it.each([
 ['image','<img id="surface" alt="Delivery exception evidence" src="data:image/svg+xml,%3Csvg/%3E">','IMG','Delivery exception evidence'],
 ['cell','<table><tbody><tr><td id="surface">Delivered · 12 packages</td></tr></tbody></table>','TD','Delivered · 12 packages'],
 ['chart','<svg id="surface" aria-label="Volume by week"><path d="M0 0h10"/></svg>','svg','Volume by week'],
 ['card','<div id="surface">Nested detail card</div>','DIV','Nested detail card'],
 ['canvas','<canvas id="surface" aria-label="Fleet positions"></canvas>','CANVAS','Fleet positions'],
])('anchors a comment to the %s itself and restores it after remount',async(_name,html,tag,text)=>{
 document.querySelector('#evidence')!.insertAdjacentHTML('beforeend',html);localStorage.setItem('nota-revision-autor','Ana');mount();
 key('c');
 const surface=document.querySelector('#surface')!;
 surface.getClientRects=()=>[{width:100,height:100}] as any;
 surface.getBoundingClientRect=()=>rect(20,30,100,100) as any;
 (surface.querySelector('path')||surface).dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:45,clientY:105}));
 expect(editor().open).toBe(true);
 await write('Review this exact surface.');
 expect(instance.exportData().events[0].anchor).toMatchObject({reference:'surface',tag,text,quote:text,x:.25,y:.75});
 instance.destroy();instance=(window as any).NotaRevision.init()[0];
 expect(instance.comments[0]).toMatchObject({located:true,moved:false});
});
it('opens the composer on a long press with touch',()=>{
 vi.useFakeTimers();mount();
 const claim=document.getElementById('claim')!;const down=new MouseEvent('pointerdown',{bubbles:true,clientX:10,clientY:10});Object.defineProperty(down,'pointerType',{value:'touch'});
 claim.dispatchEvent(down);vi.advanceTimersByTime(600);
 expect(editor().open).toBe(true);
});
it('sends pending comments to the clipboard for an agent',async()=>{
 const writeText=vi.fn().mockResolvedValue(undefined);Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText}});
 localStorage.setItem('nota-revision-autor','Ana');mount();open();await write('Fix this');
 const agent=document.querySelector('.rv-bar-agent') as HTMLElement;expect(agent.hidden).toBe(false);agent.click();
 await vi.waitFor(()=>expect(writeText).toHaveBeenCalledOnce());
 expect(writeText.mock.calls[0][0]).toContain('Ajuste: Fix this');
 expect(document.querySelector('.rv-toast')?.textContent).toContain('1 pendiente copiado');
});
it('offers a contextual action on content while keeping native link, selection and form menus',()=>{
 document.querySelector('#evidence')!.insertAdjacentHTML('beforeend','<a id="link" href="#">Link</a><input id="field">');mount();
 const event=new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:30,clientY:40});document.querySelector('#claim')!.dispatchEvent(event);
 expect(event.defaultPrevented).toBe(true);expect((document.querySelector('.review-context-menu') as HTMLElement).hidden).toBe(false);
 (document.querySelector('.review-context-menu button') as HTMLElement).click();expect(editor().open).toBe(true);
 for(const id of ['link','field']){const native=new MouseEvent('contextmenu',{bubbles:true,cancelable:true});document.getElementById(id)!.dispatchEvent(native);expect(native.defaultPrevented).toBe(false);}
 const shifted=new MouseEvent('contextmenu',{bubbles:true,cancelable:true,shiftKey:true});document.querySelector('#claim')!.dispatchEvent(shifted);expect(shifted.defaultPrevented).toBe(false);
});
it('does not offer context creation before permissions arrive or to an unverified read-only reader',()=>{
 let receive:any;(window as any).BottifactReviewBridge={subscribe:(fn:any)=>{receive=fn;return ()=>{};},identify:vi.fn()};mount();
 function check(){const event=new MouseEvent('contextmenu',{bubbles:true,cancelable:true});document.querySelector('#claim')!.dispatchEvent(event);expect(event.defaultPrevented).toBe(false);}
 check();receive({author:'Guest',verified:false,permissions:{comment:false},snapshot:instance.exportData()});check();
});
it('supports the keyboard context menu and restores focus on Escape',()=>{
 mount();const target=document.querySelector('#claim') as HTMLElement;target.tabIndex=0;target.focus();
 target.dispatchEvent(new KeyboardEvent('keydown',{key:'F10',shiftKey:true,bubbles:true,cancelable:true}));
 expect(document.activeElement).toBe(document.querySelector('.review-context-menu button'));
 document.activeElement!.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
 expect((document.querySelector('.review-context-menu') as HTMLElement).hidden).toBe(true);expect(document.activeElement).toBe(target);
});
it('names the recorded author, not the viewer, on shared threads and agent entries',()=>{
  const doc=document.title+'@'+location.pathname,anchor={reference:'claim',tag:'P',text:'Three deliveries need review.',quote:'Three',page:'Doc',x:.5,y:.5};
  const events=[{id:'a1',thread:'a1',kind:'create',author:'Alice Ruiz',actor:'alice',verified:true,time:1,version:'v',text:'Alice point',entry_type:'comment',anchor},
    {id:'b1',thread:'a1',kind:'reply',author:'Bob Pérez',actor:'bob',verified:true,time:2,version:'v',text:'Bob reply'},
    {id:'g1',thread:'g1',kind:'create',author:'Ángel Botto',actor:'owner',verified:true,agent:'Codex',time:3,version:'v',text:'Agent point',entry_type:'comment',anchor:{...anchor,x:.9}}];
  (window as any).BottifactReviewBridge={commit:vi.fn(),subscribe:(fn:any)=>{fn({author:'Ángel Botto',actor:'owner',verified:true,permissions:{comment:true,edit:true},snapshot:{format:'nota-revision',version:2,document:doc,events}});return ()=>{};}};
  mount();
  instance.openThread('a1');
  const names=[...thread().querySelectorAll('.rv-message-head')].map(n=>n.textContent);
  expect(names[0]).toMatch(/^Alice Ruiz.*correo verificado/);expect(names[1]).toMatch(/^Bob Pérez.*correo verificado/);
  (thread().querySelector('.rv-more summary') as HTMLElement)?.click();
  expect([...thread().querySelectorAll('.rv-more-menu button')].some(b=>b.textContent==='Editar')).toBe(false);
  instance.openThread('g1');
  expect(thread().querySelector('.rv-message-head')!.textContent).toMatch(/^Codex \(agente de Ángel Botto\).*conexión de agente/);
  expect([...thread().querySelectorAll('.rv-more-menu button')].some(b=>b.textContent==='Editar')).toBe(true);
  expect(document.querySelector('[data-revision-prompt]')!.textContent).toContain('Autor: Codex (agente de Ángel Botto)');
});

it('validates imported agent labels and keeps local identity explicitly declared',async()=>{
 localStorage.setItem('nota-revision-autor','Ana');mount();open();await write('Local note');
 const original=instance.exportData().events[0],validate=(window as any).NotaRevisionStore.validate;
 for(const agent of [4,{},'','x'.repeat(81)])expect(()=>validate({...original,agent})).toThrow('Identidad de agente inválida');
 expect(validate({...original,agent:'Analista ñ'}).agent).toBe('Analista ñ');
 instance.openThread(original.thread);expect(thread().querySelector('.rv-message-head')!.textContent).toMatch(/^Ana/);
});

it('limits Edit to the thread author and displays the provenance of the current text',()=>{
 const doc=document.title+'@'+location.pathname,anchor={reference:'claim',tag:'P',text:'Three deliveries need review.',quote:'Three',page:'Doc',x:.5,y:.5};
 const events=[{id:'alice-note',thread:'alice-note',kind:'create',author:'Alice',actor:'alice',verified:true,time:1,text:'Original',anchor},
 {id:'agent-edit',thread:'alice-note',kind:'edit',author:'Alice',actor:'alice',agent:'Codex',verified:true,time:2,text:'Agent revision'}];
 (window as any).BottifactReviewBridge={subscribe:(fn:any)=>{fn({author:'Owner',actor:'owner',verified:true,permissions:{comment:true,edit:true},snapshot:{format:'nota-revision',version:2,document:doc,events}});return ()=>{};}};
 mount();instance.openThread('alice-note');
 expect(thread().textContent).toContain('editado por Codex (agente de Alice)');
 expect(thread().querySelector('.rv-text')!.textContent).toBe('Agent revision');
 expect([...thread().querySelectorAll('.rv-more-menu button')].some(b=>b.textContent==='Editar')).toBe(false);
 expect(thread().querySelector('.rv-done')).not.toBeNull();
});
