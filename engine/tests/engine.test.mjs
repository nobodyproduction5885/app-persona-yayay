import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import {
  bundleJsonSchema, compileProduction, CORE_CAPABILITIES, loadBundle, preflight, restoreSession, SceneSession,
} from '../dist/index.js';

const source = JSON.parse(await readFile(new URL('../fixtures/bridge-scene.json', import.meta.url), 'utf8'));
const bundle = await loadBundle(JSON.stringify(source));
const changed = change => { const copy = structuredClone(source); change(copy); return JSON.stringify(copy); };
const cmd = (id = 'cmd.1', choiceId = 'reveal', expectedSequence = 0) => ({ id, choiceId, expectedSequence });
const receipt = (id = 'receipt.1', accepted = true) => ({ id, accepted });

for (const [name, mutate, code] of [
  ['unknown schema', b => { b.schema = 'future'; }, 'INVALID_ENUM'],
  ['unknown root field', b => { b.secret = 'no'; }, 'UNKNOWN_FIELD'],
  ['unknown nested field', b => { b.characters[0].script = 'no'; }, 'UNKNOWN_FIELD'],
  ['missing field', b => { delete b.revision; }, 'MISSING_FIELD'],
  ['duplicate characters', b => { b.characters.push(b.characters[0]); }, 'DUPLICATE_ID'],
  ['duplicate facts', b => { b.facts.push(b.facts[0]); }, 'DUPLICATE_ID'],
  ['duplicate beats', b => { b.scene.beats.push(b.scene.beats[0]); }, 'DUPLICATE_ID'],
  ['duplicate choices', b => { b.scene.beats[0].choices.push(b.scene.beats[0].choices[0]); }, 'DUPLICATE_ID'],
  ['duplicate participants', b => { b.scene.participants.push('iona'); }, 'DUPLICATE_ID'],
  ['duplicate knowledge', b => { b.scene.initialKnowledge[0].factIds.push('bridge-fault'); }, 'DUPLICATE_ID'],
  ['duplicate capability declarations', b => { b.capabilities.optional.push('yayay.dialogue/1'); }, 'DUPLICATE_ID'],
  ['missing core capability', b => { b.capabilities.required.pop(); }, 'MISSING_CORE_CAPABILITY'],
  ['invalid capability name', b => { b.capabilities.optional = ['../../module.js']; }, 'INVALID_FORMAT'],
  ['unknown character', b => { b.scene.participants.push('stranger'); }, 'UNKNOWN_CHARACTER'],
  ['unknown speaker', b => { b.scene.beats[0].speaker = 'stranger'; }, 'UNKNOWN_SPEAKER'],
  ['unknown initial fact', b => { b.scene.initialKnowledge[0].factIds.push('unknown'); }, 'UNKNOWN_FACT'],
  ['unknown condition fact', b => { b.scene.beats[0].requires = [{ kind: 'knows', characterId: 'iona', factId: 'unknown' }]; }, 'UNKNOWN_FACT'],
  ['unknown reveal recipient', b => { b.scene.beats[0].choices[0].reveals[0].to.push('stranger'); }, 'UNKNOWN_PARTICIPANT'],
  ['duplicate reveal recipient', b => { b.scene.beats[0].choices[0].reveals[0].to.push('tavi'); }, 'DUPLICATE_ID'],
  ['unknown target', b => { b.scene.beats[0].choices[0].target = 'missing'; }, 'UNKNOWN_TARGET'],
  ['unknown start', b => { b.scene.start = 'missing'; }, 'UNKNOWN_START'],
  ['unknown arc', b => { b.scene.arcIds.push('missing'); }, 'UNKNOWN_ARC'],
  ['unknown arc parent', b => { b.story.arcs[0].parentId = 'missing'; }, 'UNKNOWN_ARC_PARENT'],
  ['arc cycle', b => { b.story.arcs[0].parentId = 'trust'; }, 'ARC_CYCLE'],
  ['unsourced historical claim', b => { b.facts[0].provenance.category = 'documented'; }, 'SOURCE_REFERENCE_REQUIRED'],
  ['undeclared extension', b => { b.extensions[0].capability = 'other.feature/1'; }, 'UNDECLARED_EXTENSION'],
  ['reserved extension', b => { b.extensions[0].capability = 'yayay.dialogue/1'; }, 'RESERVED_EXTENSION_CAPABILITY'],
  ['optional host effect', b => { b.scene.beats[0].choices[0].effects.push({capability: 'speech.delivery/1', payload: {}}); }, 'EFFECT_CAPABILITY_NOT_REQUIRED'],
  ['reserved host effect', b => { b.scene.beats[0].choices[0].effects.push({capability: 'yayay.dialogue/1', payload: {}}); }, 'RESERVED_EFFECT_CAPABILITY'],
  ['empty dialogue', b => { b.scene.beats[0].text = ''; }, 'INVALID_TEXT'],
  ['excessive dialogue', b => { b.scene.beats[0].text = 'a'.repeat(4001); }, 'INVALID_TEXT'],
]) test(`validation: ${name}`, async () => {
  await assert.rejects(loadBundle(changed(mutate)), { code });
});

