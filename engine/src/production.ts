import type { PreparedBundle } from './bundle.js';
import { SceneSession } from './runtime.js';
import { freeze, requireThat } from './validation.js';

/** A bounded authored path, NOT an ai-video project, synthesized speech, or a render receipt. */
export function compileProduction(bundle: PreparedBundle, selectedChoices: readonly string[]) {
  requireThat(Array.isArray(selectedChoices) && selectedChoices.length > 0 && selectedChoices.length <= 256,
    'INVALID_PATH_LENGTH');
  // Production has no external-effect authority. Required game extensions must fail here.
  const session = new SceneSession(bundle);
  const lines = [];
  for (const [index, choiceId] of selectedChoices.entries()) {
    const current = session.current(); requireThat(current, 'EXCESS_PATH_CHOICES');
    const character = bundle.data.characters.find(x => x.id === current.speaker)!;
    const command = { id: `production.${index}`, choiceId, expectedSequence: session.state().sequence };
    session.propose(command);
    lines.push({ id: `line.${index}`, beatId: current.id, speaker: { id: character.id, revision: character.revision },
      spokenText: current.text, direction: current.direction, voiceProfileRef: null, assetBindingRef: null });
    // Author selection inside a pure compiler is not a claim that a game host acted.
    session.acknowledge(command, { id: `author-path.${index}`, accepted: true });
  }
  requireThat(session.current() === null, 'INCOMPLETE_PATH');
  return freeze({ schema: 'yayay.production-request/0.1', status: 'candidate', requiresConsumerReview: true,
    source: { id: bundle.data.id, revision: bundle.data.revision, digest: bundle.digest },
    storyId: bundle.data.story.id, sceneId: bundle.data.scene.id, arcIds: [...bundle.data.scene.arcIds],
    lines, selectedChoices: [...selectedChoices], warnings: [...session.warnings],
    unresolved: ['visual-bindings', 'voice-or-silent-selection', 'timing'], finalNarrativeState: session.state() });
}
