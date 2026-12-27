/** Port-contract tests use an explicit in-memory double. Real consumer proof is separate. */
import assert from 'node:assert/strict';
import test from 'node:test';
import { OpenGateNarrativeHost } from '../integration/open-gate-host.mjs';
import { makeGameInputs, gameRequest } from '../fixtures/open-gate/inputs.mjs';
import { bindGame } from '../dist/adapters/game-host.js';

const input = await makeGameInputs();
class RuleError extends Error {}
function ports(overrides = {}) {
  const counters = { execute: 0, commit: 0 };
  const store = {
    world: { revision: 0, players: { 'community-1': { survivors: [{ id: 'survivor-2' }, { id: 'survivor-5' }], resource: 1 } } },
    commit(world) { counters.commit++; this.world = world; },
  };
  const api = {
    RuleError,
    verifyWorld(world) { assert.ok(world.players); return true; },
    execute(world, actor) {
      counters.execute++; const next = structuredClone(world);
      if (next.players[actor].resource < 1) { next.players[actor].privatePartial = 'must discard'; throw new RuleError('private reason'); }
      next.players[actor].resource--; next.revision++; return { world: next, message: 'not exposed' };
    },
    ...overrides,
  };
  return { store, api, counters };
}
function setup(overrides) {
  const p = ports(overrides);
  const host = new OpenGateNarrativeHost({ ...p, definition: input.definition, actions: input.actions });
  host.initialize('community-1');
  return { ...p, host, actor: 'community-1' };
}

test('initialization is explicit, once-only, actor-scoped, and no public world snapshot is returned', () => {
  const { store, api } = ports();
  const host = new OpenGateNarrativeHost({ store, api, definition: input.definition, actions: input.actions });
  assert.throws(() => host.view('community-1'), { code: 'MISSING_GAME_CHECKPOINT' });
  assert.throws(() => host.initialize('other'), { code: 'HOST_ACTOR_MISMATCH' });
  const view = host.initialize('community-1');
  assert.equal(view.sequence, 0);
  assert.throws(() => host.initialize('community-1'), { code: 'GAME_INSTANCE_EXISTS' });
  assert.equal('players' in view, false);
});

test('public preview does not mutate the host, even on partial rule failure', () => {
  const { store, host, actor } = setup(); store.world.players[actor].resource = 0;
  const before = JSON.stringify(store.world);
  assert.equal(host.view(actor).dialogue.choices[0].enabled, false);
  assert.equal(JSON.stringify(store.world), before);
  const r = host.dispatch(actor, gameRequest(host.view(actor), 'care'));
  assert.equal(r.outcome, 'rejected'); assert.equal(r.view.sequence, 0);
  assert.equal('privatePartial' in store.world.players[actor], false);
});

test('duplicate after acceptance performs no further game evaluation or commit', () => {
  const { store, host, actor, counters } = setup();
  const request = gameRequest(host.view(actor), 'care');
  host.dispatch(actor, request);
  const counts = { ...counters }; const before = JSON.stringify(store.world);
  assert.equal(host.dispatch(actor, request).kind, 'duplicate');
  assert.deepEqual(counters, counts); assert.equal(JSON.stringify(store.world), before);
});

test('unexpected rules exception is not classified as an ordinary rejection', () => {
  const p = ports(); let broken = false;
  const execute = p.api.execute;
  p.api.execute = (...args) => { if (broken) throw new TypeError('synthetic unexpected failure'); return execute(...args); };
  const host = new OpenGateNarrativeHost({ ...p, definition: input.definition, actions: input.actions });
  host.initialize('community-1'); const request = gameRequest(host.view('community-1'), 'care');
  const before = JSON.stringify(p.store.world); broken = true;
  assert.throws(() => host.dispatch('community-1', request), TypeError);
  assert.equal(JSON.stringify(p.store.world), before);
});

test('busy host blocks reentrant dispatch before effects can be committed twice', () => {
  const p = ports(); let reenter = false; let request; let host;
  const execute = p.api.execute;
  p.api.execute = (...args) => {
    if (reenter) assert.throws(() => host.dispatch('community-1', request), { code: 'HOST_BUSY' });
    return execute(...args);
  };
  host = new OpenGateNarrativeHost({ ...p, definition: input.definition, actions: input.actions });
  host.initialize('community-1'); request = gameRequest(host.view('community-1'), 'care'); reenter = true;
  assert.equal(host.dispatch('community-1', request).outcome, 'accepted');
  assert.equal(p.store.world.players['community-1'].resource, 0);
});

for (const [name, commit] of [
  ['does not confirm candidate', function () {}],
  ['asynchronous unsupported port', function () { return Promise.resolve(); }],
  ['throws before writing', function () { throw new Error('failed'); }],
  ['throws after writing', function (world) { this.world = world; throw new Error('uncertain'); }],
]) test(`persistence ${name} poisons host until new-store readback`, () => {
  const p = setup(); const request = gameRequest(p.host.view(p.actor), 'care');
  p.store.commit = commit;
  assert.throws(() => p.host.dispatch(p.actor, request), { code: 'PERSISTENCE_OUTCOME_UNKNOWN' });
  assert.throws(() => p.host.view(p.actor), { code: 'PERSISTENCE_OUTCOME_UNKNOWN' });
  assert.throws(() => new OpenGateNarrativeHost({ ...p, definition: input.definition, actions: input.actions }), { code: 'PERSISTENCE_READBACK_REQUIRED' });
});

