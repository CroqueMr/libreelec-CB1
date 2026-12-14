// SPDX-License-Identifier: GPL-2.0-only
const assert=require('node:assert/strict');
const {profileRulesPayload,ruleProfileIssue,ruleDraftChanged}=require(process.argv[2]||'../../system/cb1-studio/studio.js');

const hdr={key:'hdr10-native',route:3},lldv={key:'dv-lldv',route:3};
const id='9007199254740993',revision='9007199254740995';
const profiles=[{id,name:'Cinema HDR',route:3},{id:'12',name:'SDR',route:2}];
const saved={mode:'peak',revision,bands:[{maxNits:1000,profile:id},{maxNits:4000,profile:'static'}],above:'0',unknown:'static'};
const edited={...saved,bands:saved.bands.map(b=>({...b,maxNits:String(b.maxNits)}))};
const untouchedStatic={...saved,mode:'static',bands:[]};
assert.equal(ruleDraftChanged({...untouchedStatic,mode:'peak'},untouchedStatic),false);
assert.equal(ruleDraftChanged(edited,saved),false);
assert.equal(ruleDraftChanged({...untouchedStatic,unknown:'0'},untouchedStatic),true);
assert.equal(ruleDraftChanged({...untouchedStatic,bands:[{maxNits:1000,profile:'static'}]},untouchedStatic),true);
assert.equal(ruleDraftChanged({...edited,bands:[{...edited.bands[0],maxNits:'999'},edited.bands[1]]},saved),true);
assert.deepEqual(profileRulesPayload(hdr,edited,'peak',profiles,{}),{circuit:hdr.key,...saved});
assert.deepEqual(profileRulesPayload(hdr,saved,'static',[],{}),{circuit:hdr.key,...saved,mode:'static'});
assert.deepEqual(profileRulesPayload(hdr,{...saved,bands:[]},'peak',profiles,{}),{circuit:hdr.key,...saved,bands:[]});
assert.deepEqual(saved.bands,[{maxNits:1000,profile:id},{maxNits:4000,profile:'static'}]);

for(const bad of ['',0,-1,'1.5',10001,'1e3','1,000']){
  assert.throws(()=>profileRulesPayload(hdr,{...saved,bands:[{maxNits:bad,profile:id}]},'peak',profiles,{}),/threshold/i);
}
assert.throws(()=>profileRulesPayload(hdr,{...saved,bands:[{maxNits:4000,profile:id},{maxNits:4000,profile:id}]},'peak',profiles,{}),/increasing/i);
assert.throws(()=>profileRulesPayload(hdr,{...saved,bands:Array.from({length:17},(_,i)=>({maxNits:i+1,profile:id}))},'peak',profiles,{}),/16/);
assert.equal(ruleProfileIssue(hdr,'static',profiles),'');
assert.equal(ruleProfileIssue(hdr,'0',profiles),'');
assert.equal(ruleProfileIssue(hdr,id,profiles),'');
assert.match(ruleProfileIssue(hdr,'99',profiles),/unavailable/i);
assert.match(ruleProfileIssue(hdr,'12',profiles),/incompatible/i);
assert.throws(()=>profileRulesPayload(hdr,{...saved,above:'99'},'peak',profiles,{}),/unavailable/i);
assert.throws(()=>profileRulesPayload(hdr,{...saved,unknown:'12'},'peak',profiles,{}),/incompatible/i);
assert.deepEqual(profileRulesPayload(lldv,saved,'peak',profiles),{circuit:lldv.key,...saved});
assert.deepEqual(profileRulesPayload(lldv,saved,'static',[],{}),{circuit:lldv.key,...saved,mode:'static'});
assert.deepEqual(profileRulesPayload(lldv,{...saved,bands:[]},'peak',[],{}),{circuit:lldv.key,...saved,bands:[]});
console.log('Profile rule thresholds, actions and save payload fixtures passed');

const expansionProfile={id:'27',name:'trezs',route:3,advanced:{
  conversionPreset:true,baseCurve:'cb1-dynamic-expansion'
}};
const lldvCircuit={key:'dv-lldv',route:3,dynamicExpansion:false};
assert.equal(ruleProfileIssue(lldvCircuit,'27',[expansionProfile]),'');
assert.equal(profileRulesPayload(lldvCircuit,{...saved,bands:[],above:'27',unknown:'0'},'peak',[expansionProfile]).above,'27');
