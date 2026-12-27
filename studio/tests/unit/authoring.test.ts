// @vitest-environment node
import { expect, test } from 'vitest';
import {
  compareStudioDrafts,
  createCharacterDraft,
  createNextDraftRevision,
  createPortrayalDraft,
  exportStudioWorkspace,
  importStudioWorkspace,
  initialStudioDraft,
  prepareCandidateReleaseBundle,
  previewStudioDraft,
  validateStudioDraft,
} from '../../src/domain/authoring';
import type { CueDraft, StudioDraft } from '../../src/domain/authoring';

function approvedDraft(): StudioDraft {
  const draft = structuredClone(initialStudioDraft);
  return {
    ...draft,
    characters: draft.characters.map((character) => ({ ...character, status: 'approved' as const })),
    composition: { ...draft.composition, status: 'approved' },
  };
}

test('initial two-role sample validates through the real engine', async () => {
  const result = await validateStudioDraft(initialStudioDraft);
  expect(result.ok).toBe(true);
  expect(result.characterResults.every((item) => item.ok)).toBe(true);
  expect(result.compositionResult?.ok).toBe(true);
});

test('invalid authoring identifiers fail through engine validation', async () => {
  const draft = structuredClone(initialStudioDraft);
  const edited: StudioDraft = {
    ...draft,
    characters: [
      { ...draft.characters[0], id: 'bad id with spaces' },
      draft.characters[1],
    ],
  };
  const result = await validateStudioDraft(edited);
  expect(result.ok).toBe(false);
  expect(result.characterResults[0]).toEqual({ ok: false, code: 'INVALID_FORMAT' });
});

test('revision comparison uses the engine JSON diff helper', () => {
  const edited = structuredClone(initialStudioDraft);
  const revised: StudioDraft = {
    ...edited,
    characters: [
      { ...edited.characters[0], name: 'A revised name' },
      edited.characters[1],
    ],
  };
  const withEditedCue: StudioDraft = {
    ...revised,
    cues: revised.cues.map((cue, index) =>
      index === 1 ? { ...cue, text: 'Revised dialogue.' } : cue,
    ),
  };
  const changes = compareStudioDrafts(initialStudioDraft, withEditedCue);
  expect(changes.map((change) => change.path)).toEqual(
    expect.arrayContaining(['$.characters.0.name', '$.cues.1.text']),
  );
});

test('explicitly approved linear material produces real engine previews', async () => {
  const result = await previewStudioDraft(approvedDraft());
  expect(result.ok).toBe(true);
  if (!result.ok) return;
  expect(result.manuscript).toContain('Character A: We should decide what happens next.');
  expect(result.screenplay).toContain('CHARACTER A');
  expect(result.performance.readyForSynthesis).toBe(false);
  expect(result.performance.segments).toHaveLength(2);
});