test('structural schema is generated, strict, and cannot mutate runtime enum acceptance', async () => {
  assert.equal(bundleJsonSchema.additionalProperties, false);
  assert.equal(bundleJsonSchema.properties.characters.items.additionalProperties, false);
  assert.throws(() => bundleJsonSchema.properties.schema.enum.push('future'), TypeError);
  await assert.rejects(loadBundle(changed(b => { b.schema = 'future'; })), {code: 'INVALID_ENUM'});
});
test('malformed JSON, unsafe keys, numeric overflow, input and nesting limits', async () => {
  for (const [json, code] of [
    ['{', 'INVALID_JSON'], ['{"__proto__":{}}', 'UNSAFE_KEY'],
    ['{"prototype":{}}', 'UNSAFE_KEY'], ['{"constructor":{}}', 'UNSAFE_KEY'],
    ['1e400', 'INVALID_NUMBER'], ['9007199254740993', 'UNSAFE_INTEGER'],
    [' '.repeat(1048577), 'INPUT_TOO_LARGE'],
    ['['.repeat(34) + 'null' + ']'.repeat(34), 'JSON_LIMIT'],
  ]) await assert.rejects(loadBundle(json), {code});
  assert.equal({}.polluted, undefined);
});
test('prepared input is frozen and pin ignores object key order but detects edited text', async () => {
  assert.throws(() => { bundle.data.characters[0].name = 'mutated'; }, TypeError);
  const reordered = Object.fromEntries(Object.entries(source).reverse());
  assert.equal((await loadBundle(JSON.stringify(reordered))).digest, bundle.digest);
  assert.notEqual((await loadBundle(changed(b => { b.characters[0].name = 'New'; }))).digest, bundle.digest);
  assert.throws(() => new SceneSession({data: source, digest: bundle.digest}), {code:'UNPREPARED_BUNDLE'});
});
test('approved data is required, but is not an authentication credential', async () => {
  const draft = await loadBundle(changed(b => { b.status = 'draft'; }));
  assert.throws(() => new SceneSession(draft), {code: 'BUNDLE_NOT_APPROVED'});
});
test('knowledge is scoped to each participant; future scenes are not in game view', () => {
  const run = new SceneSession(bundle);
  assert.equal(run.contextFor('iona').knownFacts.length, 1);
  assert.equal(run.contextFor('tavi').knownFacts.length, 0);
  assert.equal(run.current().speaker, 'iona');
  assert.equal(JSON.stringify(run.current()).includes('Then we repair'), false);
  assert.throws(() => run.contextFor('stranger'), {code: 'UNKNOWN_PARTICIPANT'});
});
test('proposal and host rejection do not advance beat or reveal knowledge', () => {
  const run = new SceneSession(bundle); const before = run.state();
  const proposal = run.propose(cmd());
  assert.equal(proposal.toBeat, 'disclosure'); assert.deepEqual(run.state(), before);
  assert.equal(run.acknowledge(cmd(), receipt('rejected', false)).outcome, 'rejected');
  assert.deepEqual(run.state(), before);
  assert.equal(run.contextFor('tavi').knownFacts.length, 0);
  assert.deepEqual(restoreSession(bundle, run.save()).state(), before);
});
test('acceptance applies knowledge once; exact duplicate is harmless', () => {
  const run = new SceneSession(bundle);
  assert.equal(run.acknowledge(cmd(), receipt()).outcome, 'accepted');
  const state = run.state(); const saved = run.save();
  assert.equal(state.beatId, 'disclosure'); assert.equal(state.sequence, 1);
  assert.equal(run.contextFor('tavi').knownFacts.length, 1);
  assert.equal(run.acknowledge(cmd(), receipt()).outcome, 'duplicate');
  assert.deepEqual(run.state(), state); assert.equal(run.save(), saved);
});
test('stale, reused command and reused host receipt cannot mutate state', () => {
  const run = new SceneSession(bundle); run.acknowledge(cmd(), receipt());
  const saved = run.save();
  assert.throws(() => run.propose(cmd('other', 'finish', 0)), {code:'STALE_COMMAND'});
  assert.throws(() => run.acknowledge(cmd(), receipt('other')), {code:'COMMAND_ID_REUSED'});
  assert.throws(() => run.acknowledge(cmd('other', 'finish', 1), receipt()), {code:'RECEIPT_ID_REUSED'});
  assert.equal(run.save(), saved);
});
test('a rejected command cannot later be recast as accepted under the same id', () => {
  const run = new SceneSession(bundle); run.acknowledge(cmd(), receipt('r', false));
  assert.throws(() => run.acknowledge(cmd(), receipt('r', true)), {code:'COMMAND_ID_REUSED'});
  assert.equal(run.acknowledge(cmd('retry'), receipt('retry')).outcome, 'accepted');
});
test('save/restore is replayable, digest-pinned and rejects forged projections', async () => {
  const run = new SceneSession(bundle); run.acknowledge(cmd(), receipt());
  const restored = restoreSession(bundle, run.save()); assert.deepEqual(restored.state(), run.state());
  assert.equal(restored.save(), run.save());
  restored.acknowledge(cmd('finish', 'finish', 1), receipt('finish'));
  assert.equal(restored.current(), null);
  const altered = await loadBundle(changed(b => { b.scene.beats[0].text = 'Changed.'; }));
  assert.throws(() => restoreSession(altered, run.save()), {code:'BUNDLE_DIGEST_MISMATCH'});
  const forged = JSON.parse(run.save()); forged.knowledge = [];
  assert.throws(() => restoreSession(bundle, JSON.stringify(forged)), {code:'UNKNOWN_FIELD'});
  delete forged.knowledge; forged.history.push(forged.history[0]);
  assert.throws(() => restoreSession(bundle, JSON.stringify(forged)), {code:'NON_CANONICAL_HISTORY'});
});
test('terminal sessions, unavailable choices and malformed commands fail closed', () => {
  const run = new SceneSession(bundle);
  assert.throws(() => run.propose(cmd('c', 'missing')), {code: 'CHOICE_UNAVAILABLE'});
  assert.throws(() => run.propose(cmd('c', 'reveal', -1)), {code: 'INVALID_INTEGER'});
  assert.throws(() => run.acknowledge(cmd(), {id: 'r', accepted: 'yes'}), {code: 'INVALID_BOOLEAN'});
  run.acknowledge(cmd(), receipt()); run.acknowledge(cmd('f', 'finish', 1), receipt('f'));
  assert.throws(() => run.propose(cmd('x', 'finish', 2)), {code:'SCENE_COMPLETE'});
});
test('entry and destination knowledge guards are enforced', async () => {
  const entry = await loadBundle(changed(b => { b.scene.start = 'disclosure'; }));
  assert.throws(() => new SceneSession(entry), {code:'BLOCKED_ENTRY'});
  const guarded = await loadBundle(changed(b => { b.scene.beats[0].choices[0].reveals = []; }));
  const run = new SceneSession(guarded);
  assert.deepEqual(run.current().choices.map(x=>x.id), ['conceal']);
  assert.throws(() => run.propose(cmd()), {code:'CHOICE_UNAVAILABLE'});
});
test('not-knows guard filters choices without exposing facts', async () => {
  const guarded = await loadBundle(changed(b => {
    b.scene.beats[0].choices[1].requires = [{kind:'not-knows', characterId:'iona', factId:'bridge-fault'}];
  }));
  assert.deepEqual(new SceneSession(guarded).current().choices.map(x=>x.id), ['reveal']);
});
test('both video paths use the same exact source, with directions separate and no fabricated audio', () => {
  const reveal = compileProduction(bundle, ['reveal','finish']);
  const conceal = compileProduction(bundle, ['conceal','finish']);
  assert.equal(reveal.source.digest, conceal.source.digest);
  assert.equal(reveal.lines.length, 2);
  assert.notEqual(reveal.lines[1].spokenText, conceal.lines[1].spokenText);
  assert.equal(reveal.lines[0].direction, 'Holds a folded inspection note.');
  assert.equal(reveal.lines[0].spokenText.includes('folded'), false);
  assert.equal(reveal.status, 'candidate'); assert.equal(reveal.requiresConsumerReview, true);
  assert.equal(reveal.lines[0].voiceProfileRef, null);
  assert.equal(reveal.lines[0].assetBindingRef, null);
  assert.equal(reveal.finalNarrativeState.knowledge[1].factIds.length, 1);
  assert.equal(conceal.finalNarrativeState.knowledge[1].factIds.length, 0);
});
test('missing/extra path choices and loops cannot produce an unbounded production', async () => {
  assert.throws(()=>compileProduction(bundle, []), {code:'INVALID_PATH_LENGTH'});
  assert.throws(()=>compileProduction(bundle, ['reveal']), {code:'INCOMPLETE_PATH'});
  assert.throws(()=>compileProduction(bundle, ['reveal','finish','finish']), {code:'EXCESS_PATH_CHOICES'});
  assert.throws(()=>compileProduction(bundle, Array(257).fill('reveal')), {code:'INVALID_PATH_LENGTH'});
  const loop = await loadBundle(changed(b => { b.scene.beats[0].choices[0].target = 'opening'; }));
  assert.throws(()=>compileProduction(loop, Array(256).fill('reveal')), {code:'INCOMPLETE_PATH'});
});
test('same API accepts a different cast, no speech extension and a shorter scene', async () => {
  const variation = await loadBundle(changed(b => {
    b.id = 'workshop'; b.characters[0].name = 'Cora'; b.characters[0].speechStyle = 'Very concise.';
    b.scene.beats[0].text = 'The workshop is ready.';
    b.scene.beats = [b.scene.beats[0]]; b.scene.beats[0].choices = [b.scene.beats[0].choices[1]];
    b.scene.beats[0].choices[0].target = null; b.capabilities.optional = []; b.extensions = [];
  }));
  const output = compileProduction(variation, ['conceal']);
  assert.equal(output.lines.length, 1); assert.deepEqual(output.warnings, []);
  assert.equal(new SceneSession(variation).contextFor('iona').character.name, 'Cora');
});
test('unknown optional support warns; required game extensions block video and need explicit host support', async () => {
  assert.deepEqual(preflight(bundle, CORE_CAPABILITIES).warnings, ['UNSUPPORTED_OPTIONAL:speech.delivery/1']);
  const extended = await loadBundle(changed(b => {
    b.capabilities.required.push('game.relationship/1');
    b.extensions.push({capability:'game.relationship/1', payload:{scale:'host-owned'}});
    b.scene.beats[0].choices[0].effects.push({capability:'game.relationship/1', payload:{from:'iona',to:'tavi',delta:1}});
  }));
  assert.deepEqual(preflight(extended, CORE_CAPABILITIES).missing, ['game.relationship/1']);
  assert.throws(()=>compileProduction(extended, ['reveal','finish']), {code:'UNSUPPORTED_REQUIRED_CAPABILITY'});
  const game = new SceneSession(extended, [...CORE_CAPABILITIES, 'game.relationship/1']);
  assert.equal(game.propose(cmd()).effects[0].payload.delta, 1);
  game.acknowledge(cmd(), receipt('no', false));
  assert.equal(game.state().sequence, 0); // No automatic external effect or knowledge advance.
});
test('history is bounded and rejected receipts are never silently dropped', () => {
  const run = new SceneSession(bundle);
  for (let i=0;i<1000;i++) run.acknowledge(cmd(`c.${i}`), receipt(`r.${i}`, false));
  assert.throws(()=>run.acknowledge(cmd('overflow'), receipt('overflow', false)), {code:'HISTORY_LIMIT'});
  assert.equal(JSON.parse(run.save()).history.length, 1000);
  assert.equal(restoreSession(bundle, run.save()).state().sequence, 0);
});
test('CLI reports bounded errors, outputs candidate JSON and never writes files', () => {
  const cli = fileURLToPath(new URL('../tools/cli.mjs', import.meta.url));
  const missing = spawnSync(process.execPath, [cli, 'validate', 'missing-synthetic-input.json'], {encoding:'utf8'});
  assert.equal(missing.status,1); assert.equal(missing.stderr.trim(),'INPUT_OR_RUNTIME_ERROR');
  const demo = spawnSync(process.execPath, [cli,'demo'], {encoding:'utf8'});
  assert.equal(demo.status,0); assert.equal(JSON.parse(demo.stdout).status,'candidate');
  const schema = spawnSync(process.execPath,[cli,'schema'],{encoding:'utf8'});
  assert.equal(schema.status,0); assert.deepEqual(JSON.parse(schema.stdout),bundleJsonSchema);
});
test('runtime core has no filesystem, process, provider or dynamic module dependencies', async () => {
  for (const file of ['validation','contracts','bundle','runtime','production','index']) {
    const text = await readFile(new URL(`../src/${file}.ts`, import.meta.url),'utf8');
    assert.equal(/from\s+['"](?!\.\/)/.test(text), false, file);
    assert.equal(/\b(?:eval|fetch|require)\s*\(|new\s+Function\b|\bimport\s*\(/.test(text), false, file);
  }
});

test('a previously recorded command cannot be proposed for a second external action', () => {
  const run = new SceneSession(bundle); run.acknowledge(cmd(), receipt());
  assert.throws(() => run.propose(cmd('cmd.1', 'finish', 1)), {code:'COMMAND_ALREADY_RECORDED'});
});
test('history capacity is checked before the host can execute a new proposal', () => {
  const run = new SceneSession(bundle);
  for (let i=0; i<1000; i++) run.acknowledge(cmd(`c.${i}`), receipt(`r.${i}`, false));
  assert.throws(() => run.propose(cmd('overflow')), {code:'HISTORY_LIMIT'});
});
test('a failed destination guard cannot affect the caller or saved history', async () => {
  const input = changed(b => { b.scene.beats[0].choices[0].reveals = []; });
  const run = new SceneSession(await loadBundle(input)); const before = run.save();
  assert.throws(() => run.acknowledge(cmd(), receipt()), {code:'CHOICE_UNAVAILABLE'});
  assert.equal(run.save(), before);
});

test('identifier and capability patterns do not accept trailing newline characters', async () => {
  await assert.rejects(loadBundle(changed(b => { b.id += '\n'; })), {code:'INVALID_FORMAT'});
  await assert.rejects(loadBundle(changed(b => { b.capabilities.optional = ['speech.delivery/1\n']; })), {code:'INVALID_FORMAT'});
});
