import { boolean, freeze, integer, jsonObject, list, nullable, oneOf, record, text } from './validation.js';
import type { Value } from './validation.js';

export const id = text(64, '^[A-Za-z0-9][A-Za-z0-9._-]*$');
export const capability = text(120, '^[a-z][a-z0-9-]*(\\.[a-z][a-z0-9-]*)+/[1-9][0-9]*$');
const condition = record({ kind: oneOf('knows', 'not-knows'), characterId: id, factId: id });
const reveal = record({ factId: id, to: list(id, 32, 1) });
const effect = record({ capability, payload: jsonObject });
const choice = record({ id, label: text(240), target: nullable(id), requires: list(condition),
  reveals: list(reveal), effects: list(effect, 32) });
const beat = record({ id, speaker: id, text: text(), direction: nullable(text(1000)),
  requires: list(condition), choices: list(choice, 32, 1) });
export const bundleRule = record({
  schema: oneOf('yayay.scene-bundle/0.1'), id, revision: id, status: oneOf('draft', 'approved'),
  capabilities: record({ required: list(capability, 64), optional: list(capability, 64) }),
  extensions: list(record({ capability, payload: jsonObject }), 64),
  characters: list(record({ id, revision: id, name: text(120), summary: text(),
    values: list(text(240), 32), speechStyle: text(1000) }), 32, 1),
  facts: list(record({ id, text: text(), provenance: record({
    category: oneOf('authored', 'documented', 'interpretation', 'disputed'), reference: nullable(id),
  }) }), 256),
  story: record({ id, arcs: list(record({ id, parentId: nullable(id), question: text(1000) }), 128, 1) }),
  scene: record({ id, participants: list(id, 32, 1), arcIds: list(id, 128, 1), start: id,
    initialKnowledge: list(record({ characterId: id, factIds: list(id, 256) }), 32),
    beats: list(beat, 256, 1) }),
});
export type Bundle = Value<typeof bundleRule>;
export type Choice = Value<typeof choice>;
export type Condition = Value<typeof condition>;
export type HostEffect = Value<typeof effect>;
export const commandRule = record({ id, choiceId: id, expectedSequence: integer });
export const receiptRule = record({ id, accepted: boolean });
export type Command = Value<typeof commandRule>;
export type HostReceipt = Value<typeof receiptRule>;
export const historyEntry = record({ command: commandRule, receipt: receiptRule });
export type HistoryEntry = Value<typeof historyEntry>;
export const saveRule = record({ schema: oneOf('yayay.scene-save/0.1'),
  bundleDigest: text(64, '^[a-f0-9]{64}$'), history: list(historyEntry, 1000) });
export const bundleJsonSchema = freeze({
  $schema: 'https://json-schema.org/draft/2020-12/schema',
  title: 'YAYAY Scene Bundle 0.1 (candidate contract)', ...bundleRule.schema,
});
export const CORE_CAPABILITIES = Object.freeze(['yayay.dialogue/1', 'yayay.knowledge/1', 'yayay.arcs/1']);
