import assert from 'node:assert/strict';
import test from 'node:test';
import {readFile, mkdtemp, writeFile, rm, readdir, symlink} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {loadCharacter, loadPortrayal} from '../dist/artifacts.js';
import {bundleRule} from '../dist/contracts.js';
import {canonical} from '../dist/validation.js';
import {loadComposition, bindComposition, resolveComposition, exportCompositionText, exportPerformanceDraft,
 compositionJsonSchema, compositionSelectionJsonSchema, COMPOSITION_SUPPORT, inspectCompositionPath} from '../dist/composition.js';

const directory=new URL('../fixtures/composition/',import.meta.url);
const read=async name=>JSON.parse(await readFile(new URL(name,directory),'utf8'));
const catalog=await read('characters.json');
const artifacts=await Promise.all(catalog.map(c=>loadCharacter(JSON.stringify(c))));
const raw=await read('book.json');
const branchRaw=await read('branching.json');
const cases=await read('cases.json');
const subset=data=>artifacts.filter(a=>data.cast.some(c=>c.id===a.data.id&&c.revision===a.data.revision));
async function setup(data=raw, cast=subset(data)) {
 const composition=await loadComposition(JSON.stringify(data));
 const bound=bindComposition(composition,cast);
 return {composition,bound};
}
const request=(composition,decisions=[],acknowledgedWarnings=[])=>({schema:'yayay.composition-selection/0.1',compositionDigest:composition.digest,decisions,acknowledgedWarnings});
async function resolve(data=raw,decisions=[],acknowledgedWarnings=[]) {
 const {composition,bound}=await setup(data);
 return resolveComposition(bound,JSON.stringify(request(composition,decisions,acknowledgedWarnings)));
}
for(const example of cases) test(`shared-character conformance: ${example.name}`,async()=>{
 const data=await read(example.composition);const {composition,bound}=await setup(data);
 const selection=await read(example.selection);
 const selected=await resolveComposition(bound,JSON.stringify(selection));
 assert.equal(selected.data.source.digest,composition.digest);
 assert.ok(selected.data.cues.length>0);
 assert.equal(selected.data.decisions.length,example.name.startsWith('branch-')?1:0);
 const manuscript=exportCompositionText(selected,'manuscript');
 const screenplay=exportCompositionText(selected,'screenplay');
 const performance=exportPerformanceDraft(selected);
 for(const cue of selected.data.cues) assert.ok(manuscript.text.includes(cue.text));
 assert.equal(screenplay.status,'candidate');
 assert.equal(performance.readyForSynthesis,false);
 for(const speaker of selected.data.cast) assert.equal(speaker.digest,artifacts.find(a=>a.data.id===speaker.id).digest);
 for(const output of [manuscript,screenplay,performance]) assert.equal(JSON.stringify(output).includes('PRIVATE_'),false);
});

