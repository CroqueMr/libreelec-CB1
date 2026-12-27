// SPDX-License-Identifier: GPL-2.0-only
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const file=process.argv[2]||'../../system/cb1-studio/studio.js';
const {playbackSettingValue,playbackDefaultLabel,playbackSettingLabel,assignedProfileLabel,settingHelp}=require(file);
const choice={kind:'choice',options:[{value:0,label:'Off'},{value:4,label:'Auto 2'},{value:7,label:'Unavailable',enabled:false}]};
assert.equal(playbackSettingValue(choice,'1'),4);
assert.equal(playbackDefaultLabel({...choice,default:4}),'Auto 2');
for(const label of ['Dolby Vision Master Reference','Dolby Vision Reference',
                   'HDR10 LLDV Reference','Dolby Vision Adaptive HDR Mapping (Legacy)','SDR Native'])
  assert.equal(playbackDefaultLabel({kind:'choice',default:0,options:[{value:0,label}]}),label);
assert.equal(playbackSettingLabel({id:'dvbridge.masteroutput',label:' - Master Reference output'}),'Master Reference output');
assert.equal(playbackSettingLabel({id:'dvbridge.hybridsource',label:'Hybrid source'}),'Files with both Dolby Vision and HDR10+');
assert.equal(playbackSettingLabel({label:'HDR10+ - Native'}),'HDR10+ - Native');
assert.equal(playbackDefaultLabel({kind:'choice',family:'Dolby Vision',default:1,options:[{value:1,label:'Dolby Vision Master Reference'}]}),'Dolby Vision Master Reference');
assert.equal(playbackDefaultLabel({kind:'boolean',default:false}),'Off');
assert.equal(playbackDefaultLabel({kind:'boolean',default:true}),'On');
assert.equal(playbackDefaultLabel({kind:'number',default:20}),'20');
assert.equal(playbackDefaultLabel({kind:'choice',default:null}),'');
const catalogue={assignments:{'dv-dv-master':'7','dv-lldv':'0'},profiles:[{id:'7',name:'Cinema'}]};
assert.equal(assignedProfileLabel(catalogue,'dv-dv-master'),'Cinema');
assert.equal(assignedProfileLabel(catalogue,'dv-lldv'),'None');
assert.equal(assignedProfileLabel(catalogue,null),'Not supported');
assert.equal(assignedProfileLabel(catalogue,'missing'),'Unavailable');
assert.equal(settingHelp({id:'dvbridge.disablel2',help:'Disable source L2 trims.'}),'Disable source L2 trims.');
assert.match(settingHelp({id:'unknown',scope:'next'}),/next playback/);
assert.throws(()=>playbackSettingValue(choice,'2'));
assert.throws(()=>playbackSettingValue(choice,'-1'));
assert.throws(()=>playbackSettingValue(choice,''));
assert.equal(playbackSettingValue({kind:'boolean'},true),true);
assert.throws(()=>playbackSettingValue({kind:'boolean'},'true'));
const range={kind:'number',minimum:0,maximum:50,step:1};
assert.equal(playbackSettingValue(range,'20'),20);
for(const value of ['','x','Infinity','51','-1','1.5'])assert.throws(()=>playbackSettingValue(range,value));
assert.equal(playbackSettingValue({kind:'number',minimum:0,maximum:.5,step:.005},'.015'),.015);
const html=fs.readFileSync(path.join(path.dirname(file),'index.html'),'utf8');
assert.doesNotMatch(html,/Now playing|id="playing-route"/);
assert.doesNotMatch(html,/id="settings-playing"/);
const nav=html.match(/<nav aria-label="Studio">([\s\S]*?)<\/nav>/)[1]
  .replace(/<svg aria-hidden="true" viewBox="0 0 24 24"><path d="[^"]+"\/><\/svg>/g,'');
assert.match(nav,/data-page="playback-settings">Playback Settings<\/button>/);
assert.match(nav,/data-page="assignments">Circuit Profiles<\/button>/);
assert.match(nav,/data-page="display">Display &amp; output settings<\/button>/);
assert.match(html,/id="output-settings"/);
assert.match(html,/id="output-active-signal"/);
assert.match(html,/id="display-data"/);
assert.match(html,/id="frame-crop" aria-pressed="false"/);
assert.match(html,/id="frame-fit" aria-pressed="true"/);
assert.match(html,/id="original" aria-pressed="false"/);
assert.match(html,/id="adjusted" aria-pressed="false"/);
assert.match(html,/id="setting-info-popover" popover="auto"/);
console.log('Playback Settings input and segmented markup fixtures passed');

