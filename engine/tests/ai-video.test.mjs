import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, readFile, readdir, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import { makeInputs } from '../fixtures/ai-video/inputs.mjs';
import { compileAiVideo, aiVideoBindingJsonSchema } from '../dist/adapters/ai-video.js';
import { loadCharacter } from '../dist/artifacts.js';
import { loadRelease } from '../dist/releases.js';
import { StorySession, restoreStorySession } from '../dist/story-runtime.js';
import { exportAiVideo } from '../tools/export-ai-video.mjs';

const fixture = await makeInputs();
const compile = (input=fixture,binding=input.binding) => compileAiVideo(input.story,input.release,input.characters,JSON.stringify(binding));
const mutate = fn => { const b=structuredClone(fixture.binding); fn(b); return b; };
const digest = bytes => createHash('sha256').update(bytes).digest('hex');

for (const [name,change,code] of [
  ['unknown field', b=>{b.unreviewed=true;},'UNKNOWN_FIELD'],
  ['wrong schema', b=>{b.schema='yayay.ai-video-binding/9';},'INVALID_ENUM'],
  ['unapproved binding', b=>{b.status='candidate';},'INVALID_ENUM'],
  ['changed story pin', b=>{b.storyDigest='b'.repeat(64);},'BINDING_PIN_MISMATCH'],
  ['changed release pin', b=>{b.releaseDigest='b'.repeat(64);},'BINDING_PIN_MISMATCH'],
  ['changed selected path receipt', b=>{b.requestDigest='b'.repeat(64);},'PRODUCTION_REQUEST_CHANGED'],
  ['incomplete path', b=>{b.choices=['reveal'];},'INCOMPLETE_PATH'],
  ['unacknowledged speech capability', b=>{b.acknowledgedWarnings=[];},'WARNING_ACK_REQUIRED'],
  ['unknown capability acknowledgment', b=>{b.acknowledgedWarnings.push('other');},'WARNING_ACK_REQUIRED'],
  ['duplicate cast binding', b=>{b.characters.push(b.characters[0]);},'DUPLICATE_CAST_BINDING'],
  ['missing cast binding', b=>{b.characters.pop();},'CAST_BINDING_MISMATCH'],
  ['duplicate shot', b=>{b.shots.push(b.shots[0]);},'DUPLICATE_SHOT_BINDING'],
  ['missing shot', b=>{b.shots.pop();},'SHOT_BINDING_MISMATCH'],
  ['reordered shots', b=>{b.shots.reverse();},'SHOT_BINDING_MISMATCH'],
  ['zero duration', b=>{b.shots[0].frames=0;},'INVALID_SHOT_TIMING'],
  ['fractional duration', b=>{b.shots[0].frames=1.5;},'INVALID_INTEGER'],
  ['odd canvas', b=>{b.canvas.width=639;},'UNSUPPORTED_CANVAS'],
  ['unsupported frame rate', b=>{b.canvas.fps=120;},'UNSUPPORTED_CANVAS'],
  ['production budget', b=>{b.shots.forEach(s=>{s.frames=18000;});},'PRODUCTION_BUDGET'],
  ['direction silently discarded', b=>{b.shots[0].direction={mode:'none',reason:null};},'DIRECTION_REVIEW_REQUIRED'],
  ['empty omission reason', b=>{b.shots[0].direction.reason=' ';},'DIRECTION_REVIEW_REQUIRED'],
  ['invented omission', b=>{b.shots[1].direction={mode:'omit',reason:'No actual direction exists.'};},'DIRECTION_REVIEW_REQUIRED'],
  ['text card with image', b=>{b.characters[0].image={path:'assets/i.png',sha256:'a'.repeat(64)};},'VISUAL_BINDING_MISMATCH'],
  ['audio without track', b=>{b.audio.mode='pcm-wav';},'AUDIO_BINDING_MISMATCH'],
  ['absolute character path', b=>{b.characters[0].artifactPath='C:/secret.json';},'UNSAFE_MEDIA_PATH'],
  ['trailing newline title', b=>{b.title='Title\n';},'UNSUPPORTED_TEXT_PROFILE'],
  ['unsupported title script', b=>{b.title='\u03a9';},'UNSUPPORTED_TEXT_PROFILE'],
]) test(`binding rejects ${name}`,async()=>{
  await assert.rejects(compile(fixture,mutate(change)),{code});
});

for (const path of ['../secret.png','/tmp/image.png','assets/../secret.png','assets/CON.png','assets/file.png.','assets/a\\b.png','assets/a%20b.png','assets\n/i.png']) {
  test(`reject unsafe media locator ${path}`,async()=>{
    const b=mutate(b=>{b.characters[0].representation='image';b.characters[0].image={path,sha256:'a'.repeat(64)};});
    await assert.rejects(compile(fixture,b),{code:'UNSAFE_MEDIA_PATH'});
  });
}

