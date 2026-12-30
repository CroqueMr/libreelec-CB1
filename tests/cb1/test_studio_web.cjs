// SPDX-License-Identifier: GPL-2.0-only
const assert = require('node:assert/strict');
const { sliderReadout, retainPausedFrameMetrics, portable, captureMatches, mergeLog, createApi, readStudioState, nextSequence, canAttachLive, compatibleReference, intentPresented, unavailableReference, referenceSampleKey, currentReferenceSample, graphAxis, stepFilterValue } =
  require(process.argv[2] || '../../system/cb1-studio/studio.js');


assert.equal(sliderReadout(0,'offsetNits','offset'),'0.00');
assert.equal(sliderReadout(-0.5,'offsetNits','offset'),'-0.50');
assert.equal(sliderReadout(0.125,'gainStops','around'),'0.1');
const pausedReceipt={state:'presented',generation:'1',stream:'2',revision:'3',
  effectiveId:'4',effectiveProfileRevision:'5',picture:'6'};
const pausedFrame={generation:'1',stream:'2',selectionRevision:'3',id:'4',
  profileRevision:'5',picture:'6',frameSourcePeakNits:620,frameInputPeakNits:500,
  frameOutputPeakNits:84,dynamicPeakNits:[620,1000,40]};
const incompletePausedFrame={...pausedFrame,frameSourcePeakNits:undefined,
  frameInputPeakNits:510,frameOutputPeakNits:undefined,dynamicPeakNits:[0,1000,0]};
assert.deepEqual(retainPausedFrameMetrics(incompletePausedFrame,pausedFrame,pausedReceipt),
  {...pausedFrame,frameInputPeakNits:510});
const newPicture={...incompletePausedFrame,picture:'7'};
assert.equal(retainPausedFrameMetrics(newPicture,pausedFrame,{...pausedReceipt,picture:'7'}),newPicture);
const newRevision={...incompletePausedFrame,profileRevision:'8',selectionRevision:'8'};
assert.equal(retainPausedFrameMetrics(newRevision,pausedFrame,
  {...pausedReceipt,revision:'8',effectiveProfileRevision:'8'}),newRevision);

const savedPausedReceipt={...pausedReceipt};delete savedPausedReceipt.picture;
assert.deepEqual(retainPausedFrameMetrics(incompletePausedFrame,pausedFrame,savedPausedReceipt),
  {...pausedFrame,frameInputPeakNits:510});
assert.equal(retainPausedFrameMetrics(newPicture,pausedFrame,savedPausedReceipt),newPicture);