test('one-speaker narration requires no choices, arcs, scenes, or consumers',async()=>{
 const data=await read('narration.json');
 assert.equal('arcs' in data,false);assert.equal('scenes' in data,false);
 assert.ok(data.cues.every(c=>!('flow' in c)&&!('choices' in c)));
 const selected=await resolve(data);assert.equal(selected.data.cues.length,2);
 assert.equal(selected.data.cast.length,1);
 assert.ok(selected.data.cues.every(c=>c.kind==='narration'));
 assert.equal(exportPerformanceDraft(selected).segments.length,2);
});
test('linear order and exact dialogue/prose are retained without fabricated next choices',async()=>{
 const selected=await resolve();
 assert.deepEqual(selected.data.cues.map(c=>c.cueId),raw.cues.map(c=>c.id));
 assert.deepEqual(selected.data.decisions,[]);
 assert.match(exportCompositionText(selected,'manuscript').text,/Iona: The east support is cracked\./);
 const perf=exportPerformanceDraft(selected);
 assert.equal(perf.segments.length,2);assert.equal(perf.notSpoken.length,2);
 assert.equal(perf.segments.some(s=>s.spokenText.includes('Rainwater')),false);
});
test('ensemble recipient identities resolve even when the recipient has no selected line',async()=>{
 const data=await read('ensemble.json');data.cues=data.cues.slice(0,3);
 const selected=await resolve(data);const output=exportPerformanceDraft(selected);
 assert.equal(output.segments.length,1);
 assert.deepEqual(output.segments[0].recipients,['tavi','cora']);
 assert.deepEqual(output.cast.map(c=>c.roleId),['iona','tavi','cora']);
 assert.equal(output.segments[0].spokenText.includes('note lowered'),false);
 assert.equal(output.stageDirections[0].text,'Keeps the note lowered.');
});
test('branch selection chooses authored words, not game effects; unused branch is not exported',async()=>{
 const share=await resolve(branchRaw,[{cueId:'decision',optionId:'share'}]);
 const detour=await resolve(branchRaw,[{cueId:'decision',optionId:'detour'}]);
 assert.equal(share.data.source.digest,detour.data.source.digest);
 assert.notEqual(share.digest,detour.digest);
 assert.deepEqual(share.data.cues.map(c=>c.cueId),['decision','trust']);
 assert.deepEqual(detour.data.cues.map(c=>c.cueId),['decision','route']);
 assert.equal(JSON.stringify(exportPerformanceDraft(share)).includes('Show me the longer road'),false);
});

const mutations=[
 ['unknown root field',d=>{d.world={};},'UNKNOWN_FIELD'],
 ['missing version',d=>{delete d.schema;},'MISSING_FIELD'],
 ['unrecognized version',d=>{d.schema='yayay.composition/9';},'INVALID_ENUM'],
 ['empty cues',d=>{d.cues=[];},'INVALID_ARRAY'],
 ['too many cues',d=>{d.cues=Array.from({length:513},(_,i)=>({...d.cues[0],id:`x${i}`}));},'INVALID_ARRAY'],
 ['unknown cue kind',d=>{d.cues[0].kind='game-effect';},'UNKNOWN_KIND'],
 ['unknown cue field',d=>{d.cues[0].execute='delete';},'UNKNOWN_FIELD'],
 ['fake speaker on prose',d=>{d.cues[0].speaker='iona';},'UNKNOWN_FIELD'],
 ['missing speech speaker',d=>{delete d.cues[1].speaker;},'MISSING_FIELD'],
 ['empty spoken text',d=>{d.cues[1].text='';},'INVALID_TEXT'],
 ['blank prose',d=>{d.cues[0].text=' \n ';},'INVALID_PLAIN_TEXT'],
 ['overlong cue',d=>{d.cues[1].text='x'.repeat(4001);},'INVALID_TEXT'],
 ['terminal escape',d=>{d.cues[1].text='\u001b[31m';},'INVALID_PLAIN_TEXT'],
 ['surrogate in dialogue',d=>{d.cues[1].text='bad\ud800';},'INVALID_UNICODE'],
 ['surrogate in metadata',d=>{d.title='bad\udfff';},'INVALID_UNICODE'],
 ['multiline title',d=>{d.title='first\nsecond';},'INVALID_PLAIN_TEXT'],
 ['duplicate role',d=>{d.cast.push({...d.cast[0]});},'DUPLICATE_ROLE'],
 ['duplicate cue',d=>{d.cues.push({...d.cues[0]});},'DUPLICATE_CUE'],
 ['unknown speaker',d=>{d.cues[1].speaker='unknown';},'UNKNOWN_SPEAKER'],
 ['unknown recipient',d=>{d.cues[1].recipients=['unknown'];},'UNKNOWN_RECIPIENT'],
 ['duplicate recipients',d=>{d.cues[1].recipients=['tavi','tavi'];},'DUPLICATE_RECIPIENT'],
 ['duplicate capabilities',d=>{d.capabilities.optional=['yayay.composition/1'];},'DUPLICATE_CAPABILITY'],
 ['missing core declaration',d=>{d.capabilities.required=['speech.delivery/1'];},'MISSING_COMPOSITION_CAPABILITY'],
 ['flow without declaration',d=>{d.cues[0].flow={kind:'end'};},'MISSING_FLOW_CAPABILITY'],
 ['undeclared extension',d=>{d.extensions=[{capability:'book.layout/1',payload:{}}];},'UNDECLARED_EXTENSION'],
 ['reserved extension',d=>{d.extensions=[{capability:'yayay.composition/1',payload:{}}];},'RESERVED_EXTENSION'],
 ['path-like ID',d=>{d.cues[0].id='../bad';},'INVALID_FORMAT'],
 ['trailing newline ID',d=>{d.id+='\n';},'INVALID_FORMAT'],
 ['conflicting same-character pins',d=>{d.cast.push({...d.cast[0],roleId:'other',digest:'b'.repeat(64)});},'CONFLICTING_CAST_PINS'],
];
for(const [name,mutate,code] of mutations) test(`input rejects ${name}`,async()=>{
 const data=structuredClone(raw);mutate(data);
 await assert.rejects(loadComposition(JSON.stringify(data)),{code});
});
for(const [name,mutate,code] of [
 ['unknown jump target',d=>{d.cues[0].flow={kind:'jump',target:'missing'};},'UNKNOWN_TARGET'],
 ['unknown branch target',d=>{d.cues[0].flow.options[0].target='missing';},'UNKNOWN_TARGET'],
 ['duplicate options',d=>{d.cues[0].flow.options[1].id='share';},'DUPLICATE_OPTION'],
 ['single fake option',d=>{d.cues[0].flow.options.pop();},'INVALID_ARRAY'],
 ['unknown flow field',d=>{d.cues[1].flow.effect='inventory';},'UNKNOWN_FIELD'],
]) test(`flow rejects ${name}`,async()=>{
 const data=structuredClone(branchRaw);mutate(data);await assert.rejects(loadComposition(JSON.stringify(data)),{code});
});

