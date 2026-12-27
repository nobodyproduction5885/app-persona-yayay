/** A new medium-neutral format. Existing story/scene 0.1 readers are unchanged. */
import { capability, id } from './contracts.js';
import { freeze, jsonObject, list, nullable, oneOf, parseJson, record, requireThat, text } from './validation.js';
import type { Json, Rule, Value } from './validation.js';

/** Extend an existing strict record with truly optional fields, not required placeholders. */
function optionalFields<T extends object, S extends Record<string, Rule<unknown>>>(
  base: Rule<T>, optional: S,
): Rule<T & { [K in keyof S]?: Value<S[K]> }> {
  type Result = T & { [K in keyof S]?: Value<S[K]> };
  return {
    schema: { ...base.schema, properties: { ...base.schema.properties as object,
      ...Object.fromEntries(Object.entries(optional).map(([key, rule]) => [key, rule.schema])) } },
    parse(value, path = '$') {
      requireThat(value !== null && typeof value === 'object' && !Array.isArray(value), 'INVALID_OBJECT', path);
      const rest = { ...value } as Record<string, unknown>;
      const extras: Record<string, unknown> = {};
      for (const [key, rule] of Object.entries(optional)) {
        if (Object.hasOwn(rest, key)) {
          extras[key] = rule.parse(rest[key], `${path}.${key}`);
          delete rest[key];
        }
      }
      return { ...base.parse(rest, path), ...extras } as Result;
    },
  };
}
function tagged<S extends Record<string, Rule<unknown>>>(variants: S): Rule<Value<S[keyof S]>> {
  return {
    schema: { oneOf: Object.values(variants).map(rule => rule.schema) },
    parse(value, path = '$') {
      requireThat(value !== null && typeof value === 'object', 'INVALID_OBJECT', path);
      const kind = (value as Record<string, unknown>).kind;
      requireThat(typeof kind === 'string' && Object.hasOwn(variants, kind), 'UNKNOWN_KIND', path);
      return variants[kind]!.parse(value, path) as Value<S[keyof S]>;
    },
  };
}
export function plainText(max: number, singleLine = false): Rule<string> {
  const base = text(max);
  return { schema: { ...base.schema, description: 'Nonblank Unicode plain text; no terminal controls.' },
    parse(value, path = '$') {
      const result = base.parse(value, path);
      requireThat(result.trim().length > 0 && !(singleLine
        ? /[\x00-\x1f\x7f-\x9f\u2028\u2029]/u
        : /[\x00-\x08\x0b-\x1f\x7f-\x9f]/u).test(result), 'INVALID_PLAIN_TEXT', path);
      return result;
    } };
}

/** In addition to the shared size/depth limits, reject duplicate keys and invalid Unicode. */
export function parseCompositionJson(input: string): Json {
  const parsed = parseJson(input); // Syntax and bounds first; the scan only visits valid JSON tokens.
  const stack: (Set<string> | null)[] = [];
  const token = /"(?:[^"\\]|\\[\s\S])*"|[\[\]{}]/g;
  for (const match of input.matchAll(token)) {
    const word = match[0];
    if (word === '{') { stack.push(new Set()); continue; }
    if (word === '[') { stack.push(null); continue; }
    if (word === '}' || word === ']') { stack.pop(); continue; }
    const decoded = JSON.parse(word) as string;
    for (let i = 0; i < decoded.length; i++) {
      const unit = decoded.charCodeAt(i);
      if (unit >= 0xd800 && unit <= 0xdbff) {
        const next = decoded.charCodeAt(++i);
        requireThat(next >= 0xdc00 && next <= 0xdfff, 'INVALID_UNICODE');
      } else requireThat(unit < 0xdc00 || unit > 0xdfff, 'INVALID_UNICODE');
    }
    let end = match.index + word.length;
    while (/\s/.test(input[end] ?? '') && end < input.length) end++;
    if (input[end] === ':') {
      const keys = stack[stack.length - 1];
      requireThat(keys && !keys.has(decoded), 'DUPLICATE_JSON_KEY');
      keys.add(decoded);
    }
  }
  return parsed;
}

const end = record({ kind: oneOf('end') });
const jump = record({ kind: oneOf('jump'), target: id });
const branch = record({ kind: oneOf('branch'), prompt: plainText(400),
  options: list(record({ id, label: plainText(240), target: nullable(id) }), 16, 2) });
const flow = tagged({ end, jump, branch });
const speech = <K extends 'dialogue' | 'narration'>(kind: K) => optionalFields(
  record({ id, kind: oneOf(kind), speaker: id, text: plainText(4000) }),
  { recipients: list(id, 32), direction: plainText(1000), flow },
);
const prose = optionalFields(record({ id, kind: oneOf('prose'), text: plainText(4000) }), { flow });
const heading = optionalFields(record({ id, kind: oneOf('heading'), text: plainText(240, true) }), { flow });
export const cueRule = tagged({ dialogue: speech('dialogue'), narration: speech('narration'), prose, heading });
const hash = text(64, '^[a-f0-9]{64}$');
export const castRule = record({ roleId: id, kind: oneOf('character', 'portrayal'), id, revision: id, digest: hash });
export const COMPOSITION_CAPABILITIES = Object.freeze(['yayay.composition/1', 'yayay.composition-flow/1']);
export const compositionRule = optionalFields(record({
  schema: oneOf('yayay.composition/0.1'), id, revision: id, status: oneOf('draft', 'approved'),
  title: plainText(240, true), cast: list(castRule, 32, 1), cues: list(cueRule, 512, 1),
  capabilities: record({ required: list(capability, 64, 1), optional: list(capability, 64) }),
}), { extensions: list(record({ capability, payload: jsonObject }), 64) });
export const selectionRule = record({
  schema: oneOf('yayay.composition-selection/0.1'), compositionDigest: hash,
  decisions: list(record({ cueId: id, optionId: id }), 256), acknowledgedWarnings: list(text(180), 128),
});
export type Composition = Value<typeof compositionRule>;
export type Cue = Value<typeof cueRule>;
export type SpokenCue = Extract<Cue, { kind: 'dialogue' | 'narration' }>;
export type CastReference = Value<typeof castRule>;
export type SelectionRequest = Value<typeof selectionRule>;
export function isSpoken(cue: Cue): cue is SpokenCue { return cue.kind === 'dialogue' || cue.kind === 'narration'; }
export const compositionJsonSchema = freeze({ $schema: 'https://json-schema.org/draft/2020-12/schema',
  title: 'YAYAY medium-neutral composition (candidate)', ...compositionRule.schema });
export const compositionSelectionJsonSchema = freeze({ $schema: 'https://json-schema.org/draft/2020-12/schema',
  ...selectionRule.schema });
export const COMPOSITION_SUPPORT = freeze({
  input: 'yayay.composition/0.1', selection: 'yayay.composition-selection/0.1',
  selected: 'yayay.selected-composition/0.1', text: 'yayay.composition-text/0.1',
  performance: 'yayay.performance-draft/0.1', status: 'candidate',
} as const);