(async () => {
  const retryDelays = [];
  let reads = 0, waits = 0;
  const studioSnapshot = { ok: true, player: { playing: false } };
  const recoveredState = await readStudioState(async () => {
    reads++;
    if (reads === 1) throw Error('owner-timeout');
    if (reads === 2) throw Error('owner-busy');
    return studioSnapshot;
  }, () => waits++, async ms => retryDelays.push(ms));
  assert.equal(recoveredState, studioSnapshot);
  assert.equal(waits, 2);
  assert.equal(reads, 3);
  assert.deepEqual(retryDelays, [200, 400]);

  reads = 0;
  await assert.rejects(readStudioState(async () => {
    reads++;
    throw Error('owner-timeout');
  }, () => {}, async () => {}), /owner-timeout/);
  assert.equal(reads, 3);

  for (const httpStatus of [401, 403, 404]) {
    const error = Object.assign(Error('request refused'), { httpStatus });
    reads = 0;
    await assert.rejects(readStudioState(async () => {
      reads++;
      throw error;
    }, () => assert.fail('Authentication or access errors must not retry'), async () => {}),
    candidate => candidate === error);
    assert.equal(reads, 1);
  }
  reads = 0;
  const mutate = createApi(async () => {
    reads++;
    return { ok: true, json: async () => ({ ok: false, reason: 'owner-timeout' }) };
  });
  await assert.rejects(mutate('settingsApply', { value: 1 }), /owner-timeout/);
  assert.equal(reads, 1);

  const row = { id: '9007199254740993', revision: '9007199254740995',
    name: 'Cinema', route: 2, targetNits: 100, curveEnabled: false,
    points: [], tweaks: { exposure: 1 }, advanced: { shadowPreset: 'open' } };
  assert.deepEqual(portable(row), {
    version: 1, profile: { name: 'Cinema', route: 2, targetNits: 100,
      curveEnabled: false, points: [], tweaks: { exposure: 1 }, advanced: { shadowPreset: 'open' } }
  });
  assert.equal(nextSequence('9007199254740993'), '9007199254740994');
  const wideAxis=graphAxis(2484.7524,620), mobileAxis=graphAxis(10000,320);
  assert.deepEqual(wideAxis.labels,['0','621','1,242','1,864','2,485']);
  assert.deepEqual(mobileAxis.labels,['0','2,500','5,000','7,500','10,000']);
  assert.equal(wideAxis.max,2484.7524); // labels rounded; source domain remains exact
  assert.equal(mobileAxis.width,320);
  assert(mobileAxis.left>=mobileAxis.labels.at(-1).length*7+12);
  assert(mobileAxis.plotWidth>180&&mobileAxis.plotHeight>100);
  const nearBlack=graphAxis(.04,320);
  assert.equal(nearBlack.left, mobileAxis.left);
  assert.equal(stepFilterValue('anchorNits', .2, 1), .21);
  assert.equal(stepFilterValue('blackLiftNits', .26, 1), .27);
  assert.equal(stepFilterValue('blackLiftNits', .26, -1), .25);
  assert.equal(stepFilterValue('blackLiftNits', .135, 1), .15);
  assert.equal(stepFilterValue('anchorNits', 1, -1), .99);
  assert.equal(stepFilterValue('anchorNits', 150, 1), 155);
  assert.equal(stepFilterValue('anchorNits', 1000, -1), 995);
  assert.equal(stepFilterValue('anchorNits', 1000, 1), 1025);
  assert.equal(stepFilterValue('offsetNits', 0, -1), -.5);
  assert.equal(stepFilterValue('offsetNits', 0, 1), .5);
  assert.equal(stepFilterValue('offsetNits', 9.5, 1), 10);
  assert.equal(stepFilterValue('offsetNits', -9.5, -1), -10);
  assert.equal(stepFilterValue('ratio', 2, 1), 2.1);
  assert.equal(stepFilterValue('ratio', 4, 1), 4.5);
  assert.equal(stepFilterValue('gainStops', -1, 1), -.9);
  assert.equal(stepFilterValue('widthStops', 2, 1), 2.25);
  assert.equal(stepFilterValue('curvature', 2, 1), 2.1);
  assert.deepEqual(nearBlack.labels,['0','0.01','0.02','0.03','0.04']);
  assert.deepEqual(graphAxis(2.01234,320).labels,['0','0.5','1.01','1.51','2.01']);
  const starting = {id:row.id,circuit:'hdr10-sdr'};
  const editor = {...starting,page:'editor',hidden:false};
  assert(canAttachLive(starting,editor));
  assert(!canAttachLive(starting,{...editor,page:'logs'}));
  assert(!canAttachLive(starting,{...editor,id:'9007199254740994'}));
  assert(!canAttachLive(starting,{...editor,circuit:'hlg-sdr'}));
  assert(!canAttachLive(starting,{...editor,hidden:true}));
  const a = {...row,id:'3',name:'A'}, bProfile={...row,id:'4',name:'B'};
  const levels={black:.005,white:80};
  assert(compatibleReference(row,a,levels,levels));
  assert(compatibleReference(row,bProfile,levels,levels));
  const snapshot={id:a.id,revision:a.revision,profile:portable(a).profile,ready:true,points:[[0,0],[100,100]],
    sampledLevels:referenceSampleKey(a,levels)};
  assert(currentReferenceSample(snapshot,levels));
  const edited={...row,tweaks:{exposure:2},advanced:{...row.advanced,shadowStrength:.45}};
  assert(compatibleReference(edited,a,levels,levels));
  assert(currentReferenceSample(snapshot,levels)); // editable slider does not affect the fixed ref's native sample
  assert(!currentReferenceSample(snapshot,{...levels,white:95}));
  assert(!currentReferenceSample(snapshot,{...levels,black:.01}));
  assert(!currentReferenceSample({...snapshot,profile:{...snapshot.profile,targetNits:200}},levels));
  const unavailable=unavailableReference(snapshot);
  assert.equal(unavailable.id,snapshot.id);
  assert.equal(unavailable.revision,snapshot.revision);
  assert.equal(unavailable.profile,snapshot.profile);
  assert.equal(unavailable.ready,false);
  assert.deepEqual(unavailable.points,[]);
  assert(!currentReferenceSample(unavailable,levels));
  assert(snapshot.ready);
  assert.deepEqual(snapshot.points,[[0,0],[100,100]]);
  assert(!compatibleReference(row,a,levels,{...levels,white:90}));
  assert(!compatibleReference(row,a,levels,{black:undefined,white:80}));
  assert(!compatibleReference(row,{...a,curveEnabled:true},levels,levels));
  assert(!compatibleReference(row,{...a,targetNits:2300},levels,levels));
  assert(!compatibleReference(row,{...a,route:1},levels,levels));
  const sentA={sentVersion:2,receipt:{state:'presented'}};
  assert(intentPresented(sentA,2));
  assert(!intentPresented(sentA,3)); // A → B while A's receipt arrives
  assert(!intentPresented(sentA,4)); // A → B → A requires new intent
  assert(intentPresented({...sentA,sentVersion:4},4));
  assert(!intentPresented({...sentA,sentVersion:4,receipt:{state:'pending'}},4));
  const expected = { state: 'presented', generation: '9007199254740993',
    revision: '7', effectiveId: '8', effectiveProfileRevision: '9' };
  const frame = { generation: expected.generation, selectionRevision: '7',
    stream:'3', picture:'4', id: '8', profileRevision:'9', image:'data:image/jpeg;base64,AA==' };
  assert(captureMatches(frame, expected));
  for (const f of [{ ...frame, generation:'1' }, { ...frame, selectionRevision:'6' },
    { ...frame, profileRevision:'8' }, { ...frame, id:'6' }])
    assert(!captureMatches(f, expected));
  assert(!captureMatches(frame, { ...expected, state:'pending' }));
  assert(!captureMatches(frame, { ...expected, generation:'9007199254740992' }));
  const b = text => Buffer.from(text).toString('base64');
  let log = mergeLog(null, {data:b('first\n'), start:3,end:9,cursor:{file:'a',offset:9}}, false);
  log = mergeLog(log, {data:b('second\n'),start:9,end:16,cursor:{file:'a',offset:16}}, false);
  assert.equal(Buffer.from(log.bytes).toString(), 'first\nsecond\n');
  log = mergeLog(log, {data:b('old'),start:0,end:3,cursor:{file:'a',offset:3}}, true);
  assert.equal(Buffer.from(log.bytes).toString(), 'oldfirst\nsecond\n');
  log = mergeLog(log, {data:b('fresh'),start:0,end:5,reset:true,cursor:{file:'b',offset:5}}, false);
  assert.equal(Buffer.from(log.bytes).toString(), 'fresh');
  const requests = [];
  const api = createApi(async (url, opts) => {
    requests.push([url, opts]);
    return { ok:true, json:async () => ({ version:1,ok:true,profile:row }) };
  });
  const result = await api('profile',{id:row.id});
  assert.equal(result.profile.id,row.id);
  assert.deepEqual(JSON.parse(requests[0][1].body),{version:1,op:'profile',id:row.id});
  assert.equal(requests[0][0],'/cb1/api');
  assert.equal(requests[0][1].method,'POST');
  const immutable = JSON.stringify(a);
  const draftA = portable(a).profile, draftB = portable(bProfile).profile;
  await api('previewQuick',{profile:draftA,blackNits:levels.black,inheritedWhiteNits:levels.white,samples:256});
  await api('previewQuick',{profile:draftB,blackNits:levels.black,inheritedWhiteNits:levels.white,samples:256});
  await api('liveUpdate',{token:'12',seq:'1',profile:draftA});
  await api('liveUpdate',{token:'12',seq:'2',profile:draftB});
  await api('liveUpdate',{token:'12',seq:'3',profile:portable(row).profile});
  const payloads=requests.slice(1).map(([,opts])=>JSON.parse(opts.body));
  assert.deepEqual(payloads.map(p=>p.op),['previewQuick','previewQuick','liveUpdate','liveUpdate','liveUpdate']);
  assert.deepEqual(payloads.slice(2).map(p=>[p.token,p.seq,p.profile.name]),[['12','1','A'],['12','2','B'],['12','3','Cinema']]);
  assert(payloads.every(p=>!('id' in p.profile)&&!('revision' in p.profile)));
  assert.equal(JSON.stringify(a),immutable);
  if(process.argv[2]){
    const fs=require('node:fs'),path=require('node:path');
    const asset=path.dirname(process.argv[2]),html=fs.readFileSync(path.join(asset,'index.html'),'utf8'),css=fs.readFileSync(path.join(asset,'studio.css'),'utf8');
    const js=fs.readFileSync(process.argv[2],'utf8');
    assert.doesNotMatch(html,/id="edit-circuit"/);
    assert.doesNotMatch(js,/['"]edit-circuit['"]/);
    assert.match(html,/<h2 class="section-heading"><svg aria-hidden="true"[^>]*>.*?<\/svg>Tone curve<\/h2>/);
    assert.match(html,/<h2 class="section-heading"><svg aria-hidden="true"[^>]*>.*?<\/svg>Onscreen<\/h2><div class="onscreen-status"><span id="frame-badge"/);
    assert.doesNotMatch(html,/<div class="picture"[^\n]*id="frame-badge"/);
    for(const id of ['compare-ref-1','compare-ref-2','compare-view-editable','compare-view-1','compare-view-2'])
      assert(html.includes('id="'+id+'"'));
    assert.match(html,/id="playback-trigger"[^>]+popovertarget="playback-menu"/);
    assert.match(html,/id="playback-menu" popover="auto"/);
    assert.match(html,/aria-controls="playback-circuit-choices"/);
    assert.match(html,/aria-controls="playback-profile-choices"/);
    assert.match(html,/id="playback-profile-note"[^>]+hidden/);
    assert.doesNotMatch(html,/This video|class="playback-circuit"/);
    assert.match(css,/\.topbar \{ height:56px/);
    assert.match(css,/\.topbar \{ height:52px/);
    assert.match(css,/\.ref-1 \{ stroke:var\(--scope-input\); stroke-dasharray:5 3;/);
    assert.match(css,/\.ref-2 \{ stroke:var\(--simulation\); stroke-dasharray:2 3;/);
  }
  await assert.rejects(createApi(async () => ({ok:true,json:async () => ({ok:false,reason:'conflict'})}))('update'),/conflict/);
  console.log('Studio web contract fixtures passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