test('bounded JSON rejects duplicate and escaped-alias keys, including extension payloads',async()=>{
 const json=JSON.stringify(raw);
 await assert.rejects(loadComposition(json.replace('"id":"book-excerpt"','"id":"first","id":"book-excerpt"')),{code:'DUPLICATE_JSON_KEY'});
 await assert.rejects(loadComposition(json.replace('"id":"book-excerpt"','"\\u0069d":"first","id":"book-excerpt"')),{code:'DUPLICATE_JSON_KEY'});
 const d=structuredClone(raw);d.capabilities.optional.push('book.layout/1');d.extensions=[{capability:'book.layout/1',payload:{x:1}}];
 await assert.rejects(loadComposition(JSON.stringify(d).replace('"x":1','"x":0,"x":1')),{code:'DUPLICATE_JSON_KEY'});
});
for(const [json,code] of [
 ['{','INVALID_JSON'],['null','INVALID_OBJECT'],['[]','INVALID_OBJECT'],
 ['{"__proto__":{"x":1}}','UNSAFE_KEY'],['{"constructor":{}}','UNSAFE_KEY'],
 ['1e400','INVALID_NUMBER'],['9007199254740993','UNSAFE_INTEGER'],
 [' '.repeat(1048577),'INPUT_TOO_LARGE'],['['.repeat(34)+'0'+']'.repeat(34),'JSON_LIMIT'],
]) test(`JSON rejection ${code} ${json.slice(0,12)}`,async()=>{await assert.rejects(loadComposition(json),{code})});

