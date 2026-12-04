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