test('changed store identity during evaluation is detected before commit', () => {
  const p = ports(); const execute = p.api.execute; let interfere = false;
  p.api.execute = (...args) => { const r = execute(...args); if (interfere) p.store.world = structuredClone(p.store.world); return r; };
  const host = new OpenGateNarrativeHost({ ...p, definition: input.definition, actions: input.actions });
  host.initialize('community-1'); const request = gameRequest(host.view('community-1'), 'care'); const count = p.counters.commit;
  interfere = true;
  assert.throws(() => host.dispatch('community-1', request), { code: 'HOST_CHANGED_DURING_TRANSACTION' });
  assert.equal(p.counters.commit, count);
});

test('live views remain readable at exhausted revision with disabled choices', () => {
  const p = setup(); p.store.world.revision = Number.MAX_SAFE_INTEGER;
  const view = p.host.view(p.actor);
  assert.ok(view.dialogue.choices.every(c => !c.enabled && c.reasonCode === 'HOST_REVISION_EXHAUSTED'));
  assert.throws(() => p.host.dispatch(p.actor, gameRequest(view, 'care')), { code: 'HOST_REVISION_EXHAUSTED' });
});

test('role bindings must resolve to survivors owned by the actor', () => {
  const p = setup(); p.store.world.players[p.actor].survivors.pop();
  assert.throws(() => p.host.view(p.actor), { code: 'HOST_ENTITY_NOT_OWNED' });
});

for (const [name, mutate, code] of [
  ['unknown namespace fields', w => { w.yayayNarrative.unknown = 1; }, 'INVALID_HOST_RECORD'],
  ['wrong namespace schema', w => { w.yayayNarrative.schema = 'future'; }, 'INVALID_GAME_NAMESPACE'],
  ['duplicate instances', w => { w.yayayNarrative.sessions.push(w.yayayNarrative.sessions[0]); }, 'INVALID_GAME_NAMESPACE'],
  ['mismatched binding', w => { w.yayayNarrative.sessions[0].checkpoint.bindingDigest = 'a'.repeat(64); }, 'GAME_BINDING_MISMATCH'],
  ['extra checkpoint fields', w => { w.yayayNarrative.sessions[0].checkpoint.assumedState = {}; }, 'UNKNOWN_FIELD'],
]) test(`save rejects ${name}`, () => {
  const p = setup(); const changed = structuredClone(p.store.world); mutate(changed); p.store.world = changed;
  assert.throws(() => p.host.view(p.actor), { code });
});

test('action registry is snapshotted and cannot change through caller mutation', () => {
  const p = ports(); const actions = new Map(structuredClone([...input.actions]));
  const host = new OpenGateNarrativeHost({ ...p, definition: input.definition, actions }); host.initialize('community-1');
  actions.get('clinic-care').choice = 'fight'; actions.clear();
  assert.equal(host.dispatch('community-1', gameRequest(host.view('community-1'), 'care')).outcome, 'accepted');
  assert.equal('registryIdentity' in host, false);
});

test('missing actions, forbidden actions, and extra command fields cannot be installed', () => {
  const p = ports();
  assert.throws(() => new OpenGateNarrativeHost({ ...p, definition: input.definition, actions: new Map() }), { code: 'UNBOUND_HOST_ACTION' });
  for (const action of [{ type: 'consent', confirm: true }, { type: 'mission', mission: 'clinic', choice: 'fight' }]) {
    const actions = new Map(structuredClone([...input.actions])); actions.set('clinic-care', action);
    assert.throws(() => new OpenGateNarrativeHost({ ...p, definition: input.definition, actions }), { code: 'UNSUPPORTED_HOST_ACTION' });
  }
  const actions = new Map(structuredClone([...input.actions])); actions.set('clinic-care', { ...actions.get('clinic-care'), execute: 'bad' });
  assert.throws(() => new OpenGateNarrativeHost({ ...p, definition: input.definition, actions }), { code: 'INVALID_HOST_RECORD' });
});

test('equipment action translates entity and item field names, not imported scripts', async () => {
  let observed;
  const p = ports({ execute(world, actor, command) { observed = command; const next = structuredClone(world); next.revision++; return { world: next }; } });
  const actions = new Map(structuredClone([...input.actions])); actions.set('clinic-care', { type: 'equip', roleId: 'iona', itemId: 'item-11' });
  const host = new OpenGateNarrativeHost({ ...p, definition: input.definition, actions }); host.initialize('community-1');
  host.dispatch('community-1', gameRequest(host.view('community-1'), 'care'));
  assert.deepEqual(observed, { type: 'equip', survivor: 'survivor-2', item: 'item-11' });
});

test('new instance binding requires explicit initialization and keeps old instance intact', async () => {
  const p = setup(); const before = JSON.stringify(p.store.world.yayayNarrative.sessions[0]);
  const definition = await bindGame(input.story, input.release, input.artifacts, JSON.stringify({ ...input.binding, instanceId: 'second-instance' }));
  const host = new OpenGateNarrativeHost({ ...p, definition, actions: input.actions });
  assert.throws(() => host.view(p.actor), { code: 'MISSING_GAME_CHECKPOINT' }); host.initialize(p.actor);
  assert.equal(p.store.world.yayayNarrative.sessions.length, 2);
  assert.equal(JSON.stringify(p.store.world.yayayNarrative.sessions[0]), before);
});

test('host view discloses the installed action separately from authored choice wording', () => {
  const { host, actor } = setup();
  const care = host.view(actor).dialogue.choices.find(c => c.id === 'care');
  assert.deepEqual(care.hostActions, [{ actionId: 'clinic-care', type: 'mission', mission: 'clinic', choice: 'mercy' }]);
  const wait = host.view(actor).dialogue.choices.find(c => c.id === 'wait');
  assert.deepEqual(wait.hostActions, []);
});
