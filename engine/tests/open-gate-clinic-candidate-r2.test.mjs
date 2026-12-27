/** Candidate-r2 continues an independent, unapproved story revision without changing r1. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {loadCharacter} from '../dist/artifacts.js';
import {loadStory, STORY_CORE_CAPABILITIES} from '../dist/story-contracts.js';
import {loadRelease} from '../dist/releases.js';
import {bindGame} from '../dist/adapters/game-host.js';

const earlier=new URL('../../content/candidates/open-gate-clinic-01/clinic.json',import.meta.url);
const current=new URL('../../content/candidates/open-gate-clinic-02/clinic.json',import.meta.url);
const sha=buffer=>createHash('sha256').update(buffer).digest('hex');
const R1_FILE='e3f0c4cb3e1785be19ed90ae2ab45e9ebb340b6b8a018978453f077391abbf7c';
const R2_FILE='59c45d8e3a3c865266fc872c2924ba315802ac684fcc4c5ee0bf4503ccf216c1';
const R1_STORY='c5c6d2fe4f4574833b38922953207f66bf1a35062a92169bdb9e1940a6a3e303';
const R2_STORY='b88c28271f9ba985f182efd01461dfbac8a3ad7fd3f3d813785dcac0cfffa5aa';
const CHAR_DIGESTS=[
 'f6805fa63d47f345d34ed2381ecca751389e1b1187490d39a5e86ed779837b6d',
 '5d3b84bc6c2867df5d89b141b11a6f7ea33190ef07adc2000593d08ee4c3dcde',
];

async function readCandidates(){
 const [oldBytes,newBytes]=await Promise.all([readFile(earlier),readFile(current)]);
 assert.equal(sha(oldBytes),R1_FILE,'historical r1 must be immutable');
 assert.equal(sha(newBytes),R2_FILE,'r2 exact bytes must be independently pinned');
 return {old:JSON.parse(oldBytes.toString('utf8')),pack:JSON.parse(newBytes.toString('utf8'))};
}

test('r2 preserves independent unapproved character snapshots and historical r1',async()=>{
 const {old,pack}=await readCandidates();
 assert.deepEqual(pack.characters,old.characters);
 assert.deepEqual(pack.story.cast,old.story.cast);
 assert.deepEqual(pack.characters.map(c=>c.status),['draft','draft']);
 assert.deepEqual(pack.characters.map(c=>c.revision),['candidate-r1','candidate-r1']);
 assert.equal(pack.story.status,'draft');assert.equal(pack.release.status,'candidate');
 assert.equal(pack.story.revision,'candidate-r2');assert.equal(pack.release.revision,'candidate-r2');
 assert.equal(old.story.revision,'candidate-r1');assert.equal(old.release.revision,'candidate-r1');
 assert.equal(old.release.contentDigest,R1_STORY);
 assert.equal(pack.release.contentDigest,R2_STORY);
 assert.notEqual(pack.release.contentDigest,old.release.contentDigest);
 assert.equal(pack.release.content.revision,'candidate-r2');
});

test('r2 describes only existing clinic outcomes and makes no-action terminal',async()=>{
 const {pack}=await readCandidates();
 const scenes=pack.story.scenes;
 assert.equal(scenes.length,3);
 assert.match(scenes[0].beats[0].text,/Ruth.*injured travelers.*holdouts.*clinic exit/i);
 assert.match(scenes[1].beats[0].text,/medical aid.*Ruth and the travelers are safe/i);
 assert.match(scenes[2].beats[0].text,/holdouts agreed.*Ruth is coming/i);
 const choices=scenes[0].beats[0].choices;
 assert.deepEqual(choices.map(x=>x.id),['care','talk','wait']);
 assert.deepEqual(choices.map(x=>x.label),[
  'Offer medical aid','Negotiate safe passage','End this conversation (no mission action)']);
 assert.deepEqual(pack.story.transitions.filter(t=>t.fromSceneId==='approach')
  .map(t=>[t.choiceId,t.toSceneId]),[
   ['care','care-result'],['talk','talk-result'],['wait',null]]);
 for(const s of scenes)for(const b of s.beats)for(const c of b.choices)
  assert.deepEqual(c.effects,[],'author cannot smuggle game actions into a narrative');
 assert.equal(JSON.stringify(pack).includes('"actionId"'),false);
});

test('r2 passes prepared YAYAY character, story and candidate release contracts',async()=>{
 const {pack}=await readCandidates();
 const artifacts=await Promise.all(pack.characters.map(c=>loadCharacter(JSON.stringify(c))));
 assert.deepEqual(artifacts.map(c=>c.digest),CHAR_DIGESTS);
 const story=await loadStory(JSON.stringify(pack.story));
 assert.equal(story.digest,R2_STORY);
 assert.deepEqual(story.data.capabilities.required,STORY_CORE_CAPABILITIES);
 assert.deepEqual(story.data.cast.map(x=>x.digest),CHAR_DIGESTS);
 const release=await loadRelease(JSON.stringify(pack.release));
 assert.equal(release.data.content.digest,story.digest);
 assert.equal(release.data.contentDigest,story.digest);
 assert.equal(release.data.status,'candidate');
});

test('r2 cannot turn independent draft characters into authorized game actors',async()=>{
 const {pack}=await readCandidates();
 const artifacts=await Promise.all(pack.characters.map(c=>loadCharacter(JSON.stringify(c))));
 const story=await loadStory(JSON.stringify(pack.story));
 const release=await loadRelease(JSON.stringify(pack.release));
 const binding={schema:'yayay.game-binding/0.1',id:'open-gate-clinic',
  revision:'candidate-r2',instanceId:'clinic-story-review-r2',hostId:'open-gate',
  actorId:'community-review',storyDigest:story.digest,releaseDigest:release.digest,
  roles:[{roleId:'field-care',entityId:'survivor-1'},
   {roleId:'route-scout',entityId:'survivor-2'}],
  actions:[{sceneId:'approach',beatId:'offer',choiceId:'care',actionId:'clinic-care'},
   {sceneId:'approach',beatId:'offer',choiceId:'talk',actionId:'clinic-talk'}],
  supportedCapabilities:[...STORY_CORE_CAPABILITIES],acknowledgedWarnings:[]};
 await assert.rejects(bindGame(story,release,artifacts,JSON.stringify(binding)),
  {code:'CONTENT_NOT_APPROVED'},'game casting cannot be created by an unapproved YAYAY draft');
});
