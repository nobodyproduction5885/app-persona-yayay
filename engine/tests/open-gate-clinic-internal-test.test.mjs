/** Explicit owner authorization applies to an immutable private-test revision only. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {loadCharacter} from '../dist/artifacts.js';
import {loadStory,STORY_CORE_CAPABILITIES} from '../dist/story-contracts.js';
import {loadRelease} from '../dist/releases.js';
import {bindGame,gameView,newGameCheckpoint} from '../dist/adapters/game-host.js';

const privateFile=new URL('../../content/internal-test/open-gate-clinic-01/clinic.json',import.meta.url);
const r2File=new URL('../../content/candidates/open-gate-clinic-02/clinic.json',import.meta.url);
const r1File=new URL('../../content/candidates/open-gate-clinic-01/clinic.json',import.meta.url);
const sha=b=>createHash('sha256').update(b).digest('hex');
const PRIVATE='e774a70530a6f0558c5e0cfb860c6286c3b7fd6e589fdc53d3d3cc038a24133b';
const R2='59c45d8e3a3c865266fc872c2924ba315802ac684fcc4c5ee0bf4503ccf216c1';
const R1='e3f0c4cb3e1785be19ed90ae2ab45e9ebb340b6b8a018978453f077391abbf7c';
const STORY='b13158d6d77fb882f03d9c607aeb684c6c92838982cb3e46c91d5471a267906c';
const CHARACTERS=[
 {id:'carys-fenlow',digest:'9830b87f2dd0b34db71f9c50b457587424944aff2b135fb6bba62b49057e310b'},
 {id:'dellan-rook',digest:'de1b9dfa3a59883e0d52ac18c24e90cc934a882b860820cac50cc4077ab74593'},
];
async function source(){
 const [now,old,first]=await Promise.all([readFile(privateFile),readFile(r2File),readFile(r1File)]);
 assert.equal(sha(now),PRIVATE);
 assert.equal(sha(old),R2,'historical unapproved r2 must remain immutable');
 assert.equal(sha(first),R1,'historical unapproved r1 must remain immutable');
 return {pack:JSON.parse(now.toString('utf8')),old:JSON.parse(old.toString('utf8'))};
}

test('private owner approval is separately revised and has no public grant',async()=>{
 const {pack,old}=await source();
 assert.deepEqual(pack.characters.map(x=>[x.id,x.name,x.revision,x.status]),[
  ['carys-fenlow','Carys Fenlow','internal-test-r1','approved'],
  ['dellan-rook','Dellan Rook','internal-test-r1','approved']]);
 assert.deepEqual(old.characters.map(x=>x.status),['draft','draft']);
 assert.equal(old.story.status,'draft');assert.equal(old.release.status,'candidate');
 assert.equal(pack.story.revision,'internal-test-r1');assert.equal(pack.story.status,'approved');
 assert.equal(pack.release.revision,'internal-test-r1');assert.equal(pack.release.status,'approved');
 assert.match(pack.release.notes,/private tests in disposable game worlds/i);
 assert.match(pack.release.notes,/no public or commercial publication/i);
});

test('three spoken lines unchanged; passage event and arc are consistent',async()=>{
 const {pack,old}=await source();
 assert.deepEqual(pack.story.scenes.map(s=>s.beats[0].text),
  old.story.scenes.map(s=>s.beats[0].text));
 assert.deepEqual(pack.story.scenes[0].beats[0].choices.map(x=>x.id),['care','talk','wait']);
 assert.equal(pack.story.scenes[0].beats[0].choices[1].events[0].id,'clinic-passage-negotiated');
 assert.equal(pack.story.scenes[2].beats[0].requires[0].eventId,'clinic-passage-negotiated');
 assert.match(pack.story.arcs[0].plannedResolution,/negotiated passage/);
 assert.equal(pack.story.transitions.find(t=>t.choiceId==='wait').toSceneId,null);
 assert.equal(JSON.stringify(pack).includes('clinic-route-chosen'),false);
 for(const s of pack.story.scenes)for(const b of s.beats)for(const c of b.choices)
  assert.deepEqual(c.effects,[],'authored source cannot introduce game effects');
});

test('canonical character/story/release hashes and cast references are pinned',async()=>{
 const {pack}=await source();
 const artifacts=await Promise.all(pack.characters.map(c=>loadCharacter(JSON.stringify(c))));
 assert.deepEqual(artifacts.map(x=>({id:x.data.id,digest:x.digest})),CHARACTERS);
 const story=await loadStory(JSON.stringify(pack.story));
 assert.equal(story.digest,STORY);
 assert.deepEqual(story.data.cast.map(x=>x.digest),artifacts.map(x=>x.digest));
 assert.deepEqual(story.data.capabilities.required,STORY_CORE_CAPABILITIES);
 const release=await loadRelease(JSON.stringify(pack.release));
 assert.equal(release.data.content.digest,story.digest);
 assert.equal(release.data.contentDigest,story.digest);
 assert.equal(release.data.status,'approved');
});

test('private approved scene binds game-owned NPC roles without aliasing survivors',async()=>{
 const {pack}=await source();
 const artifacts=await Promise.all(pack.characters.map(x=>loadCharacter(JSON.stringify(x))));
 const story=await loadStory(JSON.stringify(pack.story));
 const release=await loadRelease(JSON.stringify(pack.release));
 const binding={schema:'yayay.game-binding/0.1',id:'open-gate-clinic',
  revision:'internal-test-r1',instanceId:'clinic-story-internal-test',hostId:'open-gate',
  actorId:'community-private-test',storyDigest:story.digest,releaseDigest:release.digest,
  roles:[{roleId:'field-care',entityId:'npc-clinic-carys-fenlow'},
   {roleId:'route-scout',entityId:'npc-clinic-dellan-rook'}],
  actions:[{sceneId:'approach',beatId:'offer',choiceId:'care',actionId:'clinic-care'},
   {sceneId:'approach',beatId:'offer',choiceId:'talk',actionId:'clinic-talk'}],
  supportedCapabilities:[...STORY_CORE_CAPABILITIES],acknowledgedWarnings:[]};
 const definition=await bindGame(story,release,artifacts,JSON.stringify(binding));
 const view=gameView(definition,newGameCheckpoint(definition),0);
 assert.equal(view.dialogue.speaker.name,'Carys Fenlow');
 assert.equal(view.dialogue.speaker.entityId,'npc-clinic-carys-fenlow');
 assert.deepEqual(view.dialogue.choices.map(x=>x.id),['care','talk','wait']);
});
