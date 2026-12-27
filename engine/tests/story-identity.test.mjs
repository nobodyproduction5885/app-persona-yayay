import assert from 'node:assert/strict';
import test from 'node:test';
import { loadStory } from '../dist/story-contracts.js';

function sceneInput() {
  return {
    schema: 'yayay.story-bundle/0.1', id: 'identity-fixture', revision: 'r1', status: 'approved',
    capabilities: {required: ['yayay.story/1','yayay.dialogue/1','yayay.knowledge/1','yayay.arcs/1'], optional: []},
    extensions: [],
    cast: [{roleId:'engineer', kind:'character', id:'iona', revision:'r1', digest:'a'.repeat(64)}],
    facts: [{id:'hazard',text:'The support is cracked.',provenance:{category:'authored',reference:null}}],
    arcs: [{id:'safety',parentId:null,question:'Can the crossing be safe?',participants:['engineer'],plannedResolution:null}],
    startSceneId:'bridge',
    scenes:[{id:'bridge',presentationOrder:0,chronologyOrder:0,participants:['engineer'],arcIds:['safety'],requires:[],
      initialKnowledge:[],startBeatId:'warn',beats:[{id:'warn',speaker:'engineer',recipients:[],intent:null,
        text:'Stop here.',direction:null,requires:[],choices:[{id:'finish',label:'Finish',targetBeatId:null,
          requires:[],reveals:[],events:[],effects:[]}]}]}],
    transitions:[{fromSceneId:'bridge',choiceId:'finish',toSceneId:null}],
  };
}

test('story loader rejects duplicate role IDs before Set normalization', async()=>{
  const data=sceneInput();
  data.cast.push({...data.cast[0],id:'different-character',digest:'b'.repeat(64)});
  await assert.rejects(loadStory(JSON.stringify(data)),{code:'DUPLICATE_ID'});
});
test('story loader rejects duplicate fact IDs before Set normalization', async()=>{
  const data=sceneInput();
  data.facts.push({...data.facts[0],text:'Conflicting content with the same ID.'});
  await assert.rejects(loadStory(JSON.stringify(data)),{code:'DUPLICATE_ID'});
});
test('distinct source identities still load', async()=>{
  assert.equal((await loadStory(JSON.stringify(sceneInput()))).data.id,'identity-fixture');
});
