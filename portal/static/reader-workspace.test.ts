import {beforeEach,expect,it,vi} from 'vitest';
import {readFileSync} from 'node:fs';
beforeEach(()=>{window.eval(readFileSync('portal/static/review-identity.js','utf8'));document.body.innerHTML='<div id="reader-dock"></div>';localStorage.clear();window.eval(readFileSync(process.cwd()+'/portal/static/reader-workspace.js','utf8'));Object.assign(HTMLDialogElement.prototype,{showModal(){this.open=true;},close(){this.open=false;this.dispatchEvent(new Event('close'));}});});
function setup(owner=false){const share=vi.fn(),copy=vi.fn().mockResolvedValue(true),manage=vi.fn(),current={id:'a',owner:'owner',permissions:{manage:owner}};const api=vi.fn().mockResolvedValue({items:[]});const instance=(window as any).BottifactReaderWorkspace.create({api,current:()=>current,user:()=>({id:owner?'owner':'reader',verified:true}),share,copy,manage,comment:vi.fn(),refresh:vi.fn()});return {instance,share,copy,manage,api};}
it('gives readers copy-link sharing without permission management',async()=>{const {instance,share,copy}=setup();await instance.handle('action',{name:'share'});expect(share).not.toHaveBeenCalled();const b=[...document.querySelectorAll('button')].find(b=>b.textContent==='Copiar enlace')!;b.click();await Promise.resolve();expect(copy).toHaveBeenCalled();await expect(instance.handle('action',{name:'manage'})).rejects.toThrow();});
it('uses owner sharing',async()=>{const {instance,share}=setup(true);await instance.handle('action',{name:'share'});expect(share).toHaveBeenCalledWith('a');});
it('keeps preferences in the account: loads them once, merges what the reader changes and writes once',async()=>{
 vi.useFakeTimers();
 const api=vi.fn().mockResolvedValueOnce({preferences:{size:'l',theme:'sea'}}).mockResolvedValue({}),refresh=vi.fn();
 const instance=(window as any).BottifactReaderWorkspace.create({api,current:()=>({id:'a',owner:'o'}),user:()=>({id:'r',verified:true}),refresh});
 expect(instance.settings().preferences).toBeNull();
 await vi.waitFor(()=>expect(refresh).toHaveBeenCalledOnce());
 expect(instance.settings().preferences).toEqual({size:'l',theme:'sea'});
 const first=instance.handle('preferences',{leading:'loose',token:'not-a-preference'}),second=instance.handle('preferences',{contrast:'high',size:'huge'});
 await vi.advanceTimersByTimeAsync(400);
 await expect(Promise.all([first,second])).resolves.toEqual([{ok:true},{ok:true}]);
 const writes=api.mock.calls.filter(c=>c[1]?.method==='PUT');
 expect(writes).toHaveLength(1);
 expect(writes[0][1].headers).toEqual({'X-Margen-Reader-Action':'1'});
 expect(JSON.parse(writes[0][1].body)).toEqual({preferences:{size:'l',theme:'sea',leading:'loose',contrast:'high'}});
 expect(localStorage.length).toBe(0);
 vi.useRealTimers();
});
it('keeps guest preferences in this browser for every document',async()=>{
 const instance=(window as any).BottifactReaderWorkspace.create({api:vi.fn(),current:()=>({id:'a',owner:'o'}),user:()=>null});
 await instance.handle('preferences',{theme:'linear',mode:'dark',sound:true,volume:.4,size:'s'});
 expect(JSON.parse(localStorage.getItem('margen-reader:anonymous')!)).toEqual({theme:'linear',mode:'dark',sound:true,volume:.4,size:'s'});
 const other=(window as any).BottifactReaderWorkspace.create({api:vi.fn(),current:()=>({id:'b',owner:'o'}),user:()=>null});
 expect(other.settings().preferences.size).toBe('s');
});
it('does not overwrite the account when its preferences could not be loaded',async()=>{
 vi.useFakeTimers();
 const api=vi.fn().mockRejectedValueOnce(Error('offline')).mockResolvedValue({});
 const instance=(window as any).BottifactReaderWorkspace.create({api,current:()=>({id:'a',owner:'o'}),user:()=>({id:'r',verified:true}),refresh:vi.fn()});
 instance.settings();
 const change=instance.handle('preferences',{size:'xl'});const settled=expect(change).rejects.toThrow('sólo para esta lectura');
 await vi.advanceTimersByTimeAsync(400);await settled;
 expect(api.mock.calls.some(c=>c[1]?.method==='PUT')).toBe(false);
 vi.useRealTimers();
});
it('renders reader activity without inventing missing uniques or interpreting names as HTML',async()=>{
  const {instance,api}=setup(true);
  api.mockResolvedValue({visible:true,owner:true,shared:false,enabled:true,views:12,visitors:null,source:'margen',since:'2026-09-01',until:'2026-09-30',comments:1,messages:2,participant_count:1,participants:[{name:'<img src=x onerror=alert(1)>',verified:false}]});
  await instance.handle('action',{name:'activity'});
  expect(document.querySelectorAll('.activity-metrics dd')[1].textContent).toBe('—');
  expect(document.querySelector('.activity-people img')).toBeNull();
  expect(document.querySelector('.activity-people')!.textContent).toContain('<img');
  expect(document.querySelector('input[type=checkbox]')).not.toBeNull();
});
it('does not show owner controls or hidden activity to readers',async()=>{
  const {instance,api}=setup(); api.mockResolvedValue({visible:false});
  await instance.handle('action',{name:'activity'});
  expect(document.querySelector('.activity-metrics')).toBeNull();
  expect(document.querySelector('input[type=checkbox]')).toBeNull();
  expect(document.body.textContent).toContain('no ha compartido');
});
it('only the owner can invoke editor or history through the artifact bridge',async()=>{
 const reader=setup();await expect(reader.instance.handle('action',{name:'edit'})).rejects.toThrow('Sólo el creador');await expect(reader.instance.handle('action',{name:'history'})).rejects.toThrow('Sólo el creador');
 const edit=vi.fn(),history=vi.fn();const instance=(window as any).BottifactReaderWorkspace.create({api:vi.fn(),current:()=>({id:'a',owner:'owner'}),user:()=>({id:'owner'}),edit,history});await instance.handle('action',{name:'edit'});await instance.handle('action',{name:'history'});expect(edit).toHaveBeenCalledOnce();expect(history).toHaveBeenCalledOnce();
});

it('does not project a legacy foreign edit as the original author in fallback review',async()=>{
 const events=[{id:'c',thread:'c',kind:'create',actor:'a',author:'Ana',verified:true,text:'Original de Ana',anchor:{quote:'Cita'}},
  {id:'e',thread:'c',kind:'edit',actor:'b',author:'Luis',verified:true,text:'Palabras ajenas'}];
 const instance=(window as any).BottifactReaderWorkspace.create({api:vi.fn(),current:()=>({id:'a',owner:'owner'}),user:()=>({id:'owner'}),refresh:async()=>({snapshot:{events},permissions:{comment:false},verified:true})});
 await instance.handle('action',{name:'review'});
 expect(document.querySelector('.workbench-body')!.textContent).toContain('Original de Ana');
 expect(document.querySelector('.workbench-body')!.textContent).not.toContain('Palabras ajenas');
});
