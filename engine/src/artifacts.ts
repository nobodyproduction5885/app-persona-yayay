import { capability, id } from './contracts.js';
import { canonical, freeze, list, nullable, oneOf, parseJson, record, requireThat, text } from './validation.js';
import type { Value } from './validation.js';

const digest = text(64, '^[a-f0-9]{64}$');
const status = oneOf('draft', 'approved');
const artifactRef = record({ id, revision: id, digest: nullable(digest) });
const behavior = record({
  background: nullable(text(8000)),
  values: list(text(240), 64),
  priorities: list(text(240), 64),
  wants: list(text(500), 64),
  fears: list(text(500), 64),
  obligations: list(text(500), 64),
  loyalties: list(text(500), 64),
  speech: record({
    style: text(2000),
    directives: list(text(500), 64),
    examples: list(record({ context: text(1000), text: text(4000) }), 64),
  }),
  constraints: list(text(1000), 64),
  knowledgeRefs: list(id, 256),
  relationshipRefs: list(id, 256),
});

export const characterRule = record({
  schema: oneOf('yayay.character/0.1'),
  id,
  revision: id,
  status,
  name: text(120),
  summary: text(4000),
  behavior,
  capabilities: record({ required: list(capability, 64), optional: list(capability, 64) }),
});

const portrayalSource = record({ kind: oneOf('character', 'historical-dossier'), id, revision: id });
export const portrayalRule = record({
  schema: oneOf('yayay.portrayal/0.1'),
  id,
  revision: id,
  status,
  name: text(120),
  summary: text(4000),
  source: portrayalSource,
  departures: list(record({ field: text(240), rationale: text(2000) }), 128),
  behavior,
  capabilities: record({ required: list(capability, 64), optional: list(capability, 64) }),
});

export type CharacterRevision = Value<typeof characterRule>;
export type PortrayalRevision = Value<typeof portrayalRule>;
export type ArtifactRef = Value<typeof artifactRef>;

export interface PreparedArtifact<T> { readonly data: T; readonly digest: string }
const prepared = new WeakSet<object>();
function unique(values: readonly string[], location: string): void {
  requireThat(new Set(values).size === values.length, 'DUPLICATE_ID', location);
}
async function sha256(value: unknown): Promise<string> {
  const bytes = new TextEncoder().encode(canonical(value));
  const hash = await globalThis.crypto.subtle.digest('SHA-256', bytes);
  return [...new Uint8Array(hash)].map(x => x.toString(16).padStart(2, '0')).join('');
}
function validateBehavior(value: CharacterRevision['behavior'] | PortrayalRevision['behavior']): void {
  unique(value.knowledgeRefs, '$.behavior.knowledgeRefs');
  unique(value.relationshipRefs, '$.behavior.relationshipRefs');
}
function validateCapabilities(value: {required:string[]; optional:string[]}): void {
  unique([...value.required, ...value.optional], '$.capabilities');
}

export async function loadCharacter(json: string): Promise<PreparedArtifact<CharacterRevision>> {
  const data = characterRule.parse(parseJson(json));
  validateBehavior(data.behavior); validateCapabilities(data.capabilities);
  const result = freeze({ data, digest: await sha256(data) }); prepared.add(result); return result;
}
export async function loadPortrayal(json: string): Promise<PreparedArtifact<PortrayalRevision>> {
  const data = portrayalRule.parse(parseJson(json));
  validateBehavior(data.behavior); validateCapabilities(data.capabilities);
  requireThat(!(data.source.kind === 'character' && data.source.id === data.id && data.source.revision === data.revision),
    'SELF_SOURCE', '$.source');
  const fields = data.departures.map(x => x.field); unique(fields, '$.departures');
  const result = freeze({ data, digest: await sha256(data) }); prepared.add(result); return result;
}
export function assertPreparedArtifact(value: PreparedArtifact<CharacterRevision | PortrayalRevision>): void {
  requireThat(prepared.has(value), 'UNPREPARED_ARTIFACT');
}
export const characterJsonSchema = freeze({$schema:'https://json-schema.org/draft/2020-12/schema', title:'YAYAY Character 0.1 (candidate contract)', ...characterRule.schema});
export const portrayalJsonSchema = freeze({$schema:'https://json-schema.org/draft/2020-12/schema', title:'YAYAY Portrayal 0.1 (candidate contract)', ...portrayalRule.schema});
