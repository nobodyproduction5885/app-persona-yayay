import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { characterJsonSchema, compileStoryProduction, diffJson, loadCharacter, loadPortrayal, loadStory, portrayalJsonSchema, preflightStory, restoreStorySession, STORY_CORE_CAPABILITIES, StorySession, storyJsonSchema } from '../dist/index.js';

const read = async name => readFile(new URL(`../fixtures/${name}`, import.meta.url), 'utf8');
const characterText = await read('iona-character.json');
const portrayalText = await read('iona-portrayal.json');
const source = JSON.parse(await read('crossing-story.json'));
const changed = fn => { const copy=structuredClone(source); fn(copy); return JSON.stringify(copy); };
const story = await loadStory(JSON.stringify(source));
const cmd = (id, sceneId, choiceId, expectedSequence) => ({id,sceneId,choiceId,expectedSequence});
const yes = id => ({id,accepted:'yes'}); const no = id => ({id,accepted:'no'});

test('character and portrayal revisions are strict, frozen and independently pinned', async () => {
  const character=await loadCharacter(characterText), portrayal=await loadPortrayal(portrayalText);
  assert.equal(character.data.name,'Iona'); assert.equal(character.digest.length,64);
  assert.notEqual(character.digest,portrayal.digest);
  assert.throws(()=>{ character.data.name='changed'; },TypeError);
  assert.equal(characterJsonSchema.additionalProperties,false); assert.equal(portrayalJsonSchema.additionalProperties,false);
});

test('character duplicate knowledge references and portrayal self-source fail closed', async () => {
  const c=JSON.parse(characterText); c.behavior.knowledgeRefs.push('bridge-fault');
  await assert.rejects(loadCharacter(JSON.stringify(c)),{code:'DUPLICATE_ID'});
  const p=JSON.parse(portrayalText); p.source={kind:'character',id:p.id,revision:p.revision};
  await assert.rejects(loadPortrayal(JSON.stringify(p)),{code:'SELF_SOURCE'});
});

test('story contract is strict and records chronology separately from presentation', () => {
  assert.equal(storyJsonSchema.additionalProperties,false);
  const workshop=story.data.scenes.find(x=>x.id==='workshop');
  assert.equal(workshop.presentationOrder,1); assert.equal(workshop.chronologyOrder,2);
  assert.notEqual(workshop.presentationOrder,workshop.chronologyOrder);
});

for(const [name,mutate,code] of [
  ['unknown field',x=>{x.hidden=true;},'UNKNOWN_FIELD'],
  ['missing core capability',x=>{x.capabilities.required.pop();},'MISSING_CORE_CAPABILITY'],
  ['duplicate presentation order',x=>{x.scenes[1].presentationOrder=0;},'DUPLICATE_PRESENTATION_ORDER'],
  ['arc cycle',x=>{x.arcs[0].parentId='trust';},'ARC_CYCLE'],
  ['unknown event condition',x=>{x.scenes[1].beats[0].choices[0].requires[0].eventId='missing';},'UNKNOWN_EVENT'],
  ['invalid condition fields',x=>{x.scenes[1].beats[0].choices[0].requires[0].roleId='iona';},'INVALID_CONDITION_FIELDS'],
  ['missing terminal transition',x=>{x.transitions=x.transitions.filter(t=>t.choiceId!=='finish-trust');},'MISSING_TERMINAL_TRANSITION'],
  ['transition from nonterminal choice',x=>{x.transitions.push({fromSceneId:'bridge',choiceId:'reveal',toSceneId:'workshop'});},'TRANSITION_FROM_NONTERMINAL_CHOICE'],
  ['unknown speaker',x=>{x.scenes[0].beats[0].speaker='missing';},'UNKNOWN_SPEAKER'],
  ['unsourced imported fact',x=>{x.facts[0].provenance.category='imported';},'SOURCE_REFERENCE_REQUIRED'],
]) test(`story rejects ${name}`,async()=>{ await assert.rejects(loadStory(changed(mutate)),{code}); });

test('story preflight warns on optional speech and blocks unknown required game support', async () => {
  assert.deepEqual(preflightStory(story,STORY_CORE_CAPABILITIES).warnings,['UNSUPPORTED_OPTIONAL:speech.delivery/1']);
  const extended=await loadStory(changed(x=>{x.capabilities.required.push('game.relationship/1'); x.extensions.push({capability:'game.relationship/1',payload:{}});}));
  assert.deepEqual(preflightStory(extended,STORY_CORE_CAPABILITIES).missing,['game.relationship/1']);
  assert.throws(()=>new StorySession(extended),{code:'UNSUPPORTED_REQUIRED_CAPABILITY'});
});

