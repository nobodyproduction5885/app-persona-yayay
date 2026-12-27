/** Explicit, lossy selected-path conversion. Not a state-save or reversible story migration. */
import { assertPreparedStory } from './story-contracts.js';
import type { PreparedStory } from './story-contracts.js';
import { compileStoryProduction } from './story-runtime.js';
import { id } from './contracts.js';
import { list, record, requireThat, freeze } from './validation.js';
import { plainText } from './composition-contracts.js';
import { loadComposition } from './composition-model.js';

const headerRule = record({ id, revision: id, title: plainText(240, true) });

export async function compositionFromStoryPath(story: PreparedStory, choices: readonly string[], headerInput: unknown) {
  assertPreparedStory(story);
  const header = headerRule.parse(headerInput);
  const selectedChoices = list(id, 512, 1).parse(choices);
  const production = compileStoryProduction(story, selectedChoices);
  // Unknown optional features must not disappear during conversion without a defined adapter.
  requireThat(production.warnings.length === 0, 'CONVERSION_REQUIRES_CAPABILITY_REVIEW');
  const usedRoles = new Set(production.lines.flatMap(line => [line.speaker.roleId, ...line.recipients]));
  const document = {
    schema: 'yayay.composition/0.1', ...header, status: 'draft',
    cast: story.data.cast.filter(c => usedRoles.has(c.roleId)).map(c => ({ ...c })),
    cues: production.lines.map((line, i) => ({
      id: `line.${i}`, kind: 'dialogue', speaker: line.speaker.roleId, text: line.spokenText,
      recipients: [...line.recipients], ...(line.direction === null ? {} : { direction: line.direction }),
    })),
    capabilities: { required: ['yayay.composition/1'], optional: [] },
  };
  const composition = await loadComposition(JSON.stringify(document));
  return freeze({ composition, report: {
    schema: 'yayay.story-path-conversion/0.1', source: production.source,
    selectedChoices, outputDigest: composition.digest, requiresReview: true, reversible: false,
    mapping: production.lines.map((line, i) => ({ outputCueId: `line.${i}`, sourceSceneId: line.sceneId, sourceBeatId: line.beatId })),
    notCopied: ['unselected-branches', 'choice-conditions', 'facts-and-knowledge-state', 'narrative-events',
      'arc-hierarchy', 'chronology-and-presentation-order', 'dialogue-intent', 'consumer-bindings'],
    limits: ['Selected authored text only; no game effects, runtime checkpoint, or new approval is inferred.'],
  } });
}