const {playbackRoute}=require(file);
assert.equal(playbackRoute('SDR','HDR10'),'SDR → HDR');
assert.equal(playbackRoute('Dolby Vision','SDR'),'HDR → SDR');
assert.equal(playbackRoute('HDR10+','HDR10'),'HDR → HDR');
assert.equal(playbackRoute('HLG','HLG'),'HDR → HDR');
assert.equal(playbackRoute('SDR','SDR'),'SDR → SDR');
assert.equal(playbackRoute('Dolby Vision','Unavailable'),'');
const js=fs.readFileSync(file,'utf8');
assert.match(js,/group.key==='output-formats'/);
assert.match(js,/signal\.linkGamut/);
assert.match(js,/field\('Scanout container',signal\.scanout\)/);
assert.match(js,/EDID chromaticity/);
assert.match(js,/Curve adjustments/);
assert.match(html,/Adjustments only/);
assert.match(html,/Add adjustment/);
assert.doesNotMatch(html+js,/requestFullscreen|id="fullscreen"|more-full/);
const start=html.indexOf('id="onscreen"');
const onscreen=html.slice(start,html.indexOf('</section>',start));
assert.match(onscreen,/id="compare-ref-1"/);
assert.match(onscreen,/id="compare-ref-2"/);

const trigger=html.match(/<button id="playback-trigger"[^>]*>[\s\S]*?<\/button>/)[0];
const menu=html.match(/<section id="playback-menu"[^>]*>[\s\S]*?<\/section>/)[0];
assert.doesNotMatch(trigger,/id="playback-route"/);
assert.match(menu,/id="playback-route"/);
assert.match(onscreen,/id="capture-status"/);
assert.doesNotMatch(js,/status\('capture-status','Live'/);
assert.match(js,/\$\('capture-status'\)\.hidden=true;/);
assert.match(js,/class="frame-peak-dot"/);
assert.match(html,/id="graph-peak-value"/);
assert.match(js,/readout\.hidden=!framePoint/);
assert.match(js,/readout\.textContent=t\('Peak'\)/);
assert.doesNotMatch(html,/frame-peak-readout|legend-base/);
assert.match(js,/\['dolby','defaults','outputs'\]\.includes\(key\)/);

// Compatibility frames have no editable receipt. The signal follows the
// presented eye across seeks and is cleared on a stop or title change.
{
  const elements=new Map(), state={player:{playing:true,serial:4}};
  const $=key=>{
    assert.ok(html.includes('id="'+key+'"'),key);
    if(!elements.has(key))elements.set(key,{dataset:{}});
    return elements.get(key);
  };
  const labels=js.slice(js.indexOf('function playbackRoute('),js.indexOf('const esc=v=>'));
  const panel=js.slice(js.indexOf('  function presentedSignal('),js.indexOf('  async function refreshCircuits('));
  const draw=new Function('state','$',labels+
    "let onscreenSignal=null,presentedPlayback=null;"+
    "const t=x=>x==='Left eye'?'Œil gauche':x,nativeText=(id,x)=>x,languageTag='fr-FR';"+
    "const equalId=(a,b)=>a===b,controlBusy=()=>false,playbackOpen=()=>false;"+
    "const live=null,circuitChoices=null,circuit=()=>null,presentedChoice=()=>null;"+
    "const circuitFeedback='',page='profiles',playbackSection='',setPlaybackOptions=()=>{};"+
    panel+'return renderCircuits;')(state,$);
  state.videoInfo={input:{format:'Dolby Vision',profile:20,profileDetail:'20.0',readOnly:true,
    multiview:true,eye:'L',transfer:'IPT-PQc2'},output:{format:'HDR10',fallbackLabel:40846}};
  draw();
  assert.equal($('playback-view-value').textContent,'P20.0 · 3D → 2D · Œil gauche');
  assert.equal($('playback-active').textContent,'IPT-PQc2 → HDR10');
  assert.equal($('playback-circuit').disabled,true);
  assert.equal($('playback-profile').hidden,true);
  assert.equal($('playback-live').hidden,true);
  state.videoInfo=null;draw();
  assert.equal($('playback-view').hidden,false);
  state.player.serial++;draw();
  assert.equal($('playback-view').hidden,true);
  assert.equal($('playback-trigger').hidden,true);
  state.videoInfo={input:{format:'Dolby Vision',profile:20,profileDetail:'20.4',readOnly:true,
    multiview:true,packedViews:true,transfer:'HLG'},output:{format:'HLG'}};
  draw();
  assert.equal($('playback-view-value').textContent,'P20.4 · 3D');
  assert.equal($('playback-active').textContent,'HLG');
  assert.equal($('circuit-status').hidden,true);
  state.player.playing=false;draw();
  assert.equal($('playback-view-value').textContent,'');
  assert.equal($('onscreen-info').dataset.presented,'false');
}
const {studioOutputSummary}=require(file);
const current={
  player:{playing:true},
  videoInfo:{input:{fps:24000/1001},output:{format:'HDR10',hz:60,committedHz:24000/1001}},
  audioOutput:{mode:'Passthrough',codec:'TrueHD'}
};
const outputSummary=state=>studioOutputSummary(state,x=>x,'en-GB');
assert.deepEqual(outputSummary(current),{
  video:'HDR10 \u00b7 23.976 fps \u2192 23.976 Hz',audio:'TrueHD \u00b7 Passthrough'
});
assert.deepEqual(outputSummary({...current,player:{playing:false}}),{video:'',audio:''});
assert.equal(outputSummary({...current,videoInfo:{output:{format:'HDR10',hz:60}}}).video,'');
assert.equal(outputSummary({...current,audioOutput:{mode:'PCM',channels:'5.1'}}).audio,'PCM 5.1');
assert.equal(outputSummary({...current,audioOutput:{mode:'Transcoded',codec:'Dolby Digital'}}).audio,
  'Dolby Digital \u00b7 Transcoded');
assert.equal(outputSummary({...current,audioOutput:null}).audio,'');

// Both editors use the native display-target transaction and its current value.
// Simulate edits, a subsequent native change, and clearing the profile.
(async()=>{
  const section=js.slice(js.indexOf("  bind('display-target',()=>{"),js.indexOf('  const guiOutputErrors='));
  const handlers=new Map(),elements=new Map(),writes=[];
  let opened;
  const snapshot={context:'profile/display',displayTarget:{id:'display-target',enabled:true,value:[1000,.005,2,false]}};
  const factory=new Function('initial','handlers','elements','writes','setDialog',
    "let playbackSettings=initial,settingsWriting=false;"+
    "const bind=(id,fn)=>handlers.set(id,fn),$=id=>elements.get(id);"+
    "const nativeText=(id,text)=>text,t=x=>x,esc=String,field=(label,id,markup)=>markup;"+
    "const dialog=(heading,markup,button,save)=>setDialog({heading,markup,save});"+
    "const playbackSettingsStatus=()=>{},renderOutputSettings=()=>{},playbackSettingsError=x=>x;"+
    "const api=async(op,args)=>{writes.push({op,...args});return {...playbackSettings,displayTarget:{...playbackSettings.displayTarget,value:args.value}};};"+
    section+"return {load(value){playbackSettings=value;}};"
  )(snapshot,handlers,elements,writes,d=>{opened=d;});
  const number=value=>({valueAsNumber:value,error:'',setCustomValidity(message){this.error=message;},reportValidity(){return !this.error;}});
  elements.set('display-target-peak',number(1200));
  elements.set('display-target-black',number(.004));
  elements.set('display-target-gamut',{value:'2'});
  elements.set('display-target-lldv',{value:'manual'});
  handlers.get('display-target')();
  assert.equal(opened.heading,'TV profile');
  assert.match(opened.markup,/value="edid" selected/);
  await opened.save();
  assert.deepEqual(writes.at(-1),{op:'settingsApply',id:'display-target',value:[1200,.004,2,true],
    expected:[1000,.005,2,false],context:'profile/display'});
  factory.load({...snapshot,displayTarget:{...snapshot.displayTarget,value:[25,0,1,false]}});
  handlers.get('display-target')();
  assert.match(opened.markup,/value="25"/);
  elements.get('display-target-peak').valueAsNumber=25;
  const count=writes.length;
  assert.equal(await opened.save(),true);
  assert.equal(writes.length,count);
  elements.get('display-target-lldv').value='edid';
  await opened.save();
  assert.deepEqual(writes.at(-1).value,[25,.004,2,false]);
  handlers.get('display-target')();
  handlers.get('clear-display-target')();
  await opened.save();
  assert.equal(writes.at(-1).value,null);
  handlers.get('display-target')();
  assert.match(opened.markup,/value="edid" selected/);
  assert.doesNotMatch(opened.markup,/clear-display-target/);
})().catch(error=>{console.error(error);process.exitCode=1;});