test('both paths produce real v2 shape from the same pinned story without leaking private source fields',async()=>{
  const alternate=await makeInputs('conceal');
  const a=await compile(),b=await compile(alternate);
  assert.equal(a.project.schema,'ai-video-project/v2');
  assert.equal(a.project.scenes.length,3);
  assert.equal(a.provenance.source.digest,b.provenance.source.digest);
  assert.notEqual(a.project.scenes[2].caption,b.project.scenes[2].caption);
  assert.equal(a.provenance.status,'exported-not-rendered');
  assert.equal(Object.hasOwn(a.project,'provenance'),false);
  for (const marker of ['PRIVATE_BACKGROUND_NOT_FOR_EXPORT','PRIVATE_RELEASE_NOTE','SECRET_NOT_SELECTED','finalNarrativeState']) {
    assert.equal(JSON.stringify(a).includes(marker),false,marker);
  }
  assert.equal(JSON.stringify(a.project).includes('Offers the inspection note.'),false);
  assert.equal(a.provenance.shots[0].directionDecision.mode,'omit');
  assert.equal(Object.hasOwn(a.project,'audio'),false);
  assert.throws(()=>{a.project.scenes[0].frames=1;},TypeError);
});

test('actual character snapshots must match cast hashes, not just IDs and revision labels',async()=>{
  const data=structuredClone(fixture.snapshots[0]); data.summary='Changed without changing r1.';
  const bad=[{roleId:'iona',artifact:await loadCharacter(JSON.stringify(data))},fixture.characters[1]];
  await assert.rejects(compileAiVideo(fixture.story,fixture.release,bad,JSON.stringify(fixture.binding)),{code:'CAST_PIN_MISMATCH'});
  const forged=[{roleId:'iona',artifact:{...fixture.characters[0].artifact}},fixture.characters[1]];
  await assert.rejects(compileAiVideo(fixture.story,fixture.release,forged,JSON.stringify(fixture.binding)),{code:'UNPREPARED_ARTIFACT'});
});

test('release must identify this story and be selectable, not merely carry a matching digest',async()=>{
  for (const [change,code] of [
    [r=>{r.content.id='other';},'RELEASE_SOURCE_MISMATCH'],
    [r=>{r.kind='character';},'RELEASE_SOURCE_MISMATCH'],
    [r=>{r.status='deprecated';},'RELEASE_NOT_SELECTABLE'],
    [r=>{r.status='candidate';},'RELEASE_NOT_SELECTABLE'],
    [r=>{r.capabilities.required=[];},'RELEASE_CAPABILITY_MISMATCH'],
    [r=>{r.capabilities.required.push('game.effect/1');},'RELEASE_NOT_SELECTABLE'],
  ]) {
    const data=structuredClone(fixture.releaseData);change(data);
    const release=await loadRelease(JSON.stringify(data));
    const b=mutate(b=>{b.releaseDigest=release.digest;});
    await assert.rejects(compileAiVideo(fixture.story,release,fixture.characters,JSON.stringify(b)),{code});
  }
});

test('images and PCM audio remain explicit hash-pinned media references',async()=>{
  const b=mutate(b=>{
    b.characters[0].representation='image';b.characters[0].image={path:'assets/iona.png',sha256:'a'.repeat(64)};
    b.audio={mode:'pcm-wav',track:{path:'audio/take.wav',sha256:'b'.repeat(64),startFrame:12,trimFrames:24,gainPermille:600}};
  });
  const out=await compile(fixture,b);
  assert.equal(out.project.assets['cast-0'].sha256,'a'.repeat(64));
  assert.equal(out.project.audio.start_frame,12);
  assert.equal(out.project.audio.gain,0.6);
  assert.equal(out.project.audio.trim_frames,24);
  assert.equal(out.media.length,2);
  b.audio.track.startFrame=108;
  await assert.rejects(compile(fixture,b),{code:'INVALID_AUDIO_TIMING'});
});

test('case-colliding media cannot form a Windows-ambiguous package',async()=>{
  const b=mutate(b=>{b.characters.forEach((c,i)=>{c.representation='image';c.image={path:i?'assets/Portrait.png':'assets/portrait.png',sha256:'a'.repeat(64)};});});
  await assert.rejects(compile(fixture,b),{code:'MEDIA_CASE_COLLISION'});
});

test('game session remains independent and rejection does not advance the same source used for video',()=>{
  const run=new StorySession(fixture.story);
  const command={id:'attempt',sceneId:'bridge',choiceId:'reveal',expectedSequence:0};
  const before=run.state();run.propose(command);run.acknowledge(command,{id:'host-no',accepted:'no'});
  assert.deepEqual(run.state(),before);
  run.acknowledge({...command,id:'retry'},{id:'host-yes',accepted:'yes'});
  assert.equal(run.state().sceneId,'workshop');
  assert.deepEqual(run.current().choices.map(x=>x.id),['repair']);
  assert.deepEqual(restoreStorySession(fixture.story,run.save()).state(),run.state());
});

test('binding schema is strict, generated and frozen',()=>{
  assert.equal(aiVideoBindingJsonSchema.additionalProperties,false);
  assert.equal(aiVideoBindingJsonSchema.properties.shots.items.additionalProperties,false);
  assert.throws(()=>aiVideoBindingJsonSchema.properties.status.enum.push('candidate'),TypeError);
});

