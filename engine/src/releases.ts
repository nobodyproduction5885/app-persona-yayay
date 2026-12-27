import { capability, id } from './contracts.js';
import { canonical, freeze, list, nullable, oneOf, parseJson, record, requireThat, text } from './validation.js';
import type { Value } from './validation.js';

const digest = text(64, '^[a-f0-9]{64}$');
const releaseRefRule = record({ id, revision: id });
const artifactRefRule = record({
  kind: oneOf('character', 'portrayal', 'story', 'scene'),
  id,
  revision: id,
  digest: nullable(digest),
});

export const releaseRule = record({
  schema: oneOf('yayay.release/0.1'),
  kind: oneOf('character', 'portrayal', 'story'),
  id,
  revision: id,
  status: oneOf('candidate', 'approved', 'deprecated'),
  content: artifactRefRule,
  contentDigest: digest,
  supersedes: nullable(releaseRefRule),
  capabilities: record({ required: list(capability, 64), optional: list(capability, 64) }),
  label: text(120),
  notes: nullable(text(2000)),
});

export async function sha256Canonical(value: unknown): Promise<string> {
  const bytes = new TextEncoder().encode(canonical(value));
  const hash = await globalThis.crypto.subtle.digest('SHA-256', bytes);
  return [...new Uint8Array(hash)].map(x => x.toString(16).padStart(2, '0')).join('');
}

export type ReleaseManifest = Value<typeof releaseRule>;
export interface PreparedRelease { readonly data: ReleaseManifest; readonly digest: string }
const prepared = new WeakSet<object>();

function unique(values: readonly string[], location: string): void {
  requireThat(new Set(values).size === values.length, 'DUPLICATE_CAPABILITY', location);
}

export async function loadRelease(json: string): Promise<PreparedRelease> {
  const data = releaseRule.parse(parseJson(json));
  unique([...data.capabilities.required, ...data.capabilities.optional], '$.capabilities');
  requireThat(data.contentDigest === data.content.digest || data.content.digest === null,
    'CONTENT_DIGEST_MISMATCH', '$.contentDigest');
  if (data.supersedes !== null) {
    requireThat(!(data.supersedes.id === data.id && data.supersedes.revision === data.revision),
      'SELF_SUPERSEDES', '$.supersedes');
  }
  const result = freeze({ data, digest: await sha256Canonical(data) });
  prepared.add(result);
  return result;
}

export function assertPreparedRelease(release: PreparedRelease): void {
  requireThat(prepared.has(release), 'UNPREPARED_RELEASE');
}

export interface ReleaseCompatibility {
  readonly compatible: boolean;
  readonly selectable: boolean;
  readonly missing: readonly string[];
  readonly warnings: readonly string[];
}

/** Deprecated releases remain reproducible for pinned consumers but are not selectable for new adoption. */
export function preflightRelease(release: PreparedRelease, supported: readonly string[]): ReleaseCompatibility {
  assertPreparedRelease(release);
  const missing = release.data.capabilities.required.filter(x => !supported.includes(x));
  return freeze({
    compatible: missing.length === 0,
    selectable: missing.length === 0 && release.data.status === 'approved',
    missing,
    warnings: [
      ...release.data.capabilities.optional.filter(x => !supported.includes(x)).map(x => `UNSUPPORTED_OPTIONAL:${x}`),
      ...(release.data.status === 'deprecated' ? ['RELEASE_DEPRECATED'] : []),
      ...(release.data.status === 'candidate' ? ['RELEASE_NOT_APPROVED'] : []),
    ],
  });
}

export const releaseJsonSchema = freeze({
  $schema: 'https://json-schema.org/draft/2020-12/schema',
  title: 'YAYAY Release 0.1 (candidate contract)',
  ...releaseRule.schema,
});

export const CONTRACT_SUPPORT = freeze({
  sceneBundle: { current: 'yayay.scene-bundle/0.1', accepted: ['yayay.scene-bundle/0.1'], status: 'candidate' },
  sceneSave: { current: 'yayay.scene-save/0.1', accepted: ['yayay.scene-save/0.1'], status: 'candidate' },
  productionRequest: { current: 'yayay.production-request/0.1', accepted: ['yayay.production-request/0.1'], status: 'candidate' },
  release: { current: 'yayay.release/0.1', accepted: ['yayay.release/0.1'], status: 'candidate' },
  character: { current: 'yayay.character/0.1', accepted: ['yayay.character/0.1'], status: 'candidate' },
  portrayal: { current: 'yayay.portrayal/0.1', accepted: ['yayay.portrayal/0.1'], status: 'candidate' },
  storyBundle: { current: 'yayay.story-bundle/0.1', accepted: ['yayay.story-bundle/0.1'], status: 'candidate' },
  storySave: { current: 'yayay.story-save/0.1', accepted: ['yayay.story-save/0.1'], status: 'candidate' },
  storyProductionRequest: { current: 'yayay.story-production-request/0.1', accepted: ['yayay.story-production-request/0.1'], status: 'candidate' },
} as const);
