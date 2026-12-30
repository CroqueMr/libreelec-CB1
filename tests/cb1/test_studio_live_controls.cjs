// SPDX-License-Identifier: GPL-2.0-only
// Exercise the real Studio controls with a delayed native receipt.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[2], 'utf8');
function slice(start, end) {
  const i = source.indexOf(start), j = source.indexOf(end, i);
  assert(i >= 0 && j > i);
  return source.slice(i, j);
}
const functions = slice('  async function heartbeat(){', "  bind('original'") +
  slice('  async function restoreLive(){', "  bind('restore'");
function fixture() {
  const calls = [];
  let release;
  const receipt = new Promise(resolve => { release = resolve; });
  const context = vm.createContext({
    api: (op, args) => {
      calls.push({ op, ...args });
      if (op === 'liveReceipt') return receipt;
      return Promise.resolve({ generation:'11', seq:args.seq,
        state:'presented', adjusted:args.adjusted, finished:op==='liveRestore' });
    },
    document:{hidden:false}, clearTimeout(){}, queueUpdate(){},
    ownerBusy:()=>false, renderLive(){}, clearCapture(){}, waitCapture(){}, notice(){},
    nextSequence:s=>String(BigInt(s)+1n)
  });
  vm.runInContext(`
    let live={token:'7',seq:'2',receipt:{generation:'11',state:'presented',adjusted:false},
      sentVersion:4}, liveBusy=false, receiptWait=null, saveBusy=false, circuitSwitching=false, page='editor',
      intentVersion=4, liveTimer=0;
    const state={playback:{generation:'11'}};
    const equalId=(a,b)=>a===b;
    function livePresented(){return live?.receipt.state==='presented' &&
      live.sentVersion===intentVersion && live.receipt.generation===state.playback.generation;}
    function setReceipt(r){
      if(r.finished) live=null;
      else {live.receipt=r;live.seq=r.seq||live.seq;}
    }
    ${functions}
    globalThis.controls={heartbeat,compare,restoreLive,
      state:()=>({busy:liveBusy,live}),hide:()=>{document.hidden=true;},replace:()=>{live={token:'99',seq:'1',
        receipt:{generation:'12',state:'presented'},sentVersion:4};state.playback.generation='12';}};
  `, context);
  return {calls,release, ...context.controls};
}
(async()=>{
  {
    const f=fixture(), h=f.heartbeat();
    const p=f.compare(true);
    assert.deepEqual(f.calls.map(x=>x.op), ['liveReceipt']);
    f.release({generation:'11',seq:'3',state:'presented',adjusted:false});
    await Promise.all([h,p]);
    assert.deepEqual(f.calls.map(x=>x.op), ['liveReceipt','liveCompare']);
    assert.equal(f.calls[1].seq,'4');assert.equal(f.calls[1].adjusted,true);
    assert.equal(f.state().busy,false);
  }
  {
    const f=fixture(), h=f.heartbeat(), p=f.restoreLive();
    f.release({generation:'11',seq:'3',state:'presented',adjusted:true});
    await Promise.all([h,p]);
    assert.deepEqual(f.calls.map(x=>x.op), ['liveReceipt','liveRestore']);
    assert.equal(f.calls[1].seq,'4');assert.equal(f.state().live,null);
  }
  {
    const f=fixture(), h=f.heartbeat(), p=f.compare(true);
    f.replace();f.release({generation:'11',seq:'3',state:'presented'});
    await Promise.allSettled([h,p]);
    assert.deepEqual(f.calls.map(x=>x.op), ['liveReceipt']);
    assert.equal(f.state().live.token,'99');
  }
  {
    const f=fixture(), h=f.heartbeat(), p=f.restoreLive();
    f.replace();f.release({generation:'11',seq:'3',state:'presented'});
    await Promise.allSettled([h,p]);
    assert.deepEqual(f.calls.map(x=>x.op), ['liveReceipt']);
    assert.equal(f.state().live.token,'99');
  }
  {
    const f=fixture(), h=f.heartbeat(), p=f.compare(true);
    f.hide();f.release({generation:'11',seq:'3',state:'presented'});
    await Promise.allSettled([h,p]);
    assert.deepEqual(f.calls.map(x=>x.op), ['liveReceipt']);
  }
  console.log('Live control heartbeat race: passed');
})().catch(err=>{console.error(err);process.exitCode=1;});

// A pending edit may reuse only the receipt belonging to the displayed JPEG.
{
  const {captureMatches}=require(require('node:path').resolve(process.argv[2]));
  const frame={picture:'55',generation:'11',stream:'2',selectionRevision:'3',id:'0',profileRevision:'7'};
  const receipt={state:'presented',generation:'11',stream:'2',revision:'3',profileId:'0',profileRevision:'7',adjusted:true};
  const context=vm.createContext({
    captureMatches,captureFrame:frame,captureFresh:true,captureSerial:'8',captureEpoch:0,
    live:{receipt},state:{ok:true,player:{playing:true,serial:'8'},playback:{generation:'11',circuit:'hdr'}},
    $:()=>({classList:{add(){}}}),page:'editor',intentVersion:1,selectedSlot:0,editCircuit:'hdr',
    circuitPending:()=>false,equalId:(a,b)=>a===b,expectedFrame:()=>context.presented,
    presented:receipt,clearTimeout(){},setTimeout(fn){context.expire=fn;},
    waitCapture(){context.waited=true;},renderLive(){}
  });
  vm.runInContext(slice('  let editingPicture=', '  function clearCapture('),context);
  context.holdEditedPicture();
  ++context.intentVersion;
  context.presented=null;
  assert(captureMatches(frame,context.displayedReceipt()));
  context.holdEditedPicture();
  ++context.intentVersion;
  assert(captureMatches(frame,context.displayedReceipt()));
  for(const [obj,key,value] of [[context,'selectedSlot',1],[context.state.player,'serial','9'],
      [context.state.playback,'generation','12'],[context.state.playback,'circuit','sdr'],
      [context.live,'rejectedVersion',context.intentVersion],[context,'live',null]]){
    const was=obj[key];obj[key]=value;
    assert.equal(context.displayedReceipt(),null);
    obj[key]=was;
  }
  context.expire();
  assert(context.waited);
  assert.equal(context.displayedReceipt(),null);
}
