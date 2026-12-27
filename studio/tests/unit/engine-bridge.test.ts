// @vitest-environment node
import { initialStudioDraft, validateStudioDraft } from '../../src/domain/authoring';
import { expect, test } from 'vitest';
import {
  previewApprovedComposition,
  probeEngineBridge,
  validateCharacterDraft,
  validateCompositionDraft,
} from '../../src/domain/engine-bridge';

test('browser bridge reaches the real character and composition engine', async () => {
  const result = await probeEngineBridge();
  expect(result.ok).toBe(true);
  if (!result.ok) return;
  expect(result.characterDigest).toMatch(/^[a-f0-9]{64}$/);
  expect(result.compositionDigest).toMatch(/^[a-f0-9]{64}$/);
  expect(result.characterDigest).not.toBe(result.compositionDigest);
});

test('browser bridge reports engine validation failures without duplicating rules', async () => {
  const character = await validateCharacterDraft(JSON.stringify({ schema: 'not-yayay' }));
  expect(character).toEqual({ ok: false, code: 'INVALID_ENUM' });

  const composition = await validateCompositionDraft(JSON.stringify({ schema: 'not-yayay' }));
  expect(composition).toEqual({ ok: false, code: 'INVALID_ENUM' });
});


test('optional capability warnings are surfaced and never auto-acknowledged', async () => {
  const base = structuredClone(initialStudioDraft);
  const approved = {
    ...base,
    composition: { ...base.composition, status: 'approved' as const },
    characters: base.characters.map((character) => ({
      ...character, status: 'approved' as const,
    })),
  };
  const validated = await validateStudioDraft(approved);
  expect(validated.ok).toBe(true);
  expect(validated.compositionSource).not.toBeNull();

  const composition = JSON.parse(validated.compositionSource!) as {
    capabilities: { optional: string[] };
  };
  composition.capabilities.optional = ['consumer.captioning/1'];
  const source = JSON.stringify(composition);

  const unreviewed = await previewApprovedComposition(validated.castSources, source);
  expect(unreviewed).toEqual({
    ok: false,
    code: 'WARNINGS_REQUIRE_ACKNOWLEDGMENT',
    warnings: ['UNSUPPORTED_OPTIONAL:consumer.captioning/1'],
  });

  const reviewed = await previewApprovedComposition(
    validated.castSources,
    source,
    [],
    ['UNSUPPORTED_OPTIONAL:consumer.captioning/1'],
  );
  expect(reviewed.ok).toBe(true);
  if (!reviewed.ok) return;
  expect(reviewed.performance.warnings).toEqual(['UNSUPPORTED_OPTIONAL:consumer.captioning/1']);

  const unsupportedAcknowledgment = await previewApprovedComposition(
    validated.castSources,
    source,
    [],
    ['UNSUPPORTED_OPTIONAL:another.capability/1'],
  );
  expect(unsupportedAcknowledgment).toEqual({ ok: false, code: 'WARNINGS_REQUIRE_ACKNOWLEDGMENT', warnings: ['UNSUPPORTED_OPTIONAL:consumer.captioning/1'] });
});
