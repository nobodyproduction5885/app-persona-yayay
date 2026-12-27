/** Small contract combinators: the same definitions produce types and JSON Schema. */
export class ContractError extends Error {
  constructor(public readonly code: string, public readonly location = '$') {
    super(`${code} at ${location}`);
    this.name = 'ContractError';
  }
}
export function requireThat(condition: unknown, code: string, location = '$'): asserts condition {
  if (!condition) throw new ContractError(code, location);
}
export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
export interface Rule<T> { schema: Record<string, unknown>; parse(value: unknown, path?: string): T }
export type Value<R> = R extends Rule<infer T> ? T : never;

export function text(max = 4000, pattern?: string): Rule<string> {
  const exactPattern = pattern ? `${pattern}(?![\\s\\S])` : undefined;
  return {
    schema: { type: 'string', minLength: 1, maxLength: max, ...(exactPattern ? { pattern: exactPattern } : {}) },
    parse(value, path = '$') {
      requireThat(typeof value === 'string' && value.length > 0 && [...value].length <= max,
        'INVALID_TEXT', path);
      requireThat(!exactPattern || new RegExp(exactPattern).test(value), 'INVALID_FORMAT', path);
      return value;
    },
  };
}
export function oneOf<const T extends readonly string[]>(...values: T): Rule<T[number]> {
  return { schema: { enum: values }, parse(value, path = '$') {
    requireThat(typeof value === 'string' && values.includes(value), 'INVALID_ENUM', path);
    return value as T[number];
  } };
}
export function nullable<T>(rule: Rule<T>): Rule<T | null> {
  return { schema: { anyOf: [rule.schema, { type: 'null' }] }, parse(value, path = '$') {
    return value === null ? null : rule.parse(value, path);
  } };
}
export function list<T>(rule: Rule<T>, max = 256, min = 0): Rule<T[]> {
  return { schema: { type: 'array', items: rule.schema, maxItems: max, minItems: min },
    parse(value, path = '$') {
      requireThat(Array.isArray(value) && value.length >= min && value.length <= max,
        'INVALID_ARRAY', path);
      return value.map((item, i) => rule.parse(item, `${path}[${i}]`));
    } };
}
export function record<S extends Record<string, Rule<unknown>>>(shape: S): Rule<{ [K in keyof S]: Value<S[K]> }> {
  return {
    schema: { type: 'object', properties: Object.fromEntries(Object.entries(shape).map(([k, v]) => [k, v.schema])),
      required: Object.keys(shape), additionalProperties: false },
    parse(value, path = '$') {
      requireThat(value !== null && typeof value === 'object' && !Array.isArray(value), 'INVALID_OBJECT', path);
      const source = value as Record<string, unknown>;
      requireThat(Object.keys(source).every(key => Object.hasOwn(shape, key)), 'UNKNOWN_FIELD', path);
      const result: Record<string, unknown> = {};
      for (const [key, rule] of Object.entries(shape)) {
        requireThat(Object.hasOwn(source, key), 'MISSING_FIELD', `${path}.${key}`);
        result[key] = rule.parse(source[key], `${path}.${key}`);
      }
      return result as { [K in keyof S]: Value<S[K]> };
    },
  };
}
export const integer: Rule<number> = { schema: { type: 'integer', minimum: 0, maximum: Number.MAX_SAFE_INTEGER },
  parse(value, path = '$') {
    requireThat(typeof value === 'number' && Number.isSafeInteger(value) && value >= 0, 'INVALID_INTEGER', path);
    return value;
  } };
export const boolean: Rule<boolean> = { schema: { type: 'boolean' }, parse(value, path = '$') {
  requireThat(typeof value === 'boolean', 'INVALID_BOOLEAN', path); return value;
} };

/** Imported extensions are inert, size-bounded JSON, never modules or commands to execute. */
export const jsonObject: Rule<Record<string, Json>> = {
  schema: { type: 'object', description: 'Inert JSON; parser also enforces global size/depth/key limits.' },
  parse(value, path = '$') {
    requireThat(value !== null && typeof value === 'object' && !Array.isArray(value), 'INVALID_OBJECT', path);
    return parseJson(JSON.stringify(value)) as Record<string, Json>;
  },
};
export const MAX_JSON_BYTES = 1_048_576;
export function parseJson(textValue: string): Json {
  requireThat(typeof textValue === 'string' && textValue.length <= MAX_JSON_BYTES, 'INPUT_TOO_LARGE');
  requireThat(new TextEncoder().encode(textValue).byteLength <= MAX_JSON_BYTES, 'INPUT_TOO_LARGE');
  let value: Json;
  try { value = JSON.parse(textValue) as Json; } catch { throw new ContractError('INVALID_JSON'); }
  let nodes = 0;
  function walk(item: Json, depth: number): void {
    requireThat(depth <= 32 && ++nodes <= 30000, 'JSON_LIMIT');
    if (typeof item === 'number') {
      requireThat(Number.isFinite(item), 'INVALID_NUMBER');
      requireThat(!Number.isInteger(item) || Number.isSafeInteger(item), 'UNSAFE_INTEGER');
    }
    if (item === null || typeof item !== 'object') return;
    for (const key of Object.keys(item)) {
      requireThat(!['__proto__', 'prototype', 'constructor'].includes(key), 'UNSAFE_KEY');
      walk((item as Record<string, Json>)[key]!, depth + 1);
    }
  }
  walk(value, 0);
  return value;
}
export function canonical(value: unknown): string {
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`;
  return `{${Object.keys(value).sort().map(key => `${JSON.stringify(key)}:${canonical((value as Record<string, unknown>)[key])}`).join(',')}}`;
}
export function freeze<T>(value: T): T {
  if (value && typeof value === 'object') {
    Object.values(value).forEach(freeze);
    Object.freeze(value);
  }
  return value;
}
