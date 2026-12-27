import assert from 'node:assert/strict';
import test from 'node:test';
import { bindGame, finishGameStep, gameBindingJsonSchema, gameCheckpointJsonSchema, gameView, loadGameCheckpoint,
  MAX_GAME_HISTORY, newGameCheckpoint, planGameStep, saveGameCheckpoint } from '../dist/adapters/game-host.js';
import { loadCharacter } from '../dist/artifacts.js';
import { loadRelease } from '../dist/releases.js';
import { compileStoryProduction } from '../dist/story-runtime.js';
import { makeGameInputs, gameRequest } from '../fixtures/open-gate/inputs.mjs';

const input = await makeGameInputs();
const { definition } = input;
const initial = () => newGameCheckpoint(definition);
const view = (c = initial(), revision = 7) => gameView(definition, c, revision);
const request = (choice = 'care', name = 'command-1', c = initial(), revision = 7) => gameRequest(view(c, revision), choice, name);
const bind = value => bindGame(input.story, input.release, input.artifacts, JSON.stringify(value));
for (const [label, change, code] of [
  ['unknown fields', b => { b.execute = 'not code'; }, 'UNKNOWN_FIELD'],
  ['bad schema', b => { b.schema = 'yayay.game-binding/99'; }, 'INVALID_ENUM'],
  ['story pin', b => { b.storyDigest = 'a'.repeat(64); }, 'STORY_DIGEST_MISMATCH'],
  ['release pin', b => { b.releaseDigest = 'a'.repeat(64); }, 'RELEASE_DIGEST_MISMATCH'],
  ['duplicate roles', b => { b.roles[1].roleId = b.roles[0].roleId; }, 'DUPLICATE_ROLE_BINDING'],
  ['duplicate entities', b => { b.roles[1].entityId = b.roles[0].entityId; }, 'DUPLICATE_ENTITY_BINDING'],
  ['wrong cast roles', b => { b.roles[1].roleId = 'missing'; }, 'CAST_BINDING_MISMATCH'],
  ['missing cast role', b => { b.roles.pop(); }, 'CAST_BINDING_MISMATCH'],
  ['unsupported required capabilities', b => { b.supportedCapabilities.pop(); }, 'UNSUPPORTED_REQUIRED_CAPABILITY'],
  ['duplicate capabilities', b => { b.supportedCapabilities.push(b.supportedCapabilities[0]); }, 'DUPLICATE_CAPABILITY'],
  ['false acknowledged warnings', b => { b.acknowledgedWarnings.push('not-a-warning'); }, 'WARNINGS_NOT_ACKNOWLEDGED'],
  ['duplicate warnings', b => { b.acknowledgedWarnings = ['x', 'x']; }, 'DUPLICATE_WARNING'],
  ['unknown mapped scene', b => { b.actions[0].sceneId = 'missing'; }, 'UNKNOWN_ACTION_CHOICE'],
  ['unknown mapped beat', b => { b.actions[0].beatId = 'missing'; }, 'UNKNOWN_ACTION_CHOICE'],
  ['unknown mapped choice', b => { b.actions[0].choiceId = 'missing'; }, 'UNKNOWN_ACTION_CHOICE'],
  ['duplicate action mapping', b => { b.actions.push({ ...b.actions[0] }); }, 'DUPLICATE_ACTION_BINDING'],
  ['path-like identifiers', b => { b.instanceId = '../../bad'; }, 'INVALID_FORMAT'],
]) test(`binding rejects ${label}`, async () => {
  const b = structuredClone(input.binding); change(b); await assert.rejects(bind(b), { code });
});

test('binding rejects unverified snapshots, changed cast bytes, and unapproved releases', async () => {
  await assert.rejects(bindGame(input.story, input.release, [ { ...input.artifacts[0] }, input.artifacts[1] ], JSON.stringify(input.binding)), { code: 'UNPREPARED_ARTIFACT' });
  const changed = await loadCharacter(JSON.stringify({ ...input.characters[0], name: 'Changed' }));
  await assert.rejects(bindGame(input.story, input.release, [changed, input.artifacts[1]], JSON.stringify(input.binding)), { code: 'CAST_DIGEST_MISMATCH' });
  const release = await loadRelease(JSON.stringify({ ...input.releaseValue, status: 'candidate' }));
  await assert.rejects(bindGame(input.story, release, input.artifacts, JSON.stringify({ ...input.binding, releaseDigest: release.digest })), { code: 'CONTENT_NOT_APPROVED' });
});

test('public dialogue excludes author/private facts, stage directions, and world state', () => {
  const text = JSON.stringify(view());
  assert.equal(text.includes('PRIVATE_'), false);
  for (const key of ['behavior', 'events', 'knownFacts', 'checkpoint', 'actions', 'release', 'authHash']) assert.equal(Object.hasOwn(view(), key), false);
  assert.equal(view().dialogue.speaker.entityId, input.binding.roles[0].entityId);
  assert.equal(view().dialogue.speaker.name, 'Iona');
  assert.deepEqual(view().dialogue.choices.map(c => c.id), ['care', 'talk', 'wait']);
  assert.throws(() => { definition.binding.actions[0].actionId = 'wrong'; }, TypeError);
});

test('proposal is nonmutating and cannot be forged', () => {
  const cp = initial(); const before = saveGameCheckpoint(definition, cp);
  const step = planGameStep(definition, cp, request(), 7);
  assert.deepEqual(step.actionIds, ['clinic-care']);
  assert.deepEqual(step.effects, []);
  assert.equal(saveGameCheckpoint(definition, cp), before);
  assert.throws(() => finishGameStep({ ...step }, 'accepted', 8), { code: 'UNPREPARED_GAME_STEP' });
});