test('Unicode, escaped quotes, braces in strings, and separate objects with identical key names survive',async()=>{
 const d=structuredClone(raw);d.cues[1].text='“你好” — Ω 😀 { \"quoted\": true }\nSecond line';
 const selected=await resolve(d);
 assert.equal(selected.data.cues[1].text,d.cues[1].text);
});
test('prepared brands prevent counterfeit loads, bindings, selections, and schemas are frozen',async()=>{
 const {composition,bound}=await setup();
 assert.throws(()=>bindComposition({...composition},subset(raw)),{code:'UNPREPARED_COMPOSITION'});
 await assert.rejects(resolveComposition({...bound},JSON.stringify(request(composition))),{code:'UNPREPARED_COMPOSITION_BINDING'});
 const selected=await resolve();
 assert.throws(()=>exportPerformanceDraft({...selected}),{code:'UNPREPARED_COMPOSITION_SELECTION'});
 assert.throws(()=>exportCompositionText({...selected},'manuscript'),{code:'UNPREPARED_COMPOSITION_SELECTION'});
 assert.throws(()=>{selected.data.cues[0].text='changed';},TypeError);
 assert.throws(()=>{compositionJsonSchema.required.push('bad');},TypeError);
 assert.equal(compositionSelectionJsonSchema.additionalProperties,false);
 assert.equal(COMPOSITION_SUPPORT.status,'candidate');
});

