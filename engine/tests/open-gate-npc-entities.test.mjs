/** The game, not narrative source, authorizes each role's named entity identity. */
import assert from 'node:assert/strict';
import test from 'node:test';
import {OpenGateNarrativeHost} from '../integration/open-gate-host.mjs';
import {bindGame} from '../dist/adapters/game-host.js';
import {makeGameInputs,gameRequest} from '../fixtures/open-gate/inputs.mjs';

const fixture=await makeGameInputs();
class GameRuleError extends Error {}
const world=()=>({
 revision:0,
 players:{'community-1':{survivors:[{id:'survivor-2'},{id:'survivor-5'}],resource:2}},
 npcs:{
  'npc-clinic-iona':{id:'npc-clinic-iona',roleId:'iona',site:'clinic'},
  'npc-clinic-tavi':{id:'npc-clinic-tavi',roleId:'tavi',site:'clinic'},
 },
});
async function setup(overrides={},initial=world()){
 const definition=await bindGame(fixture.story,fixture.release,fixture.artifacts,
  JSON.stringify({...fixture.binding,roles:[
   {roleId:'iona',entityId:'npc-clinic-iona'},
   {roleId:'tavi',entityId:'npc-clinic-tavi'},
  ]}));
 const store={world:initial,commits:0,commit(next){this.world=next;this.commits++;}};
 const api={
  verifyWorld(w){assert.ok(w.players);return true;},
  execute(w,actor,command){
   assert.equal(actor,'community-1');assert.equal(command.type,'mission');
   assert.equal(command.mission,'clinic');assert(['mercy','talk'].includes(command.choice));
   const next=structuredClone(w);next.players[actor].resource--;
   next.revision++;return {world:next};
  },
  RuleError:GameRuleError,
  roleEntityAuthorized(w,actor,role){
   const npc=w.npcs?.[role.entityId];
   return actor==='community-1'&&npc?.id===role.entityId
    &&npc.roleId===role.roleId&&npc.site==='clinic';
  },
  ...overrides,
 };
 const host=new OpenGateNarrativeHost({store,api,definition,actions:fixture.actions});
 return {host,store};
}
test('NPC role bindings are game-owned, never forged survivors, and replay once',async()=>{
 const {host,store}=await setup();
 const view=host.initialize('community-1');
 assert.equal(view.dialogue.speaker.name,'Iona');
 assert.equal(view.dialogue.speaker.entityId,'npc-clinic-iona');
 assert(!store.world.players['community-1'].survivors.some(s=>s.id==='npc-clinic-iona'));
 const request=gameRequest(view,'care','npc-choice-0001');
 const accepted=host.dispatch('community-1',request);
 assert.equal(accepted.outcome,'accepted');
 assert.equal(accepted.view.dialogue.speaker.entityId,'npc-clinic-tavi');
 assert.equal(store.world.players['community-1'].resource,1);
 const revision=store.world.revision;
 assert.equal(host.dispatch('community-1',request).kind,'duplicate');
 assert.equal(store.world.revision,revision);
});
test('NPC removed or relocated after checkpoint is refused on next read',async()=>{
 for(const change of [
  w=>{delete w.npcs['npc-clinic-iona'];},
  w=>{w.npcs['npc-clinic-tavi'].site='road';},
  w=>{w.npcs['npc-clinic-iona'].roleId='tavi';},
 ]){
  const {host,store}=await setup();
  host.initialize('community-1');
  change(store.world);
  assert.throws(()=>host.view('community-1'),{code:'HOST_ENTITY_NOT_OWNED'});
 }
});
test('a missing, falsy or non-boolean game resolver never authorizes an NPC',async()=>{
 const absent=await setup({roleEntityAuthorized:undefined});
 assert.throws(()=>absent.host.initialize('community-1'),{code:'HOST_ENTITY_NOT_OWNED'});
 const nonBoolean=await setup({roleEntityAuthorized:()=>1});
 assert.throws(()=>nonBoolean.host.initialize('community-1'),{code:'HOST_ENTITY_NOT_OWNED'});
 await assert.rejects(setup({roleEntityAuthorized:'forged'}),{code:'INVALID_HOST_PORT'});
});
test('the legacy synthetic survivor binding remains unchanged without the NPC port',()=>{
 const state={revision:0,players:{'community-1':{
  survivors:[{id:'survivor-2'},{id:'survivor-5'}],resource:1,
 }}};
 const store={world:state,commit(next){this.world=next;}};
 const api={verifyWorld:()=>true,RuleError:GameRuleError,execute(w){
  const next=structuredClone(w);next.revision++;return {world:next};
 }};
 const host=new OpenGateNarrativeHost({store,api,definition:fixture.definition,actions:fixture.actions});
 assert.equal(host.initialize('community-1').dialogue.speaker.entityId,'survivor-2');
});

for(const operation of ['view','dispatch']){
 test(`${operation} refuses a game action that revokes either NPC`,async()=>{
  for(const entityId of ['npc-clinic-iona','npc-clinic-tavi']){
   let revoke=false;
   const {host,store}=await setup({execute(w){
    const next=structuredClone(w);
    next.players['community-1'].resource--;
    next.revision++;
    if(revoke)delete next.npcs[entityId];
    return {world:next};
   }});
   const view=host.initialize('community-1');
   const request=gameRequest(view,'care','revoked-npc-choice');
   const before=structuredClone(store.world),commits=store.commits;
   revoke=true;
   assert.throws(()=>operation==='view'
    ?host.view('community-1'):host.dispatch('community-1',request),
   {code:'HOST_ENTITY_NOT_OWNED'},`${operation} must refuse revoked ${entityId}`);
   assert.deepEqual(store.world,before,'failed candidate must preserve game and narrative state');
   assert.equal(store.commits,commits,'failed authorization must not persist');
   revoke=false;
   assert.equal(host.dispatch('community-1',request).outcome,'accepted');
   assert.equal(store.world.players['community-1'].resource,1);
   assert.equal(host.dispatch('community-1',request).kind,'duplicate');
   assert.equal(store.commits,commits+1,'a refused candidate must remain safely retryable');
  }
 });
}

test('initialization authorizes the new checkpoint world before committing',async()=>{
 const {host,store}=await setup({roleEntityAuthorized(w){return w.revision===0;}});
 const before=structuredClone(store.world);
 assert.throws(()=>host.initialize('community-1'),{code:'HOST_ENTITY_NOT_OWNED'});
 assert.deepEqual(store.world,before);
 assert.equal(store.commits,0);
});
