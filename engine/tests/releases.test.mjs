import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import {
  canonical, CONTRACT_SUPPORT, loadRelease, preflightRelease, releaseJsonSchema, sha256Canonical,
} from '../dist/index.js';

const base = JSON.parse(await readFile(new URL('../fixtures/conformance/story-release.json', import.meta.url), 'utf8'));
const canonicalFixture = JSON.parse(await readFile(new URL('../fixtures/conformance/canonical-v0.1.json', import.meta.url), 'utf8'));
const changed = fn => { const v = structuredClone(base); fn(v); return JSON.stringify(v); };

test('release contract is strict, prepared, immutable and digest-pinned', async () => {
  const release = await loadRelease(JSON.stringify(base));
  assert.equal(release.data.status, 'approved');
  assert.equal(release.digest.length, 64);
  assert.throws(() => { release.data.label = 'mutated'; }, TypeError);
  assert.equal(preflightRelease(release, ['yayay.dialogue/1']).selectable, true);
  assert.deepEqual(preflightRelease(release, ['yayay.dialogue/1']).warnings, ['UNSUPPORTED_OPTIONAL:speech.delivery/1']);
});

test('candidate and deprecated releases remain explicit', async () => {
  const candidate = await loadRelease(changed(x => { x.status = 'candidate'; }));
  const deprecated = await loadRelease(changed(x => { x.status = 'deprecated'; }));
  assert.equal(preflightRelease(candidate, ['yayay.dialogue/1']).selectable, false);
  assert.deepEqual(preflightRelease(candidate, ['yayay.dialogue/1']).warnings,
    ['UNSUPPORTED_OPTIONAL:speech.delivery/1', 'RELEASE_NOT_APPROVED']);
  assert.equal(preflightRelease(deprecated, ['yayay.dialogue/1']).compatible, true);
  assert.equal(preflightRelease(deprecated, ['yayay.dialogue/1']).selectable, false);
  assert.deepEqual(preflightRelease(deprecated, ['yayay.dialogue/1']).warnings,
    ['UNSUPPORTED_OPTIONAL:speech.delivery/1', 'RELEASE_DEPRECATED']);
});

test('required unsupported capabilities block release compatibility', async () => {
  const release = await loadRelease(JSON.stringify(base));
  const result = preflightRelease(release, []);
  assert.equal(result.compatible, false);
  assert.equal(result.selectable, false);
  assert.deepEqual(result.missing, ['yayay.dialogue/1']);
});

for (const [name, mutate, code] of [
  ['unknown schema', x => { x.schema = 'yayay.release/9.9'; }, 'INVALID_ENUM'],
  ['unknown field', x => { x.secret = true; }, 'UNKNOWN_FIELD'],
  ['duplicate capability', x => { x.capabilities.optional.push('yayay.dialogue/1'); }, 'DUPLICATE_CAPABILITY'],
  ['digest mismatch', x => { x.contentDigest = 'b'.repeat(64); }, 'CONTENT_DIGEST_MISMATCH'],
  ['self supersedes', x => { x.supersedes = {id:'crossing',revision:'r1'}; }, 'SELF_SUPERSEDES'],
  ['unsafe id', x => { x.id = '../crossing'; }, 'INVALID_FORMAT'],
]) test(`release rejects ${name}`, async () => {
  await assert.rejects(loadRelease(changed(mutate)), {code});
});

test('canonical digest fixture is order-independent and byte-stable for the candidate algorithm', async () => {
  const a = canonicalFixture.input;
  const b = {nested:{a:'one', b:'two'}, a:[1,true,null], z:'Ω'};
  assert.equal(canonical(a), canonicalFixture.canonical);
  assert.equal(await sha256Canonical(a), await sha256Canonical(b));
  assert.equal(await sha256Canonical(a), canonicalFixture.sha256);
});

test('support policy and release schema remain candidate and frozen', () => {
  assert.equal(CONTRACT_SUPPORT.release.current, 'yayay.release/0.1');
  assert.equal(CONTRACT_SUPPORT.release.status, 'candidate');
  assert.throws(() => CONTRACT_SUPPORT.release.accepted.push('future'), TypeError);
  assert.equal(releaseJsonSchema.additionalProperties, false);
  assert.throws(() => releaseJsonSchema.properties.schema.enum.push('future'), TypeError);
});