test('draft compositions and unapproved/mismatched character revisions fail closed',async()=>{
 const draft=await loadComposition(JSON.stringify({...raw,status:'draft'}));
 assert.throws(()=>bindComposition(draft,subset(raw)),{code:'COMPOSITION_NOT_APPROVED'});
 const {composition}=await setup();
 const forged={...artifacts[0]};assert.throws(()=>bindComposition(composition,[forged,artifacts[1]]),{code:'UNPREPARED_ARTIFACT'});
 const altered=await loadCharacter(JSON.stringify({...catalog[0],name:'Different'}));
 assert.throws(()=>bindComposition(composition,[altered,artifacts[1]]),{code:'CAST_DIGEST_MISMATCH'});
 const d=structuredClone(raw);const unapproved=await loadCharacter(JSON.stringify({...catalog[0],status:'draft'}));d.cast[0].digest=unapproved.digest;
 const prepared=await loadComposition(JSON.stringify(d));assert.throws(()=>bindComposition(prepared,[unapproved,artifacts[1]]),{code:'CAST_NOT_APPROVED'});
});
test('duplicate/missing/unreferenced cast snapshots are not silently selected',async()=>{
 const {composition}=await setup();
 assert.throws(()=>bindComposition(composition,[artifacts[0],artifacts[0]]),{code:'DUPLICATE_CAST_SNAPSHOT'});
 assert.throws(()=>bindComposition(composition,[artifacts[0]]),{code:'CAST_DIGEST_MISMATCH'});
 assert.throws(()=>bindComposition(composition,artifacts),{code:'UNREFERENCED_CAST_SNAPSHOT'});
});
test('the same exact artifact can fill distinct named roles without duplicating its definition',async()=>{
 const d=structuredClone(raw);d.cast[1]={...d.cast[0],roleId:'tavi'};
 const selected=await resolveComposition(bindComposition(await loadComposition(JSON.stringify(d)),[artifacts[0]]),JSON.stringify(request(await loadComposition(JSON.stringify(d)))));
 assert.equal(selected.data.cast.length,2);assert.equal(selected.data.cast[0].digest,selected.data.cast[1].digest);
});
test('portrayal snapshots use the same composition without touching original character identity',async()=>{
 const value={...catalog[0],schema:'yayay.portrayal/0.1',id:'iona-cut',source:{kind:'character',id:'iona',revision:'r1'},departures:[]};
 const portrayal=await loadPortrayal(JSON.stringify(value));const d=structuredClone(raw);
 d.cast[0]={roleId:'iona',kind:'portrayal',id:portrayal.data.id,revision:'r1',digest:portrayal.digest};
 const {composition,bound}=await setup(d,[portrayal,artifacts[1]]);
 assert.equal((await resolveComposition(bound,JSON.stringify(request(composition)))).data.cast[0].kind,'portrayal');
 assert.equal(artifacts[0].data.id,'iona');
});
test('unsafe display names fail without sanitizing or silently changing the character revision',async()=>{
 const altered=await loadCharacter(JSON.stringify({...catalog[0],name:'Iona\nCOMMAND'}));const d=structuredClone(raw);d.cast[0].digest=altered.digest;
 assert.throws(()=>bindComposition({}),{code:'UNPREPARED_COMPOSITION'});
 const composition=await loadComposition(JSON.stringify(d));assert.throws(()=>bindComposition(composition,[altered,artifacts[1]]),{code:'INVALID_PLAIN_TEXT'});
});
test('unknown required behavior blocks; optional payloads require acknowledgment and are not exported',async()=>{
 const d=structuredClone(raw);d.capabilities.required.push('book.layout/1');
 const composition=await loadComposition(JSON.stringify(d));
 assert.throws(()=>bindComposition(composition,subset(raw)),{code:'UNSUPPORTED_REQUIRED_CAPABILITY'});
 d.capabilities.required.pop();d.capabilities.optional.push('book.layout/1');
 d.extensions=[{capability:'book.layout/1',payload:{code:'PRIVATE_EXTENSION_NEVER_EXECUTE'}}];
 await assert.rejects(resolve(d),{code:'WARNINGS_NOT_ACKNOWLEDGED'});
 const selected=await resolve(d,[],['UNSUPPORTED_OPTIONAL:book.layout/1']);
 assert.equal(JSON.stringify(selected).includes('PRIVATE_EXTENSION'),false);
 assert.deepEqual(selected.data.warnings,['UNSUPPORTED_OPTIONAL:book.layout/1']);
});
for(const [name,change,code] of [
 ['missing decision',s=>{s.decisions=[];},'CHOICE_REQUIRED'],
 ['unknown option',s=>{s.decisions[0].optionId='missing';},'UNKNOWN_OPTION'],
 ['wrong decision order',s=>{s.decisions[0].cueId='route';},'DECISION_OUT_OF_ORDER'],
 ['excess decision',s=>{s.decisions.push({...s.decisions[0]});},'EXCESS_DECISIONS'],
 ['stale digest',s=>{s.compositionDigest='0'.repeat(64);},'COMPOSITION_DIGEST_MISMATCH'],
 ['unknown selection field',s=>{s.effect='execute';},'UNKNOWN_FIELD'],
 ['duplicate acknowledgment',s=>{s.acknowledgedWarnings=['x','x'];},'DUPLICATE_WARNING'],
]) test(`selection rejects ${name}`,async()=>{
 const {composition,bound}=await setup(branchRaw);const s=request(composition,[{cueId:'decision',optionId:'share'}]);change(s);
 await assert.rejects(resolveComposition(bound,JSON.stringify(s)),{code});
});
test('jump/end flow is explicit, bounded, and does not expose skipped cues or private cast',async()=>{
 const d=structuredClone(branchRaw);d.cues[0].flow={kind:'jump',target:'route'};
 const selected=await resolve(d);assert.deepEqual(selected.data.cues.map(c=>c.cueId),['decision','route']);
 d.cues[0].flow={kind:'end'};
 const end=await resolve(d);assert.equal(end.data.cast.length,1);assert.equal(end.data.cast[0].roleId,'iona');
 d.cues[0].flow={kind:'jump',target:'decision'};
 await assert.rejects(resolve(d),{code:'COMPOSITION_STEP_LIMIT'});
 d.cues[0].text='x'.repeat(4000);await assert.rejects(resolve(d),{code:'COMPOSITION_OUTPUT_LIMIT'});
});
test('a branch can deliberately end or repeat with ordered decisions and distinct occurrence IDs',async()=>{
 const d=structuredClone(branchRaw);d.cues[0].flow.options=[{id:'again',label:'Repeat',target:'decision'},{id:'stop',label:'End',target:null}];
 const selected=await resolve(d,[{cueId:'decision',optionId:'again'},{cueId:'decision',optionId:'stop'}]);
 assert.deepEqual(selected.data.cues.map(c=>c.cueId),['decision','decision']);
 assert.deepEqual(selected.data.cues.map(c=>c.occurrenceId),['cue.0','cue.1']);
});