test('reveal path carries knowledge and narrative events across scenes', () => {
  const run=new StorySession(story);
  assert.equal(run.contextFor('tavi').knownFacts.length,0);
  run.acknowledge(cmd('1','bridge','reveal',0),yes('r1'));
  assert.equal(run.contextFor('tavi').knownFacts.length,1);
  run.acknowledge(cmd('2','bridge','continue-reveal',1),yes('r2'));
  assert.equal(run.state().sceneId,'workshop');
  assert.deepEqual(run.current().choices.map(x=>x.id),['acknowledge-trust']);
  assert.equal(run.contextFor('iona').events[0].id,'trust-shared');
  run.acknowledge(cmd('3','workshop','acknowledge-trust',2),yes('r3'));
  run.acknowledge(cmd('4','workshop','finish-trust',3),yes('r4'));
  assert.equal(run.current(),null); assert.deepEqual(run.state().eventIds,['trust-advanced','trust-shared']);
});

test('conceal path produces different later dialogue without leaking the secret', () => {
  const run=new StorySession(story);
  run.acknowledge(cmd('1','bridge','conceal',0),yes('r1'));
  run.acknowledge(cmd('2','bridge','continue-conceal',1),yes('r2'));
  assert.deepEqual(run.current().choices.map(x=>x.id),['ask-why']);
  assert.equal(run.contextFor('tavi').knownFacts.length,0);
  run.acknowledge(cmd('3','workshop','ask-why',2),yes('r3'));
  assert.match(run.current().text,/without telling me why/);
});

test('host rejection leaves scene, knowledge, events and sequence unchanged', () => {
  const run=new StorySession(story); const before=run.state();
  const proposal=run.propose(cmd('1','bridge','reveal',0)); assert.equal(proposal.toBeatId,'disclosure');
  assert.equal(run.acknowledge(cmd('1','bridge','reveal',0),no('r1')).outcome,'rejected');
  assert.deepEqual(run.state(),before); assert.equal(run.contextFor('tavi').knownFacts.length,0);
});

test('story save/restore replays exact accepted state and rejects altered source', async () => {
  const run=new StorySession(story); run.acknowledge(cmd('1','bridge','reveal',0),yes('r1')); run.acknowledge(cmd('2','bridge','continue-reveal',1),yes('r2'));
  const restored=restoreStorySession(story,run.save()); assert.deepEqual(restored.state(),run.state());
  const altered=await loadStory(changed(x=>{x.scenes[0].beats[0].text='Changed.';}));
  assert.throws(()=>restoreStorySession(altered,run.save()),{code:'STORY_DIGEST_MISMATCH'});
});

test('stale scene, stale sequence and duplicate command IDs fail closed', () => {
  const run=new StorySession(story); run.acknowledge(cmd('1','bridge','reveal',0),yes('r1'));
  assert.throws(()=>run.propose(cmd('2','workshop','continue-reveal',1)),{code:'STALE_SCENE'});
  assert.throws(()=>run.propose(cmd('2','bridge','continue-reveal',0)),{code:'STALE_COMMAND'});
  assert.throws(()=>run.propose(cmd('1','bridge','continue-reveal',1)),{code:'COMMAND_ALREADY_RECORDED'});
});

test('multi-scene production compiles an exact complete authored path', () => {
  const output=compileStoryProduction(story,['reveal','continue-reveal','acknowledge-trust','finish-trust']);
  assert.equal(output.lines.length,4); assert.equal(output.lines[0].sceneId,'bridge'); assert.equal(output.lines[2].sceneId,'workshop');
  assert.equal(output.lines[0].spokenText.includes('folded'),false); assert.equal(output.lines[0].direction,'Holds a folded inspection note.');
  assert.deepEqual(output.finalNarrativeState.eventIds,['trust-advanced','trust-shared']);
  assert.equal(output.status,'candidate');
});

test('production refuses incomplete paths and host effects', async () => {
  assert.throws(()=>compileStoryProduction(story,['reveal']),{code:'INCOMPLETE_PATH'});
  const withEffect=await loadStory(changed(x=>{ x.capabilities.required.push('game.relationship/1'); x.extensions.push({capability:'game.relationship/1',payload:{}}); x.scenes[0].beats[0].choices[0].effects.push({capability:'game.relationship/1',payload:{delta:1}}); }));
  assert.throws(()=>compileStoryProduction(withEffect,['reveal','continue-reveal','acknowledge-trust','finish-trust']),{code:'UNSUPPORTED_REQUIRED_CAPABILITY'});
});

test('diffJson returns exact changed leaf paths and is bounded', () => {
  const a={name:'Iona',speech:{style:'measured'},values:['care']}; const b={name:'Iona',speech:{style:'terse'},values:['care','honesty']};
  const diff=diffJson(a,b); assert.deepEqual(diff.map(x=>x.path),['$.speech.style','$.values']);
  assert.throws(()=>diffJson(a,b,1),{code:'DIFF_LIMIT'});

  // Opt-in for authoring: precise array item changes, with the same bound.
  const indexed=diffJson(a,b,1000,{traverseArrays:true});
  assert.deepEqual(indexed.map(x=>x.path),['$.speech.style','$.values.1']);
  assert.deepEqual(indexed.find(x=>x.path==='$.values.1')?.after,'honesty');
  assert.throws(()=>diffJson(a,b,1,{traverseArrays:true}),{code:'DIFF_LIMIT'});
});
