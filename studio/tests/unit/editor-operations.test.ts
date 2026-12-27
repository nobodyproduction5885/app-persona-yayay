// @vitest-environment node
import { expect, test } from 'vitest';
import { createCharacterDraft, initialStudioDraft } from '../../src/domain/authoring';
import type { StudioDraft } from '../../src/domain/authoring';
import {
  compositionToDraft,
  cueIsReferenced,
  importedWorkspaceAsDraft,
  nextCharacterIdentity,
  nextCueIdentity,
  renameCue,
  reviseCharacter,
  reviseComposition,
  reviseCue,
  revisePortrayal,
  roleIsReferenced,
} from '../../src/domain/editor-operations';

function approvedWorkspace(): StudioDraft {
  return {
    ...initialStudioDraft,
    composition: { ...initialStudioDraft.composition, status: 'approved' },
    characters: initialStudioDraft.characters.map((character) =>
      ({ ...character, status: 'approved' as const }),
    ),
  };
}

test('imported IDs cannot collide with newly allocated cast or cues', () => {
  const base = initialStudioDraft;
  const extra = { ...createCharacterDraft(2), id: 'character-4' };
  const draft: StudioDraft = {
    ...base,
    characters: [...base.characters, extra],
    cues: [...base.cues, { ...base.cues[0]!, id: 'cue-3' }],
  };

  const cast = nextCharacterIdentity(draft, 3);
  expect(cast.character.roleId).toBe('role-5');
  expect(cast.character.id).toBe('character-5');
  expect(cast.nextOrdinal).toBe(6);

  const cue = nextCueIdentity(draft, 3);
  expect(cue.id).toBe('cue-4');
  expect(cue.nextOrdinal).toBe(5);
});

test('renaming cue identity preserves every authored target reference', () => {
  const base = initialStudioDraft;
  const first = base.cues[0]!;
  const draft: StudioDraft = {
    ...base,
    cues: [
      {
        ...first,
        branch: {
          prompt: 'Continue?',
          options: [
            { id: 'continue', label: 'Continue', target: 'line-2' },
            { id: 'stop', label: 'Stop', target: null },
          ],
        },
      },
      base.cues[1]!,
    ],
  };
  expect(cueIsReferenced(draft, 1)).toBe(true);
  const renamed = renameCue(draft, 1, 'second-line');
  expect(renamed.cues[1]?.id).toBe('second-line');
  expect(renamed.cues[0]?.branch?.options[0].target).toBe('second-line');
  expect(renamed.composition.status).toBe('draft');
  expect(draft.cues[1]?.id).toBe('line-2');
  expect(cueIsReferenced(renamed, 1)).toBe(true);
});

test('referenced speakers and recipients must be deliberately reassigned before cast deletion', () => {
  expect(roleIsReferenced(initialStudioDraft, 'role-a')).toBe(true);
  expect(roleIsReferenced(initialStudioDraft, 'role-b')).toBe(true);
  expect(roleIsReferenced(initialStudioDraft, 'role-unbound')).toBe(false);
});

test('source edits invalidate their approvals and dependent composition approval', () => {
  const approved = approvedWorkspace();
  const changedCharacter = reviseCharacter(approved, 0, { name: 'New name' });
  expect(changedCharacter.characters[0]?.status).toBe('draft');
  expect(changedCharacter.characters[1]?.status).toBe('approved');
  expect(changedCharacter.composition.status).toBe('draft');

  const changedCue = reviseCue(approved, 0, { text: 'New line' });
  expect(changedCue.composition.status).toBe('draft');

  const changedComposition = reviseComposition(approved, { title: 'New work' });
  expect(changedComposition.composition.status).toBe('draft');
  const approvedComposition = reviseComposition(changedComposition, { status: 'approved' });
  expect(approvedComposition.composition.status).toBe('approved');

  const direct = compositionToDraft(approved);
  expect(direct.composition.status).toBe('draft');
});

test('changing a base revision invalidates its linked portrayal approval', () => {
  const approved = approvedWorkspace();
  const first = approved.characters[0]!;
  const portrayal = {
    id: 'first-portrayal',
    revision: 'r1',
    status: 'approved' as const,
    name: 'Stage first',
    summary: 'A deliberate adaptation.',
    background: '',
    speechStyle: 'Slow.',
    departures: [{ field: 'behavior.speech.style', rationale: 'Performance interpretation.' }],
  };
  const adapted: StudioDraft = {
    ...approved,
    characters: [{ ...first, castKind: 'portrayal', portrayal }, ...approved.characters.slice(1)],
  };

  const sourceEdit = reviseCharacter(adapted, 0, { summary: 'Rewritten base meaning' });
  expect(sourceEdit.characters[0]?.status).toBe('draft');
  expect(sourceEdit.characters[0]?.portrayal?.status).toBe('draft');
  expect(sourceEdit.composition.status).toBe('draft');

  const portrayalEdit = revisePortrayal(adapted, 0, { name: 'Different portrayal' });
  expect(portrayalEdit.characters[0]?.status).toBe('approved');
  expect(portrayalEdit.characters[0]?.portrayal?.status).toBe('draft');
  expect(portrayalEdit.composition.status).toBe('draft');
});

test('importing preserves authored content but does not silently carry approval authority', () => {
  const approved = approvedWorkspace();
  const draft = importedWorkspaceAsDraft(approved);
  expect(draft.composition.status).toBe('draft');
  expect(draft.characters.every((character) => character.status === 'draft')).toBe(true);
  expect(draft.characters.map((character) => character.id)).toEqual(
    approved.characters.map((character) => character.id),
  );
  expect(approved.composition.status).toBe('approved');
});
