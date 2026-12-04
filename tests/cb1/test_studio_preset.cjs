const assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm');
const source=fs.readFileSync(process.argv[2],'utf8');
const handlers=source.slice(source.indexOf('  async function preset('),source.indexOf('  function queuePreview('));
const format=source.slice(source.indexOf('  function sliderReadout('),source.indexOf('  const graphNits='));
const transitions=source.slice(source.indexOf('  function nextNits('),source.indexOf('  function selectedProfile('));
// Run the actual editor handlers, controlling native API response order.
function fixture(){
 const events={},requests=[],selectors={shadow:{value:'default'},highlight:{value:'default'}};
 const readouts=new Map();
 const a={shadowPreset:'default',shadowStrength:.25,shadowRelative:true,shadowTransition:.1,highlightPreset:'default',highlightStrength:.2,highlightRelative:true,highlightTransition:.65};
 const ctx={draft:{advanced:a,targetNits:1000},page:'editor',circuitSwitching:false,selectedSlot:0,draftVersion:0,levels:{black:0,white:203,peak:1000},dirtyCount:0,
  pendingPresets:{},renderQuick(){},renderTweaks(){},renderLive(){},currentRef(){return ctx.levels;},markDirty(){ctx.draftVersion++;ctx.dirtyCount++},
  handle:fn=>fn,$:id=>{
   if(id==='quick-controls')return {addEventListener:(name,fn)=>events[name]=fn,querySelector:s=>selectors[s.includes('shadow')?'shadow':'highlight']};
   if(!readouts.has(id))readouts.set(id,{setAttribute(key,value){this[key]=value;}});
   return readouts.get(id);
  },
  api:(op,args)=>new Promise((resolve,reject)=>requests.push({args,resolve:(v)=>resolve({advanced:v}),reject}))};
 vm.createContext(ctx);
 // Helpers live directly before the preset handler in production.
 const start=source.indexOf('  function pendingPreset(');
 const end=source.indexOf('  async function preset(');
 if(start>=0&&start<end)vm.runInContext(source.slice(start,end),ctx);
 vm.runInContext(format+transitions+handlers+'\nthis.preset=preset;this.quickChange=quickChange;this.addQuick=addQuick;this.presetPending=presetPending;',ctx);
 const result=(s,h)=>({...a,shadowPreset:s,highlightPreset:h,shadowStrength:.33,highlightStrength:.42});
 const change=(dataset,value)=>events.change({target:{dataset,value}});
 return {ctx,requests,selectors,result,change,readouts};
}
(async()=>{
 for(const group of ['shadow','highlight']){
  const f=fixture();f.ctx.levels={};
  const before=JSON.stringify(f.ctx.draft);
  await f.change({transitionMode:group},'nits');
  assert.equal(JSON.stringify(f.ctx.draft),before);assert.equal(f.ctx.dirtyCount,0);
  f.ctx.levels={black:0,white:203,peak:1000};
  f.ctx.draft.advanced[group+'Transition']=0;
  await f.change({transitionMode:group},'nits');
  assert.equal(f.ctx.draft.advanced[group+'Relative'],false);
  assert.equal(f.ctx.dirtyCount,1);
 }
 for(const order of [[0,1],[1,0]]){
  const f=fixture();
  const p=[f.ctx.preset('shadow','open'),f.ctx.preset('shadow','deep')];
  for(const i of order){f.requests[i].resolve(f.result(i?'deep':'open','default'));await p[i];}
  assert.equal(f.ctx.draft.advanced.shadowPreset,'deep');assert.equal(f.ctx.dirtyCount,1);
 }
 {
  const f=fixture(),s=f.ctx.preset('shadow','open'),h=f.ctx.preset('highlight','soft');
  f.requests[1].resolve(f.result('default','soft'));await h;
  f.requests[0].resolve(f.result('open','default'));await s;
  assert.equal(f.ctx.draft.advanced.shadowPreset,'open');assert.equal(f.ctx.draft.advanced.highlightPreset,'soft');
 }
 {
  const f=fixture(),s=f.ctx.preset('shadow','open');
  f.ctx.quickChange({dataset:{quick:'shadowStrength'},validity:{valid:true},valueAsNumber:17,hasAttribute:()=>false,type:'range'});
  f.requests[0].resolve(f.result('open','default'));await s;
  assert.equal(f.ctx.draft.advanced.shadowStrength,.17);assert.equal(f.ctx.draft.advanced.shadowPreset,'custom');assert.equal(f.selectors.shadow.value,'custom');
  assert.equal(f.readouts.get('number-shadowStrength').value,'17.0');
  assert.equal(f.readouts.get('quick-shadowStrength')['aria-valuetext'],'17.0');
  assert.equal(f.ctx.sliderReadout(.0371,'blackLiftNits'),'0.04');
  assert.equal(f.ctx.sliderReadout(-.004,'blackLevel'),'0.00');
 }
 {
  const f=fixture(),s=f.ctx.preset('shadow','open');
  f.ctx.quickChange({dataset:{quick:'referenceWhiteNits'},validity:{valid:true},valueAsNumber:150,hasAttribute:()=>false,type:'range'});
  f.requests[0].resolve(f.result('open','default'));await s;
  assert.equal(f.ctx.draft.advanced.shadowPreset,'open');assert.equal(f.ctx.draft.advanced.referenceWhiteNits,150);
 }
 {
  const f=fixture(),s=f.ctx.preset('shadow','open');const next={advanced:{shadowPreset:'deep',shadowStrength:.5},targetNits:1000};f.ctx.draft=next;
  f.requests[0].resolve(f.result('open','default'));await s;
  assert.equal(next.advanced.shadowPreset,'deep');
 }
 {
  const f=fixture(),old=f.ctx.preset('shadow','open'),latest=f.ctx.preset('shadow','deep');
  f.requests[0].reject(Error('old error'));await old;
  f.requests[1].resolve(f.result('deep','default'));await latest;
  assert.equal(f.ctx.draft.advanced.shadowPreset,'deep');
 }
 {
  const f=fixture();f.ctx.draft.advanced=null;f.ctx.draft.tweaks={};
  const p=f.ctx.addQuick(),duplicate=f.ctx.addQuick();await duplicate;
  assert.equal(f.requests.length,1);assert(f.ctx.presetPending());
  f.requests[0].resolve(f.result('default','default'));await p;
  assert(!f.ctx.presetPending());
  f.ctx.draft.advanced.sourcePeakNits=1000;
  await f.ctx.addQuick();
  assert.equal(f.requests.length,1);assert.equal(f.ctx.draft.advanced.sourcePeakNits,1000);
 }
 {
  const f=fixture();f.ctx.draft.advanced=null;f.ctx.draft.tweaks={};
  const p=f.ctx.addQuick();const replacement={advanced:null,tweaks:{},targetNits:200};f.ctx.draft=replacement;
  f.requests[0].resolve(f.result('default','default'));await p;
  assert.equal(replacement.advanced,null);assert(!f.ctx.presetPending());
 }
 {
  const f=fixture();f.ctx.draft.advanced=null;f.ctx.draft.tweaks={};
  const p=f.ctx.addQuick();f.ctx.draft.tweaks.mapping=1;
  f.requests[0].resolve(f.result('default','default'));
  await assert.rejects(p,/Reset mapping/);
  assert.equal(f.ctx.draft.advanced,null);assert.equal(f.ctx.draft.tweaks.mapping,1);
  assert(!f.ctx.presetPending());assert.equal(f.ctx.dirtyCount,0);
 }
 console.log('Studio preset/transition regression fixtures passed');
})().catch(e=>{console.error(e);process.exitCode=1});
