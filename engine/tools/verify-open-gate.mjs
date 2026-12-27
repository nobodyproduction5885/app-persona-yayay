/** Execute the unchanged, pinned game rules and Store. New synthetic worlds only. */
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { OpenGateNarrativeHost } from '../integration/open-gate-host.mjs';
import { gameRequest, makeGameInputs } from '../fixtures/open-gate/inputs.mjs';
import { bindGame, loadGameCheckpoint } from '../dist/adapters/game-host.js';
import { canonical } from '../dist/validation.js';

const pin = JSON.parse(fs.readFileSync(new URL('../fixtures/open-gate/consumer-pin.json', import.meta.url), 'utf8'));
const blobHash = bytes => crypto.createHash('sha1').update(Buffer.from(`blob ${bytes.length}\0`)).update(bytes).digest('hex');
function reject(code) { const e = new Error(code); e.code = code; throw e; }
export async function loadPinnedGame(sourceRoot) {
  const root = path.resolve(sourceRoot);
  if (fs.lstatSync(root).isSymbolicLink() || !fs.statSync(root).isDirectory()) reject('INVALID_CONSUMER_ROOT');
  for (const [name, expected] of Object.entries(pin.files)) {
    let target = root;
    for (const part of name.split('/')) {
      target = path.join(target, part);
      if (fs.lstatSync(target).isSymbolicLink()) reject('CONSUMER_LINK_REFUSED');
    }
    if (!fs.statSync(target).isFile() || fs.statSync(target).size > 100000) reject('INVALID_CONSUMER_SOURCE');
    const bytes = fs.readFileSync(target);
    if (blobHash(bytes) !== expected) reject('CONSUMER_SOURCE_MISMATCH');
    // Every static relative dependency must be covered by this exact pin; no package resolution.
    const text = bytes.toString('utf8');
    if (/\bimport\s*\(/.test(text)) reject('UNPINNED_DYNAMIC_IMPORT');
    for (const match of text.matchAll(/\bfrom\s*['"]([^'"]+)['"]/g)) {
      const specifier = match[1];
      if (['node:fs', 'node:path', 'node:crypto'].includes(specifier)) continue;
      if (!specifier.startsWith('.')) reject('UNPINNED_CONSUMER_IMPORT');
      const resolved = path.posix.normalize(path.posix.join(path.posix.dirname(name), specifier));
      if (!Object.hasOwn(pin.files, resolved)) reject('UNPINNED_CONSUMER_IMPORT');
    }
  }
  // Only explicitly chosen trusted source is imported, after validating the complete known graph.
  const [engine, world, store, primitives] = await Promise.all([
    import(pathToFileURL(path.join(root, 'server/core/engine.mjs')).href),
    import(pathToFileURL(path.join(root, 'server/core/world.mjs')).href),
    import(pathToFileURL(path.join(root, 'server/store.mjs')).href),
    import(pathToFileURL(path.join(root, 'server/core/primitives.mjs')).href),
  ]);
  return { ...engine, ...world, Store: store.Store, RuleError: primitives.RuleError };
}

export async function runProof(sourceRoot) {
  const api = await loadPinnedGame(sourceRoot);
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'yayay-open-gate-proof-'));
  const stores = new Set(); const results = [];
  const check = async (name, work) => { await work(); results.push({ name, status: 'PASS' }); };
  const open = directory => { const s = new api.Store(directory); stores.add(s); return s; };
  const close = store => { store.close(); stores.delete(store); };
  const hostFor = (store, data, actions = data.actions) => new OpenGateNarrativeHost({ store, definition: data.definition, api, actions });
  async function create(name) {
    const directory = path.join(root, name); const store = open(directory);
    const world = structuredClone(store.world);
    const player = api.createPlayer(world, 'Synthetic community', 'SYNTHETIC_AUTH_HASH_NOT_A_CREDENTIAL', 1000);
    world.revision++; store.commit(world);
    const data = await makeGameInputs({ actorId: player.id, entityIds: [player.survivors[0].id, player.survivors[2].id] });
    const host = hostFor(store, data); host.initialize(player.id);
    return { directory, store, data, host, actor: player.id };
  }
  function travel(caseData) {
    let now = 1000;
    caseData.store.commit(api.execute(caseData.store.world, caseData.actor, { type: 'travel', x: 24, z: 12 }, now).world);
    for (let i = 0; caseData.store.world.players[caseData.actor].path.length && i < 400; i++) {
      now += 200;
      const next = api.advance(caseData.store.world, now); assert.ok(next); caseData.store.commit(next);
    }
    assert.deepEqual(caseData.store.world.players[caseData.actor].pos, { x: 24, z: 12 });
    assert.equal(caseData.store.world.players[caseData.actor].path.length, 0);
  }
  const choice = (h, actor, id) => h.view(actor).dialogue.choices.find(c => c.id === id);
  let acceptedCase; let acceptedRequest;
  try {
    await check('location-controlled choices and side-effect-free preview', async () => {
      acceptedCase = await create('accepted');
      const { store, host, actor } = acceptedCase;
      const before = canonical(store.world);
      assert.equal(choice(host, actor, 'care').enabled, false);
      assert.equal(choice(host, actor, 'talk').enabled, false);
      assert.equal(choice(host, actor, 'wait').enabled, true);
      assert.equal(canonical(store.world), before);
      travel(acceptedCase);
      assert.equal(choice(host, actor, 'care').enabled, true);
      assert.equal(choice(host, actor, 'talk').enabled, true);
    });
    await check('real mission and narrative are persisted as one world snapshot', async () => {
      const { store, host, actor } = acceptedCase;
      const before = store.world; const medicine = before.players[actor].pack.medicine;
      acceptedRequest = gameRequest(host.view(actor), 'care', 'care-command');
      const result = host.dispatch(actor, acceptedRequest);
      assert.equal(result.kind, 'committed'); assert.equal(result.outcome, 'accepted');
      assert.equal(store.world.players[actor].pack.medicine, medicine - 1);
      assert.equal(store.world.players[actor].chapter, 1);
      assert.equal(store.world.players[actor].survivors.length, 4);
      assert.equal(before.players[actor].chapter, 0);
      assert.equal(store.world.revision, before.revision + 1);
      assert.equal(result.view.dialogue.sceneId, 'care-result');
      const saved = store.decode(fs.readFileSync(store.file, 'utf8'));
      assert.equal(saved.players[actor].chapter, 1);
      assert.equal(saved.yayayNarrative.sessions[0].checkpoint.history[0].outcome, 'accepted');
    });
    await check('restart replay and duplicate request do not repeat medicine or rewards', async () => {
      const c = acceptedCase; const before = canonical(c.store.world); close(c.store);
      c.store = open(c.directory); c.host = hostFor(c.store, c.data);
      assert.equal(c.host.view(c.actor).dialogue.sceneId, 'care-result');
      assert.equal(c.host.dispatch(c.actor, acceptedRequest).kind, 'duplicate');
      assert.equal(canonical(c.store.world), before);
    });
    await check('public dialogue excludes authentication and private author/fact notes', async () => {
      const text = JSON.stringify(acceptedCase.host.view(acceptedCase.actor));
      for (const privateValue of ['authHash', 'SYNTHETIC_AUTH', 'PRIVATE_', 'stock', 'checkpoint']) assert.equal(text.includes(privateValue), false);
    });
    await check('resource rejection preserves narrative and gameplay then permits a new choice', async () => {
      const c = await create('rejected'); travel(c);
      const w = structuredClone(c.store.world); w.players[c.actor].pack.medicine = 0; w.revision++; c.store.commit(w);
      assert.equal(choice(c.host, c.actor, 'care').enabled, false);
      const before = structuredClone(c.store.world.players[c.actor]);
      const request = gameRequest(c.host.view(c.actor), 'care', 'no-medicine');
      const result = c.host.dispatch(c.actor, request);
      assert.equal(result.outcome, 'rejected'); assert.equal(result.view.sequence, 0);
      assert.equal(result.view.dialogue.sceneId, 'approach');
      assert.deepEqual(c.store.world.players[c.actor], before);
      const persisted = loadGameCheckpoint(c.data.definition, canonical(c.store.world.yayayNarrative.sessions[0].checkpoint));
      assert.equal(persisted.history[0].outcome, 'rejected');
      close(c.store); c.store = open(c.directory); c.host = hostFor(c.store, c.data);
      assert.equal(c.host.dispatch(c.actor, request).kind, 'duplicate');
      const talk = c.host.dispatch(c.actor, gameRequest(c.host.view(c.actor), 'talk', 'supply-route'));
      assert.equal(talk.outcome, 'accepted'); assert.equal(talk.view.dialogue.sceneId, 'talk-result');
      assert.equal(c.store.world.players[c.actor].pack.supplies, before.pack.supplies - 4);
    });
    await check('stale request after independent game update is rejected without mutation', async () => {
      const c = await create('stale'); const request = gameRequest(c.host.view(c.actor), 'wait', 'old-view');
      c.store.commit(api.execute(c.store.world, c.actor, { type: 'stop' }).world);
      const before = canonical(c.store.world);
      assert.throws(() => c.host.dispatch(c.actor, request), { code: 'STALE_HOST_REVISION' });
      assert.equal(canonical(c.store.world), before);
    });
    await check('wrong actor and changed request ID contents are rejected', async () => {
      const c = acceptedCase;
      assert.throws(() => c.host.view('another-community'), { code: 'HOST_ACTOR_MISMATCH' });
      assert.throws(() => c.host.dispatch(c.actor, { ...acceptedRequest, choiceId: 'talk' }), { code: 'GAME_COMMAND_ID_REUSED' });
    });
    await check('restarting with changed trusted action registry refuses the checkpoint', async () => {
      const c = acceptedCase; const actions = new Map(c.data.actions);
      actions.set('clinic-care', { type: 'mission', mission: 'clinic', choice: 'talk' });
      const altered = hostFor(c.store, c.data, actions);
      assert.throws(() => altered.view(c.actor), { code: 'HOST_ACTION_REGISTRY_CHANGED' });
    });
    await check('unsupported host action and undeclared executable capability are refused', async () => {
      const c = acceptedCase; const actions = new Map(c.data.actions);
      actions.set('clinic-care', { type: 'consent', step: 'ready', confirm: true });
      assert.throws(() => hostFor(c.store, c.data, actions), { code: 'UNSUPPORTED_HOST_ACTION' });
      const definition = await bindGame(c.data.story, c.data.release, c.data.artifacts,
        JSON.stringify({ ...c.data.binding, supportedCapabilities: [...c.data.binding.supportedCapabilities, 'game.arbitrary/1'] }));
      assert.throws(() => new OpenGateNarrativeHost({ store: c.store, definition, api, actions: c.data.actions }), { code: 'UNIMPLEMENTED_HOST_CAPABILITY' });
    });
    await check('equipment binding resolves role and item through actual game ownership rules', async () => {
      const c = await create('equipment');
      const item = Object.values(c.store.world.items).find(i => i.owner === c.actor && i.def === 'boots' && i.location === 'storage');
      const binding = { ...c.data.binding, instanceId: 'equipment-story' };
      const definition = await bindGame(c.data.story, c.data.release, c.data.artifacts, JSON.stringify(binding));
      const actions = new Map(c.data.actions);
      actions.set('clinic-care', { type: 'equip', roleId: 'iona', itemId: item.id });
      const host = new OpenGateNarrativeHost({ store: c.store, definition, api, actions }); host.initialize(c.actor);
      assert.equal(host.dispatch(c.actor, gameRequest(host.view(c.actor), 'care', 'equip-boots')).outcome, 'accepted');
      assert.equal(c.store.world.players[c.actor].survivors[0].utility, item.id);
      assert.equal(c.store.world.items[item.id].survivor, c.data.binding.roles[0].entityId);
    });
    await check('save failure before writing blocks retries and leaves disk unchanged', async () => {
      const c = await create('before-write'); travel(c);
      const original = c.store.commit.bind(c.store); const disk = fs.readFileSync(c.store.file, 'utf8');
      c.store.commit = () => { throw new Error('synthetic pre-write failure'); };
      const request = gameRequest(c.host.view(c.actor), 'care', 'write-failed');
      assert.throws(() => c.host.dispatch(c.actor, request), { code: 'PERSISTENCE_OUTCOME_UNKNOWN' });
      assert.throws(() => c.host.dispatch(c.actor, request), { code: 'PERSISTENCE_OUTCOME_UNKNOWN' });
      assert.throws(() => hostFor(c.store, c.data), { code: 'PERSISTENCE_READBACK_REQUIRED' });
      assert.equal(fs.readFileSync(c.store.file, 'utf8'), disk);
      c.store.commit = original; close(c.store); c.store = open(c.directory); c.host = hostFor(c.store, c.data);
      assert.equal(c.host.view(c.actor).sequence, 0);
      // Only after a fresh readback establishes absence does an explicit new dispatch proceed.
      assert.equal(c.host.dispatch(c.actor, request).outcome, 'accepted');
    });
    await check('save succeeds then throws: restart finds accepted result without replaying effects', async () => {
      const c = await create('after-write'); travel(c); const original = c.store.commit.bind(c.store);
      c.store.commit = world => { original(world); throw new Error('synthetic post-write failure'); };
      const request = gameRequest(c.host.view(c.actor), 'care', 'write-uncertain');
      assert.throws(() => c.host.dispatch(c.actor, request), { code: 'PERSISTENCE_OUTCOME_UNKNOWN' });
      const written = fs.readFileSync(c.store.file, 'utf8');
      assert.throws(() => c.host.view(c.actor), { code: 'PERSISTENCE_OUTCOME_UNKNOWN' });
      close(c.store); c.store = open(c.directory); c.host = hostFor(c.store, c.data);
      assert.equal(c.host.dispatch(c.actor, request).kind, 'duplicate');
      assert.equal(fs.readFileSync(c.store.file, 'utf8'), written);
      assert.equal(c.store.world.players[c.actor].chapter, 1);
    });
    await check('checksum corruption is rejected by actual consumer save decoder', async () => {
      const c = acceptedCase; const envelope = JSON.parse(fs.readFileSync(c.store.file, 'utf8'));
      envelope.payload += ' ';
      assert.throws(() => c.store.decode(JSON.stringify(envelope)));
    });
    await check('unknown narrative checkpoint fields are rejected, not silently reset', async () => {
      const c = await create('corrupt-checkpoint');
      const altered = structuredClone(c.store.world);
      altered.yayayNarrative.sessions[0].checkpoint.injected = true;
      c.store.commit(altered);
      assert.throws(() => c.host.view(c.actor), { code: 'UNKNOWN_FIELD' });
    });
    await check('modified consumer source is rejected before module import', async () => {
      const wrongRoot = path.join(root, 'tampered-source');
      for (const name of Object.keys(pin.files)) {
        const target = path.join(wrongRoot, name); fs.mkdirSync(path.dirname(target), { recursive: true });
        fs.copyFileSync(path.join(sourceRoot, name), target);
      }
      fs.appendFileSync(path.join(wrongRoot, 'server/core/engine.mjs'), '\n// synthetic changed source\n');
      await assert.rejects(loadPinnedGame(wrongRoot), { code: 'CONSUMER_SOURCE_MISMATCH' });
    });
    return {
      schema: 'yayay.open-gate-proof/0.1', status: 'PASS', consumer: { repository: pin.repository, revision: pin.revision, files: pin.files },
      environment: { node: process.version, platform: process.platform, arch: process.arch },
      checks: results, count: results.length,
      sourceStoryDigest: acceptedCase.data.story.digest,
      scope: 'Real unchanged game execute/advance/world/Store modules with new YAYAY reference host and synthetic worlds.',
      limits: ['No live game HTTP/UI installation.', 'No production save or credential was read.', 'No C#/Unity, Windows launcher or complete game suite acceptance.', 'Failure injection wraps the actual Store; it is not a hardware power-loss test.'],
    };
  } finally {
    for (const store of stores) store.close();
    fs.rmSync(root, { recursive: true, force: true }); // Only the mkdtemp directory owned by this invocation.
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [, , sourceRoot, output, ...extra] = process.argv;
  if (!sourceRoot || !output || extra.length) {
    console.error('Usage: node engine/tools/verify-open-gate.mjs TRUSTED_GAME_SOURCE NEW_REPORT.json');
    process.exitCode = 2;
  } else {
    try {
      if (fs.existsSync(output)) reject('REPORT_ALREADY_EXISTS');
      const report = await runProof(sourceRoot);
      fs.writeFileSync(output, JSON.stringify(report, null, 2) + '\n', { flag: 'wx', mode: 0o600 });
      console.log(JSON.stringify({ status: report.status, checks: report.count, consumerRevision: pin.revision }));
    } catch (error) {
      console.error(`PROOF_FAILED:${/^[A-Z][A-Z0-9_]{1,80}$/.test(error.code ?? '') ? error.code : 'VALIDATION_OR_ENVIRONMENT'}`);
      process.exitCode = 1;
    }
  }
}