async function workspace() {
  const root=await mkdtemp(join(tmpdir(),'yayay-ai-video-'));
  await mkdir(join(root,'characters'));
  for(const data of fixture.snapshots) await writeFile(join(root,'characters',`${data.id}.json`),JSON.stringify(data));
  await writeFile(join(root,'story.json'),JSON.stringify(fixture.storyData));
  await writeFile(join(root,'release.json'),JSON.stringify(fixture.releaseData));
  await writeFile(join(root,'binding.json'),JSON.stringify(fixture.binding));
  return root;
}
const doExport=(root,out)=>exportAiVideo(join(root,'story.json'),join(root,'release.json'),join(root,'binding.json'),root,out);

test('export creates a new production and sidecar, preserves inputs and refuses existing output',async()=>{
  const root=await workspace();
  try {
    const original=await readFile(join(root,'story.json'));
    const out=join(root,'export');
    const result=await doExport(root,out);
    assert.equal(result.status,'EXPORTED_NOT_RENDERED');
    assert.deepEqual((await readdir(join(out,'production'))),['project.json']);
    const provenance=JSON.parse(await readFile(join(out,'provenance.json')));
    assert.equal(provenance.status,'exported-not-rendered');
    assert.equal(provenance.projectFileSha256,digest(await readFile(join(out,'production','project.json'))));
    assert.deepEqual(await readFile(join(root,'story.json')),original);
    const before=await readFile(join(out,'production','project.json'));
    await assert.rejects(doExport(root,out),{code:'EEXIST'});
    assert.deepEqual(await readFile(join(out,'production','project.json')),before);
    assert.equal((await readdir(out)).includes('.incomplete'),false);
  } finally { await rm(root,{recursive:true,force:true}); }
});

test('media hash mismatch fails before creating an output directory',async()=>{
  const root=await workspace();
  try {
    await mkdir(join(root,'assets'));await writeFile(join(root,'assets','i.png'),'wrong bytes');
    const binding=mutate(b=>{b.characters[0].representation='image';b.characters[0].image={path:'assets/i.png',sha256:'a'.repeat(64)};});
    await writeFile(join(root,'binding.json'),JSON.stringify(binding));
    await assert.rejects(doExport(root,join(root,'out')),{code:'MEDIA_HASH_MISMATCH'});
    assert.equal((await readdir(root)).includes('out'),false);
  } finally { await rm(root,{recursive:true,force:true}); }
});

test('referenced symlink cannot import an unrelated file',async t=>{
  const root=await workspace();
  try {
    const bytes=Buffer.from('unrelated');await writeFile(join(root,'outside.png'),bytes);
    await mkdir(join(root,'assets'));
    try { await symlink(join(root,'outside.png'),join(root,'assets','i.png')); }
    catch(error){
      if(process.platform==='win32'&&['EPERM','ENOSYS'].includes(error.code)){
        t.skip('Windows symlink privilege unavailable; linked-input assertion not executable.');return;
      }
      throw error;
    }
    const b=mutate(b=>{b.characters[0].representation='image';b.characters[0].image={path:'assets/i.png',sha256:digest(bytes)};});
    await writeFile(join(root,'binding.json'),JSON.stringify(b));
    await assert.rejects(doExport(root,join(root,'out')),{code:'LINKED_INPUT_REJECTED'});
  } finally { await rm(root,{recursive:true,force:true}); }
});

test('CLI usage failures are explicit and avoid native filesystem error disclosure',()=>{
  const cli=fileURLToPath(new URL('../tools/export-ai-video.mjs',import.meta.url));
  const result=spawnSync(process.execPath,[cli],{encoding:'utf8'});
  assert.equal(result.status,1);
  assert.match(result.stderr,/USAGE_STORY_RELEASE_BINDING_INPUTROOT_NEWOUTPUT/);
  const missing=spawnSync(process.execPath,[cli,'missing-story','missing-release','missing-binding','missing-root','new-output'],{encoding:'utf8'});
  assert.equal(missing.status,1);assert.equal(missing.stderr.trim(),'EXPORT_IO_ERROR');
});

for (const [name, paths, code] of [
  ['directory case collision',['assets/a.png','Assets/b.png'],'MEDIA_CASE_COLLISION'],
  ['file versus directory collision',['assets/a.png','assets/a.png/b.png'],'MEDIA_PATH_CONFLICT'],
]) test(name,async()=>{
  const b=mutate(b=>{b.characters.forEach((c,i)=>{c.representation='image';c.image={path:paths[i],sha256:'a'.repeat(64)};});});
  await assert.rejects(compile(fixture,b),{code});
});

test('CLI retains consumer-recognized in-progress marker until the export commit point',async()=>{
  const code=await readFile(new URL('../tools/export-ai-video.mjs',import.meta.url),'utf8');
  assert.ok(code.indexOf("writeFile(join(production,'.importing')") < code.indexOf("writeFile(join(production,'project.json')"));
  assert.ok(code.indexOf("writeFile(join(out,'provenance.json')") < code.indexOf("unlink(join(production,'.importing'))"));
});
