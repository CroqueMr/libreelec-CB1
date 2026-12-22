// SPDX-License-Identifier: GPL-2.0-only
const assert=require('node:assert/strict');
const {letterboxCrop,stableLetterbox,studioSignalOnly}=require(process.argv[2]||'../../system/cb1-studio/studio.js');
const shown={state:'presented'};
assert.equal(studioSignalOnly(null,null),false);
assert.equal(studioSignalOnly({profile:20,readOnly:true},{state:'pending'}),true);
assert.equal(studioSignalOnly({profile:20,readOnly:true},shown),false);
assert.equal(studioSignalOnly({profile:20,packedViews:true},shown),true);
assert.equal(studioSignalOnly({profile:20,readOnly:false},null),false);
assert.equal(studioSignalOnly({profile:8},shown),false);
const w=64,h=36;
function frame(top=0,bottom=top,value=95){
 const a=new Uint8ClampedArray(w*h*4);
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){let i=(y*w+x)*4;if(y>=top&&y<h-bottom)a[i]=a[i+1]=a[i+2]=value;a[i+3]=255;}
 return a;
}
assert.equal(letterboxCrop(frame(5),w,h),5);
assert.equal(letterboxCrop(frame(0),w,h),0);
assert.equal(letterboxCrop(frame(5,0),w,h),0);
assert.equal(letterboxCrop(frame(0,0,0),w,h),null);  // fade to black
const subtitle=frame(5);subtitle[(33*w+20)*4]=255;
assert.equal(letterboxCrop(subtitle,w,h),0); // preserve content crossing a bar
let state=stableLetterbox(null,'a',4);
assert.equal(state.crop,0);                 // first sample is not enough
state=stableLetterbox(state,'a',4);
assert.equal(state.crop,4);
assert.equal(stableLetterbox(state,'a',null).crop,4);
assert.equal(stableLetterbox(state,'a',0).crop,0);
assert.equal(stableLetterbox(state,'b',4).crop,0); // new stream
assert.equal(stableLetterbox(state,'a',2).crop,2); // immediately reveal extra content
console.log('Onscreen letterbox fixtures passed');
const {onscreenCaptureInterval}=require(process.argv[2]);
assert.equal(onscreenCaptureInterval(null,true),500);
assert.equal(onscreenCaptureInterval(null,false),800);
assert.equal(onscreenCaptureInterval(null),800);
assert.equal(onscreenCaptureInterval('10',true),100);
assert.equal(onscreenCaptureInterval('24',false),1000/24);
assert.equal(onscreenCaptureInterval('bogus',true),500);
