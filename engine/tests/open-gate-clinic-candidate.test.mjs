/** A creative proposal must validate structurally but never self-approve. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {loadCharacter} from '../dist/artifacts.js';
import {loadStory,STORY_CORE_CAPABILITIES} from '../dist/story-contracts.js';
import {loadRelease} from '../dist/releases.js';
import {bindGame} from '../dist/adapters/game-host.js';

const source=new URL('../../content/candidates/open-gate-clinic-01/clinic.json',import.meta.url);
const pinnedFileSha='e3f0c4cb3e1785be19ed90ae2ab45e9ebb340b6b8a018978453f077391abbf7c';
const pinnedStoryDigest='c5c6d2fe4f4574833b38922953207f66bf1a35062a92169bdb9e1940a6a3e303';
const pinnedCharacters=[
 'f6805fa63d47f345d34ed2381ecca751389e1b1187490d39a5e86ed779837b6d',
 '5d3b84bc6c2867df5d89b141b11a6f7ea33190ef07adc2000593d08ee4c3dcde',
];
async function proposal(){
 const input=await readFile(source);
 const hash=createHash('sha256').update(input).digest('hex');
 assert.equal(hash,pinnedFileSha,'reviewed input bytes must match the pinned source');
 return JSON.parse(input.toString('utf8'));
}

test('Open Gate clinic review candidate stays byte-pinned and explicitly unapproved',async()=>{
 const pack=await proposal();
 assert.deepEqual(Object.keys(pack).sort(),['characters','release','schema','story']);
 assert.equal(pack.schema,'open-gate.yayay-clinic-pack/0.1');
 assert.equal(pack.characters.length,2);
 assert.deepEqual(pack.characters.map(c=>c.status),['draft','draft']);
 assert.equal(pack.story.status,'draft');
 assert.equal(pack.release.status,'candidate');
 assert.equal(pack.release.contentDigest,pinnedStoryDigest);
 assert.equal(pack.story.scenes.length,3);
 assert.deepEqual(pack.story.scenes[0].beats[0].choices.map(c=>c.id),['care','talk','wait']);
 assert.deepEqual(pack.story.transitions.slice(0,3).map(x=>x.toSceneId),
  ['care-result','talk-result',null]);
 for(const scene of pack.story.scenes){
  for(const beat of scene.beats)for(const choice of beat.choices)
   assert.deepEqual(choice.effects,[],'candidate cannot install host effects');
 }
 assert(!JSON.stringify(pack).includes('actionId'));
});

test('Open Gate original proposal loads native YAYAY character, story and release contracts',async()=>{
 const pack=await proposal();
 const chars=await Promise.all(pack.characters.map(x=>loadCharacter(JSON.stringify(x))));
 assert.deepEqual(chars.map(c=>c.digest),pinnedCharacters);
 const story=await loadStory(JSON.stringify(pack.story));
 assert.equal(story.digest,pinnedStoryDigest);
 assert.deepEqual(story.data.capabilities.required,STORY_CORE_CAPABILITIES);
 for(let i=0;i<chars.length;i++){
  assert.equal(story.data.cast[i].digest,chars[i].digest);
  assert.equal(story.data.cast[i].id,chars[i].data.id);
 }
 const release=await loadRelease(JSON.stringify(pack.release));
 assert.equal(release.data.content.digest,story.digest);
 assert.equal(release.data.status,'candidate');
});

test('unreviewed original proposal cannot become a prepared or executable game binding',async()=>{
 const pack=await proposal();
 const chars=await Promise.all(pack.characters.map(x=>loadCharacter(JSON.stringify(x))));
 const story=await loadStory(JSON.stringify(pack.story));
 const release=await loadRelease(JSON.stringify(pack.release));
 const binding={schema:'yayay.game-binding/0.1',id:'open-gate-clinic',
  revision:'candidate-r1',instanceId:'clinic-story-review',hostId:'open-gate',
  actorId:'community-review',storyDigest:story.digest,releaseDigest:release.digest,
  roles:[{roleId:'field-care',entityId:'survivor-1'},
         {roleId:'route-scout',entityId:'survivor-2'}],
  actions:[{sceneId:'approach',beatId:'offer',choiceId:'care',actionId:'clinic-care'},
           {sceneId:'approach',beatId:'offer',choiceId:'talk',actionId:'clinic-talk'}],
  supportedCapabilities:[...STORY_CORE_CAPABILITIES],acknowledgedWarnings:[]};
 await assert.rejects(
  bindGame(story,release,chars,JSON.stringify(binding)),
  {code:'CONTENT_NOT_APPROVED'},
  'an assistant-drafted release must not self-authorize a game consumer');
});