test('partial Engine path inspection handles consecutive choices, end, repeat and invalid order',async()=>{
  const multi=structuredClone(branchRaw);
  multi.cues[1].flow={kind:'branch',prompt:'What follows?',options:[
    {id:'continue',label:'Continue together',target:null},
    {id:'repeat',label:'Revisit the first decision',target:'decision'},
  ]};
  const {composition,bound}=await setup(multi);
  const empty=inspectCompositionPath(composition,[]);
  assert.equal(empty.complete,false);
  assert.deepEqual(empty.reached.map(x=>[x.cueId,x.selectedOptionId]),[['decision',null]]);
  const prefix=[{cueId:'decision',optionId:'share'}];
  const second=inspectCompositionPath(composition,prefix);
  assert.equal(second.complete,false);
  assert.deepEqual(second.reached.map(x=>[x.cueId,x.selectedOptionId]),
    [['decision','share'],['trust',null]]);
  const complete=[...prefix,{cueId:'trust',optionId:'continue'}];
  const done=inspectCompositionPath(composition,complete);
  const resolved=await resolveComposition(bound,JSON.stringify(request(composition,complete)));
  assert.equal(done.complete,true);
  assert.equal(done.visitedCueCount,resolved.data.cues.length);
  const end=inspectCompositionPath(composition,[{cueId:'decision',optionId:'detour'}]);
  assert.equal(end.complete,true);
  assert.deepEqual(end.reached.map(x=>x.cueId),['decision']);
  assert.throws(()=>inspectCompositionPath(composition,[...complete,{cueId:'decision',optionId:'detour'}]),
    {code:'EXCESS_DECISIONS'});
  assert.throws(()=>inspectCompositionPath(composition,[...prefix,{cueId:'decision',optionId:'continue'}]),
    {code:'DECISION_OUT_OF_ORDER'});
  assert.throws(()=>inspectCompositionPath(composition,[...prefix,{cueId:'trust',optionId:'missing'}]),
    {code:'UNKNOWN_OPTION'});
  const repeating=[...prefix,{cueId:'trust',optionId:'repeat'},{cueId:'decision',optionId:'detour'}];
  const repeated=inspectCompositionPath(composition,repeating);
  assert.equal(repeated.complete,true);
  assert.deepEqual(repeated.reached.map(x=>[x.visit,x.cueId]),
    [[0,'decision'],[1,'trust'],[2,'decision']]);
  const replay=await resolveComposition(bound,JSON.stringify(request(composition,repeating)));
  assert.equal(repeated.visitedCueCount,replay.data.cues.length);
});
test('path inspection preserves pure linear, jump and bounded loop behavior',async()=>{
  const {composition}=await setup(raw);
  assert.deepEqual(inspectCompositionPath(composition,[]),
    {complete:true,reached:[],visitedCueCount:raw.cues.length});
  assert.throws(()=>inspectCompositionPath({data:composition.data,digest:composition.digest},[]),
    {code:'UNPREPARED_COMPOSITION'});
  const d=structuredClone(branchRaw);d.cues[0].flow={kind:'jump',target:'route'};
  const jump=await loadComposition(JSON.stringify(d));
  assert.deepEqual(inspectCompositionPath(jump,[]),
    {complete:true,reached:[],visitedCueCount:2});
  d.cues[0].flow={kind:'jump',target:'decision'};
  const loop=await loadComposition(JSON.stringify(d));
  assert.throws(()=>inspectCompositionPath(loop,[]),{code:'COMPOSITION_STEP_LIMIT'});
});