test('authored branch selection changes the selected manuscript path', async () => {
  const base = approvedDraft();
  const first = base.cues[0]!;
  const branched: StudioDraft = {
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

  const continued = await previewStudioDraft(branched, [{ cueId: 'line-1', optionId: 'continue' }]);
  const stopped = await previewStudioDraft(branched, [{ cueId: 'line-1', optionId: 'stop' }]);

  expect(continued.ok).toBe(true);
  expect(stopped.ok).toBe(true);
  if (!continued.ok || !stopped.ok) return;
  expect(continued.manuscript).toContain('Character B: Then let us make it deliberate.');
  expect(stopped.manuscript).not.toContain('Character B: Then let us make it deliberate.');
});


test('workspace export/import round trips only after real Engine validation', async () => {
  const edited = structuredClone(initialStudioDraft);
  const source = exportStudioWorkspace({
    ...edited,
    characters: [
      { ...edited.characters[0], name: 'Portable Mara' },
      edited.characters[1],
    ],
  });

  expect(source).toContain('"schema": "yayay.studio-workspace/0.3"');
  const imported = await importStudioWorkspace(source);
  expect(imported.ok).toBe(true);
  if (!imported.ok) return;
  expect(imported.draft.characters[0].name).toBe('Portable Mara');

  const bad = JSON.parse(source) as { draft: StudioDraft };
  bad.draft = {
    ...bad.draft,
    characters: [
      { ...bad.draft.characters[0], id: 'invalid id' },
      bad.draft.characters[1],
    ],
  };
  await expect(importStudioWorkspace(JSON.stringify(bad))).resolves.toEqual({
    ok: false,
    code: 'WORKSPACE_ENGINE_REJECTED',
  });
});

test('new revisions increment simple rN ids and return approved source to draft', () => {
  const approved = approvedDraft();
  const next = createNextDraftRevision(approved);
  expect(next.composition.revision).toBe('r2');
  expect(next.characters[0].revision).toBe('r2');
  expect(next.characters[1].revision).toBe('r2');
  expect(next.composition.status).toBe('draft');
  expect(next.characters.every((character) => character.status === 'draft')).toBe(true);
  expect(next.cues).toEqual(approved.cues);
});


test('character motivations and dialogue recipients reach Engine-bound source', async () => {
  const draft = structuredClone(initialStudioDraft);
  const enriched: StudioDraft = {
    ...draft,
    characters: [
      {
        ...draft.characters[0],
        values: ['mercy'],
        priorities: ['protect the witness'],
        wants: ['reconciliation'],
        fears: ['repeating the past'],
        obligations: ['keep the promise'],
        loyalties: ['Character B'],
        speechDirectives: ['Answer directly before qualifying.'],
        constraints: ['Do not claim knowledge not yet learned.'],
        knowledgeRefs: ['bridge-fault'],
        relationshipRefs: ['tavi-trust'],
      },
      draft.characters[1],
    ],
    cues: [
      {
        ...draft.cues[0]!,
        recipientRoles: ['role-b'],
      },
      draft.cues[1]!,
    ],
  };

  const result = await validateStudioDraft(enriched);
  expect(result.ok).toBe(true);
  expect(result.characterSources[0]).toContain('"mercy"');
  expect(result.characterSources[0]).toContain('"keep the promise"');
  expect(result.characterSources[0]).toContain('"Answer directly before qualifying."');
  expect(result.characterSources[0]).toContain('"bridge-fault"');
  expect(result.characterSources[0]).toContain('"tavi-trust"');
  expect(result.compositionSource).toContain('"recipients"');
  expect(result.compositionSource).toContain('"role-b"');
});


test('one-character narration validates without fake ensemble requirements', async () => {
  const base = structuredClone(initialStudioDraft);
  const monologue: StudioDraft = {
    ...base,
    characters: [base.characters[0]!],
    cues: [
      {
        ...base.cues[0]!,
        kind: 'narration',
        speakerRole: base.characters[0]!.roleId,
        recipientRoles: [],
        text: 'One voice can carry the whole piece.',
      },
    ],
  };

  const result = await validateStudioDraft(monologue);
  expect(result.ok).toBe(true);
  expect(result.characterResults).toHaveLength(1);
});

test('ensemble cast validates with a third role and multi-recipient dialogue', async () => {
  const base = structuredClone(initialStudioDraft);
  const third = {
    ...createCharacterDraft(2),
    roleId: 'role-c',
    id: 'character-c',
    name: 'Character C',
  };
  const ensemble: StudioDraft = {
    ...base,
    characters: [...base.characters, third],
    cues: [
      {
        ...base.cues[0]!,
        recipientRoles: ['role-b', 'role-c'],
      },
      {
        ...base.cues[1]!,
        speakerRole: 'role-c',
        recipientRoles: ['role-a', 'role-b'],
        text: 'I am part of this conversation too.',
      },
    ],
  };

  const result = await validateStudioDraft(ensemble);
  expect(result.ok).toBe(true);
  expect(result.characterResults).toHaveLength(3);
  expect(result.compositionSource).toContain('"role-c"');
  expect(result.compositionSource).toContain('"recipients"');
});

test('legacy 0.2 ensemble workspace imports with character cast defaults', async () => {
  const base = structuredClone(initialStudioDraft);
  const legacy = {
    schema: 'yayay.studio-workspace/0.2',
    draft: {
      ...base,
      characters: base.characters.map(({ castKind: _castKind, portrayal: _portrayal, ...character }) => character),
    },
  };

  const imported = await importStudioWorkspace(JSON.stringify(legacy));
  expect(imported.ok).toBe(true);
  if (!imported.ok) return;
  expect(imported.migratedFrom).toBe('yayay.studio-workspace/0.2');
  expect(imported.draft.characters.every((character) => character.castKind === 'character')).toBe(true);
  expect(imported.draft.characters.every((character) => character.portrayal === null)).toBe(true);
});

test('legacy 0.1 workspace imports through an explicit migration to ensemble shape', async () => {
  const base = structuredClone(initialStudioDraft);
  const legacy = {
    schema: 'yayay.studio-workspace/0.1',
    draft: {
      ...base,
      characters: base.characters.map(({ roleId: _roleId, castKind: _castKind, portrayal: _portrayal, ...character }) => character),
      cues: base.cues.map(({ recipientRoles, ...cue }, index) => ({
        ...cue,
        recipientRole: recipientRoles[0] ?? null,
        ...(index === 0 ? {} : {}),
      })),
    },
  };

  const imported = await importStudioWorkspace(JSON.stringify(legacy));
  expect(imported.ok).toBe(true);
  if (!imported.ok) return;
  expect(imported.migratedFrom).toBe('yayay.studio-workspace/0.1');
  expect(imported.draft.characters.map((character) => character.roleId)).toEqual(['role-a', 'role-b']);
  expect(imported.draft.cues[0]?.recipientRoles).toEqual(['role-b']);
});


test('portrayal stays separate from base identity and drives selected cast preview', async () => {
  const base = approvedDraft();
  const first = base.characters[0]!;
  const portrayal = {
    ...createPortrayalDraft(first),
    status: 'approved' as const,
    name: 'Character A — Stage Portrayal',
    summary: 'A deliberate adaptation for the staged version.',
    speechStyle: 'More formal than the base voice.',
    departures: [
      { field: 'behavior.speech.style', rationale: 'The staged production needs a more formal delivery.' },
    ],
  };
  const adapted: StudioDraft = {
    ...base,
    characters: [
      {
        ...first,
        castKind: 'portrayal',
        portrayal,
      },
      ...base.characters.slice(1),
    ],
  };

  const validation = await validateStudioDraft(adapted);
  expect(validation.ok).toBe(true);
  expect(validation.characterResults[0]?.ok).toBe(true);
  expect(validation.portrayalResults[0]?.ok).toBe(true);
  expect(validation.compositionSource).toContain('"kind": "portrayal"');
  expect(validation.characterSources[0]).toContain('"name": "Character A"');
  expect(validation.portrayalSources[0]).toContain('"Character A — Stage Portrayal"');

  const preview = await previewStudioDraft(adapted);
  expect(preview.ok).toBe(true);
  if (!preview.ok) return;
  expect(preview.manuscript).toContain('Character A — Stage Portrayal: We should decide what happens next.');
  expect(preview.manuscript).not.toContain('Character A: We should decide what happens next.');
});

test('next revision resets portrayal approval independently with the base character', () => {
  const base = approvedDraft();
  const first = base.characters[0]!;
  const withPortrayal: StudioDraft = {
    ...base,
    characters: [
      {
        ...first,
        castKind: 'portrayal',
        portrayal: {
          ...createPortrayalDraft(first),
          status: 'approved',
        },
      },
      ...base.characters.slice(1),
    ],
  };

  const next = createNextDraftRevision(withPortrayal);
  expect(next.characters[0]?.status).toBe('draft');
  expect(next.characters[0]?.portrayal?.status).toBe('draft');
  expect(next.characters[0]?.portrayal?.revision).toBe('r2');
});


test('invalid attached portrayal blocks the workspace even when base character is selected', async () => {
  const base = structuredClone(initialStudioDraft);
  const first = base.characters[0]!;
  const invalidPortrayal = {
    ...createPortrayalDraft(first),
    id: 'invalid portrayal id',
  };
  const draft: StudioDraft = {
    ...base,
    characters: [
      {
        ...first,
        castKind: 'character',
        portrayal: invalidPortrayal,
      },
      ...base.characters.slice(1),
    ],
  };

  const result = await validateStudioDraft(draft);
  expect(result.ok).toBe(false);
  expect(result.characterResults[0]?.ok).toBe(true);
  expect(result.portrayalResults[0]).toEqual({ ok: false, code: 'INVALID_FORMAT' });
});

test('candidate release bundle pins approved character and portrayal digests without approving releases', async () => {
  const base = approvedDraft();
  const first = base.characters[0]!;
  const draft: StudioDraft = {
    ...base,
    characters: [
      {
        ...first,
        castKind: 'portrayal',
        portrayal: {
          ...createPortrayalDraft(first),
          status: 'approved',
          name: 'Release Portrayal',
        },
      },
      ...base.characters.slice(1),
    ],
  };

  const result = await prepareCandidateReleaseBundle(draft);
  expect(result.ok).toBe(true);
  if (!result.ok) return;
  expect(result.count).toBe(3);
  expect(result.source).toContain('"schema": "yayay.studio-release-bundle/0.1"');
  expect(result.source.match(/"status": "candidate"/g)).toHaveLength(4);
  expect(result.source).toContain('"kind": "character"');
  expect(result.source).toContain('"kind": "portrayal"');
  expect(result.source).not.toContain('"status": "approved"');
});

test('candidate release preparation refuses a workspace with no approved artifacts', async () => {
  await expect(prepareCandidateReleaseBundle(initialStudioDraft)).resolves.toEqual({
    ok: false,
    code: 'NO_APPROVED_ARTIFACTS',
  });
});


test('one approved character revision may fill multiple cast roles without duplicate releases', async () => {
  const base = approvedDraft();
  const original = base.characters[0]!;
  const shared: StudioDraft = {
    ...base,
    characters: [
      original,
      { ...original, roleId: 'role-b' },
    ],
  };

  const validation = await validateStudioDraft(shared);
  expect(validation.ok).toBe(true);
  expect(validation.characterResults).toHaveLength(2);
  expect(validation.characterResults[0]).toEqual(validation.characterResults[1]);

  const preview = await previewStudioDraft(shared);
  expect(preview.ok).toBe(true);
  if (!preview.ok) return;
  expect(preview.manuscript).toContain('Character A: We should decide what happens next.');
  expect(preview.manuscript).toContain('Character A: Then let us make it deliberate.');

  const releases = await prepareCandidateReleaseBundle(shared);
  expect(releases.ok).toBe(true);
  if (!releases.ok) return;
  expect(releases.count).toBe(1);
  expect((JSON.parse(releases.source) as { releases: unknown[] }).releases).toHaveLength(1);
});


test('workspace import refuses unknown or missing fields rather than silently losing authored data', async () => {
  const original = JSON.parse(exportStudioWorkspace(initialStudioDraft)) as {
    draft: {
      composition: Record<string, unknown>;
      characters: Array<Record<string, unknown>>;
      cues: Array<Record<string, unknown>>;
    };
  };
  const checkInvalid = async (mutate: (source: typeof original) => void) => {
    const clone = structuredClone(original);
    mutate(clone);
    await expect(importStudioWorkspace(JSON.stringify(clone))).resolves.toEqual({
      ok: false,
      code: 'WORKSPACE_INVALID_SHAPE',
    });
  };

  await checkInvalid((source) => { source.draft.composition.unrecognized = 'Must not be discarded'; });
  await checkInvalid((source) => { source.draft.characters[0]!.newField = 'Must not be discarded'; });
  await checkInvalid((source) => { delete source.draft.characters[0]!.knowledgeRefs; });
  await checkInvalid((source) => { source.draft.cues[0]!.recipientRole = 'role-b'; });
  await checkInvalid((source) => { delete source.draft.cues[0]!.recipientRoles; });
  await checkInvalid((source) => { source.draft.cues[0]!.unknown = 'Must not be discarded'; });
});

test('workspace import refuses unsupported portrayal and branch metadata', async () => {
  const base = structuredClone(initialStudioDraft);
  const withPortrayal: StudioDraft = {
    ...base,
    characters: [
      {
        ...base.characters[0]!,
        castKind: 'portrayal',
        portrayal: createPortrayalDraft(base.characters[0]!),
      },
      ...base.characters.slice(1),
    ],
    cues: [
      {
        ...base.cues[0]!,
        branch: {
          prompt: 'Continue?',
          options: [
            { id: 'yes', label: 'Yes', target: 'line-2' },
            { id: 'no', label: 'No', target: null },
          ],
        },
      },
      ...base.cues.slice(1),
    ],
  };
  const serialized = JSON.parse(exportStudioWorkspace(withPortrayal)) as {
    draft: { characters: Array<{ portrayal: Record<string, unknown> | null }>; cues: Array<{ branch: Record<string, unknown> | null }> }
  };

  const portrayalExtra = structuredClone(serialized);
  portrayalExtra.draft.characters[0]!.portrayal!.unrecognized = 'Discard risk';
  await expect(importStudioWorkspace(JSON.stringify(portrayalExtra))).resolves.toEqual({
    ok: false,
    code: 'WORKSPACE_INVALID_SHAPE',
  });

  const branchExtra = structuredClone(serialized);
  branchExtra.draft.cues[0]!.branch!.unrecognized = 'Discard risk';
  await expect(importStudioWorkspace(JSON.stringify(branchExtra))).resolves.toEqual({
    ok: false,
    code: 'WORKSPACE_INVALID_SHAPE',
  });
});


test('workspace import rejects duplicate JSON keys without applying last-wins data', async () => {
  const source = exportStudioWorkspace(initialStudioDraft);
  const original = '"schema": "yayay.studio-workspace/0.3"';
  const ambiguous = source.replace(
    original,
    '"schema": "yayay.studio-workspace/0.3", "schema": "yayay.studio-workspace/0.3"',
  );
  expect(ambiguous).not.toBe(source);
  await expect(importStudioWorkspace(ambiguous)).resolves.toEqual({
    ok: false,
    code: 'WORKSPACE_INVALID_JSON',
  });
});

test('workspace import preserves two authored branches without lossy flow conversion', async () => {
  const base = structuredClone(initialStudioDraft);
  const twoBranches: StudioDraft = {
    ...base,
    cues: base.cues.map((cue, index): CueDraft => ({
      ...cue,
      branch: {
        prompt: 'Select the authored path',
        options: [
          { id: `${cue.id}-continue`, label: 'Continue', target: index === 0 ? base.cues[1]!.id : null },
          { id: `${cue.id}-end`, label: 'End', target: null },
        ],
      },
    })),
  };
  const source = exportStudioWorkspace(twoBranches);
  const imported = await importStudioWorkspace(source);
  expect(imported.ok).toBe(true);
  if (!imported.ok) return;
  expect(imported.migratedFrom).toBeNull();
  expect(imported.draft.cues.filter((cue) => cue.branch !== null)).toHaveLength(2);
  expect(JSON.parse(exportStudioWorkspace(imported.draft))).toEqual(JSON.parse(source));

  // Engine owns validation: missing authored targets are never silently repaired.
  const invalid: StudioDraft = {
    ...twoBranches,
    cues: [{ ...twoBranches.cues[0]!, branch: {
      ...twoBranches.cues[0]!.branch!,
      options: [
        { ...twoBranches.cues[0]!.branch!.options[0], target: 'missing-cue' },
        twoBranches.cues[0]!.branch!.options[1],
      ],
    } }, twoBranches.cues[1]!],
  };
  const invalidSource = exportStudioWorkspace(invalid);
  await expect(importStudioWorkspace(invalidSource)).resolves.toEqual({
    ok: false, code: 'WORKSPACE_ENGINE_REJECTED',
  });
  expect(JSON.parse(invalidSource).draft.cues[0].branch.options[0].target).toBe('missing-cue');
});
