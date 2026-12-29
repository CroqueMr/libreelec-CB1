// SPDX-License-Identifier: GPL-2.0-only
const assert=require('node:assert/strict');
const {framePeakMarker,curvePointAt,studioFramePeakPoint,measuredFramePeak,liveCompatibleOption}=require(process.argv[2]||'../../system/cb1-studio/studio.js');
const frame={generation:1,stream:2,picture:3,selectionRevision:4,id:'8',profileRevision:'9'};
const receipt={state:'presented',generation:1,stream:2,revision:4,effectiveId:'8',effectiveProfileRevision:'9'};
assert.deepEqual(framePeakMarker({...frame,frameInputPeakNits:3200},receipt,4000),{peak:3200,position:0.8,outside:false});
assert.deepEqual(framePeakMarker({...frame,frameInputPeakNits:3200},receipt,1000),{peak:3200,position:1,outside:true});
assert.deepEqual(framePeakMarker({...frame,frameInputPeakNits:0},receipt,1000),{peak:0,position:0,outside:false});
for(const v of [undefined,null,-1,Infinity,NaN,'100'])assert.equal(framePeakMarker({...frame,frameInputPeakNits:v},receipt,1000),null);
assert.equal(framePeakMarker({...frame,frameInputPeakNits:100},{...receipt,revision:5},1000),null);
assert.equal(framePeakMarker({...frame,frameInputPeakNits:100},receipt,0),null);
{
  const curve=[[0,0],[200,100],[2000,600]];
  const peakReceipt={state:'presented',generation:'1',revision:'2',effectiveId:'3',effectiveProfileRevision:'4',stream:'5'};
  const frame={generation:'1',selectionRevision:'2',id:'3',profileRevision:'4',stream:'5',picture:'6',frameInputPeakNits:200,frameSourcePeakNits:1100,frameOutputPeakNits:999};
  assert.deepEqual(curvePointAt(curve,1100),[1100,350]);
  assert.deepEqual(studioFramePeakPoint(curve,frame,peakReceipt,2000,1000,true),[1100,350]);
  assert.deepEqual(studioFramePeakPoint(curve,frame,peakReceipt,2000,1000,false),[200,100]);
  assert.equal(studioFramePeakPoint(curve,{...frame,frameSourcePeakNits:undefined},peakReceipt,2000,1000,true),null);
  assert.equal(studioFramePeakPoint(curve,frame,peakReceipt,1000,1000,true),null);
  assert.equal(studioFramePeakPoint(curve,frame,peakReceipt,2000,300,true),null);
  assert.equal(studioFramePeakPoint(curve,{...frame,picture:0},peakReceipt,2000,1000,true),null);
  assert.deepEqual(measuredFramePeak(frame,peakReceipt,true),{input:1100,mapped:null,output:999});
  assert.deepEqual(measuredFramePeak(frame,peakReceipt,false),{input:200,mapped:null,output:999});
  assert.deepEqual(measuredFramePeak({...frame,frameSourcePeakNits:undefined},peakReceipt,true),
    {input:null,mapped:200,output:999});
  assert.deepEqual(measuredFramePeak({...frame,frameSourcePeakNits:0,frameOutputPeakNits:0},peakReceipt,true),
    {input:0,mapped:null,output:0});
  for(const changed of [{state:'pending'},{generation:'2'},{revision:'6'},{effectiveId:'7'},{effectiveProfileRevision:'8'},{stream:'9'}])
    assert.equal(measuredFramePeak(frame,{...peakReceipt,...changed},true),null);
  assert.equal(curvePointAt(curve,-1),null);
  assert.deepEqual(curvePointAt(curve,2000),[2000,600]);
}
const option={enabled:true,profileSwitch:true,legacy:false,route:'HDR → HDR'};
assert.equal(liveCompatibleOption(option,'HDR → HDR'),true);
assert.equal(liveCompatibleOption(option,'HDR → SDR'),false);
for(const changed of [{enabled:false},{profileSwitch:false},{legacy:true}])
  assert.equal(liveCompatibleOption({...option,...changed},option.route),false);
console.log('Frame peak graph fixtures passed');

{
  const {pausedScene}=require(process.argv[2]||'../../system/cb1-studio/studio.js');
  const source={...frame,dynamicPeakNits:[79,1000,4]};
  const next={...frame,profileRevision:'10',selectionRevision:5,dynamicPeakNits:[0,1000,0]};
  const confirmed={...receipt,picture:3,revision:5,effectiveProfileRevision:'10'};
  assert.deepEqual(pausedScene(next,source,confirmed),[79,1000,4]);
  for(const key of ['generation','stream','picture','id'])
    assert.equal(pausedScene(next,{...source,[key]:99},confirmed),next.dynamicPeakNits);
  for(const scene of [[-1,1000,0],[0,4000,0],[100,1000,4],undefined])
    assert.equal(pausedScene({...next,dynamicPeakNits:scene},source,confirmed),scene);
  assert.equal(pausedScene(next,source,receipt),next.dynamicPeakNits);
}