test('rejected host result preserves narrative; accepted result changes the scene', () => {
  const cp = initial(); const r = request(); const step = planGameStep(definition, cp, r, 7);
  const rejected = finishGameStep(step, 'rejected', 8);
  assert.equal(view(rejected, 8).sequence, 0); assert.equal(view(rejected, 8).dialogue.sceneId, 'approach');
  const retry = request('care', 'retry', rejected, 8);
  const accepted = finishGameStep(planGameStep(definition, rejected, retry, 8), 'accepted', 9);
  assert.equal(view(accepted, 9).sequence, 1); assert.equal(view(accepted, 9).dialogue.sceneId, 'care-result');
  assert.equal(cp.history.length, 0);
});

test('exact duplicates return prior results without another effect plan', () => {
  const r = request(); const cp = finishGameStep(planGameStep(definition, initial(), r, 7), 'accepted', 8);
  assert.deepEqual(planGameStep(definition, cp, r, 12), { kind: 'duplicate', outcome: 'accepted', committedHostRevision: 8 });
  assert.throws(() => planGameStep(definition, cp, { ...r, choiceId: 'talk' }, 8), { code: 'GAME_COMMAND_ID_REUSED' });
  const rejected = finishGameStep(planGameStep(definition, initial(), r, 7), 'rejected', 8);
  assert.equal(planGameStep(definition, rejected, r, 8).outcome, 'rejected');
});

for (const [label, change, code] of [
  ['stale host', r => { r.expectedHostRevision = 6; }, 'STALE_HOST_REVISION'],
  ['stale narrative', r => { r.expectedSequence = 1; }, 'STALE_COMMAND'],
  ['stale scene', r => { r.sceneId = 'care-result'; }, 'STALE_SCENE'],
  ['wrong instance', r => { r.instanceId = 'other'; }, 'GAME_INSTANCE_MISMATCH'],
  ['unavailable choice', r => { r.choiceId = 'missing'; }, 'CHOICE_UNAVAILABLE'],
  ['unknown request field', r => { r.command = 'execute'; }, 'UNKNOWN_FIELD'],
]) test(`request rejects ${label}`, () => {
  const r = request(); change(r); assert.throws(() => planGameStep(definition, initial(), r, 7), { code });
});

test('checkpoint round trips and rejects changed pins, duplicate history, and forged projection', () => {
  const cp = finishGameStep(planGameStep(definition, initial(), request(), 7), 'accepted', 8);
  const encoded = saveGameCheckpoint(definition, cp);
  assert.deepEqual(loadGameCheckpoint(definition, encoded), cp);
  for (const [change, code] of [
    [c => { c.bindingDigest = 'b'.repeat(64); }, 'GAME_BINDING_MISMATCH'],
    [c => { c.sceneId = 'forged'; }, 'UNKNOWN_FIELD'],
    [c => { c.history.push(c.history[0]); }, 'DUPLICATE_GAME_COMMAND'],
    [c => { c.history[0].committedHostRevision = 7; }, 'INVALID_HOST_REVISION_CHAIN'],
    [c => { c.history[0].request.instanceId = 'wrong'; }, 'GAME_INSTANCE_MISMATCH'],
  ]) {
    const changed = JSON.parse(encoded); change(changed);
    assert.throws(() => loadGameCheckpoint(definition, JSON.stringify(changed)), { code });
  }
  assert.throws(() => gameView(definition, cp, 7), { code: 'HOST_ROLLBACK_DETECTED' });
});

test('receipt outcomes and authority revisions are validated before checkpoint construction', () => {
  const step = planGameStep(definition, initial(), request(), 7);
  assert.throws(() => finishGameStep(step, 'unknown', 8), { code: 'INVALID_ENUM' });
  assert.throws(() => finishGameStep(step, 'accepted', 7), { code: 'INVALID_HOST_REVISION_CHAIN' });
  assert.throws(() => planGameStep(definition, initial(), request('care', 'x', initial(), Number.MAX_SAFE_INTEGER), Number.MAX_SAFE_INTEGER), { code: 'HOST_REVISION_EXHAUSTED' });
});

test('history is bounded without silently dropping rejected commands', () => {
  let cp = initial(); let revision = 7;
  for (let i = 0; i < MAX_GAME_HISTORY; i++) {
    const r = request('care', `c-${i}`, cp, revision);
    cp = finishGameStep(planGameStep(definition, cp, r, revision), 'rejected', ++revision);
  }
  assert.equal(cp.history.length, MAX_GAME_HISTORY);
  assert.throws(() => planGameStep(definition, cp, request('care', 'overflow', cp, revision), revision), { code: 'GAME_HISTORY_LIMIT' });
  assert.equal(planGameStep(definition, cp, cp.history[0].request, revision).kind, 'duplicate');
  assert.equal(loadGameCheckpoint(definition, saveGameCheckpoint(definition, cp)).history.length, MAX_GAME_HISTORY);
});

test('same story works in provider-free production mode without any game action', () => {
  const care = compileStoryProduction(input.story, ['care', 'finish-care']);
  const talk = compileStoryProduction(input.story, ['talk', 'finish-talk']);
  assert.equal(care.source.digest, talk.source.digest);
  assert.notEqual(care.lines[1].spokenText, talk.lines[1].spokenText);
  assert.equal(JSON.stringify(care).includes('clinic-care'), false);
});

test('generated schemas are strict, frozen, and labels do not authenticate a source', () => {
  assert.equal(gameBindingJsonSchema.additionalProperties, false);
  assert.equal(gameCheckpointJsonSchema.additionalProperties, false);
  assert.throws(() => gameCheckpointJsonSchema.required.push('wrong'), TypeError);
  assert.throws(() => newGameCheckpoint({ ...definition }), { code: 'UNPREPARED_GAME_DEFINITION' });
});