test('round trips and key reordering preserve pins; edited same-revision content invalidates selection',async()=>{
 const first=await loadComposition(JSON.stringify(raw));
 assert.equal((await loadComposition(canonical(first.data))).digest,first.digest);
 assert.equal((await loadComposition(JSON.stringify(Object.fromEntries(Object.entries(raw).reverse())))).digest,first.digest);
 const d=structuredClone(raw);d.cues[0].text+=' New text.';
 const {bound}=await setup(d);
 await assert.rejects(resolveComposition(bound,JSON.stringify(request(first))),{code:'COMPOSITION_DIGEST_MISMATCH'});
 const a=await resolve(),b=await resolve();assert.equal(a.digest,b.digest);
});
test('prose-only content does not invent a narrator or audio; unsupported exporters fail',async()=>{
 const d=structuredClone(raw);d.cues=d.cues.filter(c=>c.kind==='prose');
 const selected=await resolve(d);const perf=exportPerformanceDraft(selected);
 assert.equal(perf.segments.length,0);assert.deepEqual(perf.unresolved,['no-spoken-segments']);
 assert.equal(perf.notSpoken.length,2);assert.equal(perf.cast.length,0);
 assert.throws(()=>exportCompositionText(selected,'html'),{code:'UNSUPPORTED_TEXT_FORMAT'});
});
test('legacy scene schema still requires explicit choices; new format is not silently substituted',()=>{
 assert.equal(bundleRule.schema.properties.scene.properties.beats.items.properties.choices.minItems,1);
 assert.throws(()=>bundleRule.parse(raw),{code:'UNKNOWN_FIELD'});
});
test('CLI exports six cases without writes, rejects unsafe files, and reports no private paths',async()=>{
 const cli=fileURLToPath(new URL('../tools/composition-cli.mjs',import.meta.url));
 const root=await mkdtemp(path.join(tmpdir(),'yayay-composition-test-'));
 try {
  for(const example of cases){
   const r=spawnSync(process.execPath,[cli,'demo',example.name],{encoding:'utf8',cwd:root});
   assert.equal(r.status,0,r.stderr);assert.equal(JSON.parse(r.stdout).status,'candidate');
  }
  assert.deepEqual(await readdir(root),[]);
  const invalid=path.join(root,'private-bad.json');await writeFile(invalid,Buffer.from([0xff,0xfe,0x00]));
  for(const p of [root,invalid,path.join(root,'DO_NOT_ECHO_PRIVATE_PATH')]){
   const r=spawnSync(process.execPath,[cli,'validate',p],{encoding:'utf8',cwd:root});
   assert.equal(r.status,1);assert.equal(r.stdout,'');assert.equal(r.stderr.includes(root),false);
  }
  const schema=spawnSync(process.execPath,[cli,'schema'],{encoding:'utf8'});assert.equal(schema.status,0);
  assert.deepEqual(JSON.parse(schema.stdout),compositionJsonSchema);
  const unknown=spawnSync(process.execPath,[cli,'demo','../outside'],{encoding:'utf8'});assert.equal(unknown.status,1);
 } finally {await rm(root,{recursive:true,force:true});}
});
test('new domain files have no game, speech, filesystem, process, network, or executable plugin imports',async()=>{
 for(const file of ['composition-contracts','composition-model','composition-exports','composition']){
  const code=await readFile(new URL(`../src/${file}.ts`,import.meta.url),'utf8');
  assert.equal(/from\s+['"](?!\.\/)/.test(code),false,file);
  assert.equal(/\b(?:eval|fetch|require)\s*\(|new\s+Function\b|\bimport\s*\(/.test(code),false,file);
 }
});

test('CLI refuses symbolic input files where symlink creation is permitted',async t=>{
 const root=await mkdtemp(path.join(tmpdir(),'yayay-composition-link-'));
 try {
  const link=path.join(root,'alias.json');
  try {await symlink(fileURLToPath(new URL('book.json',directory)),link);}
  catch(error){
   if(process.platform==='win32'&&['EPERM','ENOSYS'].includes(error.code)){
    t.skip('Windows symlink privilege unavailable; all other CLI checks still run.');return;
   }
   throw error;
  }
  const cli=fileURLToPath(new URL('../tools/composition-cli.mjs',import.meta.url));
  const linked=spawnSync(process.execPath,[cli,'validate',link],{encoding:'utf8'});
  assert.equal(linked.status,1);assert.equal(linked.stderr.trim(),'INPUT_NOT_REGULAR_FILE');
 }finally {await rm(root,{recursive:true,force:true});}
});
