import assert from 'node:assert/strict';
import test from 'node:test';
import {readFile} from 'node:fs/promises';
import {loadCharacter} from '../dist/artifacts.js';
import {loadStory, STORY_CORE_CAPABILITIES} from '../dist/story-contracts.js';
import {StorySession, restoreStorySession} from '../dist/story-runtime.js';
import {compositionFromStoryPath} from '../dist/composition-story-adapter.js';
import {bindComposition, loadComposition, resolveComposition, exportCompositionText} from '../dist/composition.js';

const catalog=JSON.parse(await readFile(new URL('../fixtures/composition/characters.json',import.meta.url),'utf8'));
const artifacts=await Promise.all(catalog.slice(0,2).map(c=>loadCharacter(JSON.stringify(c))));
const source=JSON.parse(await readFile(new URL('../fixtures/composition/legacy-story.json',import.meta.url),'utf8'));
const story=await loadStory(JSON.stringify(source));
const header={id:'selected-book-excerpt',revision:'r1',title:'The conversation'};

test('conversion follows real legacy conditions, preserves text and pins, and returns a draft with losses',async()=>{
 const before=JSON.stringify(story.data);
 const result=await compositionFromStoryPath(story,['share','finish'],header);
 assert.equal(result.composition.data.status,'draft');
 assert.equal(result.report.reversible,false);assert.equal(result.report.requiresReview,true);
 assert.equal(result.report.source.digest,story.digest);
 assert.equal(result.report.mapping[1].sourceSceneId,'reply');
 assert.deepEqual(result.composition.data.cues.map(c=>c.text),['The support is cracked.','Thank you for telling me.']);
 assert.equal(result.composition.data.cues[0].direction,'Shows the note.');
 assert.equal(JSON.stringify(result).includes('PRIVATE_KNOWLEDGE'),false);
 assert.ok(result.report.notCopied.includes('facts-and-knowledge-state'));
 assert.ok(result.report.notCopied.includes('arc-hierarchy'));
 assert.ok(result.composition.data.cues.every(c=>!('flow' in c)));
 assert.equal(JSON.stringify(story.data),before);
 assert.throws(()=>bindComposition(result.composition,artifacts),{code:'COMPOSITION_NOT_APPROVED'});
});
test('deliberate post-conversion approval can export the excerpt without the original story runtime',async()=>{
 const {composition}=await compositionFromStoryPath(story,['share','finish'],header);
 const approved=await loadComposition(JSON.stringify({...composition.data,status:'approved'}));
 const bound=bindComposition(approved,artifacts);
 const selected=await resolveComposition(bound,JSON.stringify({schema:'yayay.composition-selection/0.1',compositionDigest:approved.digest,decisions:[],acknowledgedWarnings:[]}));
 assert.equal(selected.data.cues.length,2);assert.equal(selected.data.decisions.length,0);
 assert.match(exportCompositionText(selected,'manuscript').text,/Thank you for telling me\./);
});
test('blocked legacy knowledge transition is not flattened into an apparently valid excerpt',async()=>{
 const altered=structuredClone(source);altered.scenes[0].beats[0].choices[0].reveals=[];
 const blocked=await loadStory(JSON.stringify(altered));
 await assert.rejects(compositionFromStoryPath(blocked,['share','finish'],header),{code:'CHOICE_UNAVAILABLE'});
});
test('conversion rejects unsupported host behavior, optional losses, incomplete and excess paths',async()=>{
 const host=structuredClone(source);host.capabilities.required.push('game.inventory/1');
 await assert.rejects(compositionFromStoryPath(await loadStory(JSON.stringify(host)),['share','finish'],header),{code:'UNSUPPORTED_REQUIRED_CAPABILITY'});
 const optional=structuredClone(source);optional.capabilities.optional.push('speech.delivery/1');
 await assert.rejects(compositionFromStoryPath(await loadStory(JSON.stringify(optional)),['share','finish'],header),{code:'CONVERSION_REQUIRES_CAPABILITY_REVIEW'});
 await assert.rejects(compositionFromStoryPath(story,['share'],header),{code:'INCOMPLETE_PATH'});
 await assert.rejects(compositionFromStoryPath(story,['share','finish','finish'],header),{code:'EXCESS_PATH_CHOICES'});
});
test('conversion rejects forged prepared stories and invalid header or path input',async()=>{
 await assert.rejects(compositionFromStoryPath({...story},['share','finish'],header),{code:'UNPREPARED_STORY'});
 await assert.rejects(compositionFromStoryPath(story,['share','finish'],{...header,overwrite:true}),{code:'UNKNOWN_FIELD'});
 await assert.rejects(compositionFromStoryPath(story,'share',header),{code:'INVALID_ARRAY'});
 await assert.rejects(compositionFromStoryPath(story,[],header),{code:'INVALID_ARRAY'});
});
test('legacy game-style rejection/replay semantics remain intact alongside new linear composition',()=>{
 const session=new StorySession(story,STORY_CORE_CAPABILITIES);
 const command={id:'a',sceneId:'approach',choiceId:'share',expectedSequence:0};
 const before=session.state();
 session.acknowledge(command,{id:'r-a',accepted:'no'});
 assert.deepEqual(session.state(),before);
 const restored=restoreStorySession(story,session.save());
 restored.acknowledge({...command,id:'b'},{id:'r-b',accepted:'yes'});
 assert.equal(restored.current().sceneId,'reply');
 assert.equal(restored.contextFor('tavi').knownFacts.length,1);
});
