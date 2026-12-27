import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import * as authoring from '../../src/domain/authoring';
import App from '../../src/App';

test('edits characters and reports engine-backed revision changes', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  const name = screen.getByLabelText('Character A name');
  fireEvent.change(name, { target: { value: 'Mara' } });

  await waitFor(() => {
    expect(screen.getByText(/changed field/)).toBeVisible();
  });
  expect(screen.getAllByRole('option', { name: 'Mara' })).toHaveLength(2);
});

test('approved workspace produces manuscript and performance previews', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  fireEvent.change(screen.getByLabelText('Character A status'), {
    target: { value: 'approved' },
  });
  fireEvent.change(screen.getByLabelText('Character B status'), {
    target: { value: 'approved' },
  });
  fireEvent.change(screen.getByLabelText('Composition status'), {
    target: { value: 'approved' },
  });

  await screen.findByText('Approved for preview.');

  fireEvent.click(screen.getByRole('button', { name: 'Manuscript' }));
  const manuscript = await screen.findByLabelText('manuscript preview');
  expect(manuscript).toHaveTextContent('Character A: We should decide what happens next.');

  fireEvent.click(screen.getByRole('button', { name: 'Performance' }));
  const performance = await screen.findByLabelText('performance preview');
  expect(performance).toHaveTextContent('readyForSynthesis: false');
  expect(performance).toHaveTextContent('Character A: We should decide what happens next.');
});


test('approval readiness waits for current Engine validation instead of status flags', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  const actualValidate = authoring.validateStudioDraft;
  type ValidationResult = Awaited<ReturnType<typeof authoring.validateStudioDraft>>;
  const pending: Array<{
    draft: Parameters<typeof authoring.validateStudioDraft>[0];
    resolve: (result: ValidationResult) => void;
  }> = [];
  const validationSpy = vi.spyOn(authoring, 'validateStudioDraft').mockImplementation(
    (source) => new Promise<ValidationResult>((resolve) => { pending.push({ draft: source, resolve }); }),
  );
  try {
    fireEvent.change(screen.getByLabelText('Character A status'), { target: { value: 'approved' } });
    fireEvent.change(screen.getByLabelText('Character B status'), { target: { value: 'approved' } });
    fireEvent.change(screen.getByLabelText('Composition status'), { target: { value: 'approved' } });

    expect(screen.getByText('Approved selections; checking Engine validation…')).toBeVisible();
    expect(screen.queryByText('Approved for preview.')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Manuscript' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Prepare candidate releases' })).toBeDisabled();

    const latest = pending.at(-1);
    expect(latest).toBeDefined();
    const validated = await actualValidate(latest!.draft);
    expect(validated.ok).toBe(true);
    await act(async () => { latest!.resolve(validated); });

    await screen.findByText('Approved for preview.');
    expect(screen.getByRole('button', { name: 'Manuscript' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Prepare candidate releases' })).toBeEnabled();

    // Earlier drafts may finish after the current draft; they must not revoke readiness.
    const stale = pending.slice(0, -1);
    const staleResults = await Promise.all(stale.map((entry) => actualValidate(entry.draft)));
    await act(async () => {
      stale.forEach((entry, index) => entry.resolve(staleResults[index]!));
    });
    expect(screen.getByText('Approved for preview.')).toBeVisible();
  } finally {
    validationSpy.mockRestore();
  }
});

test('exports and reimports the visible workspace, then starts a draft revision', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  fireEvent.change(screen.getByLabelText('Character A name'), {
    target: { value: 'Portable Mara' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Export workspace JSON' }));

  const workspace = screen.getByLabelText('Workspace JSON') as HTMLTextAreaElement;
  expect(workspace.value).toContain('"schema": "yayay.studio-workspace/0.3"');
  expect(workspace.value).toContain('Portable Mara');

  fireEvent.change(screen.getByLabelText('Character A name'), {
    target: { value: 'Temporary edit' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Import pasted JSON' }));
  await screen.findByText('Workspace imported and revalidated; approvals were reset to Draft for review.');
  expect(screen.getByLabelText('Character A name')).toHaveValue('Portable Mara');

  fireEvent.change(screen.getByLabelText('Character A status'), {
    target: { value: 'approved' },
  });
  fireEvent.change(screen.getByLabelText('Character B status'), {
    target: { value: 'approved' },
  });
  fireEvent.change(screen.getByLabelText('Composition status'), {
    target: { value: 'approved' },
  });
  await screen.findByText('Approved for preview.');

  fireEvent.click(screen.getByRole('button', { name: 'Start next revision' }));
  expect(screen.getByLabelText('Composition status')).toHaveValue('draft');
  expect(screen.getByLabelText('Character A status')).toHaveValue('draft');
  expect(screen.getByLabelText('Character B status')).toHaveValue('draft');
  expect(screen.getByText('Created the next draft revision; approval was intentionally reset.')).toBeVisible();
});


test('adds and removes an ensemble character while repairing cue role references', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  fireEvent.click(screen.getByRole('button', { name: '+ Add character' }));
  const name = screen.getByLabelText('Character 3 name');
  fireEvent.change(name, { target: { value: 'Cora' } });

  await screen.findByText('Engine validation ready');
  expect(screen.getAllByRole('option', { name: 'Cora' }).length).toBeGreaterThan(0);

  const recipient = screen.getByLabelText('Cue 1 recipient Cora');
  fireEvent.click(recipient);
  expect(recipient).toBeChecked();

  const characterCards = screen.getAllByText(/Cast role/);
  expect(characterCards.length).toBeGreaterThanOrEqual(3);

  const removeButtons = screen.getAllByRole('button', { name: 'Remove' });
  expect(removeButtons[2]).toBeDisabled();
  fireEvent.click(recipient);
  expect(removeButtons[2]).toBeEnabled();
  fireEvent.click(removeButtons[2]!);

  await screen.findByText('Engine validation ready');
  expect(screen.queryByLabelText('Cue 1 recipient Cora')).not.toBeInTheDocument();
});


test('switches a role to an explicit portrayal without mutating base identity', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  fireEvent.change(screen.getByLabelText('Character A cast kind'), {
    target: { value: 'portrayal' },
  });
  expect(screen.getByLabelText('Character A portrayal name')).toBeVisible();

  fireEvent.change(screen.getByLabelText('Character A portrayal name'), {
    target: { value: 'Stage Mara' },
  });
  fireEvent.click(screen.getByRole('button', { name: '+ Add departure' }));
  fireEvent.change(screen.getByLabelText('Character A departure 1 field'), {
    target: { value: 'behavior.speech.style' },
  });
  fireEvent.change(screen.getByLabelText('Character A departure 1 rationale'), {
    target: { value: 'Staged delivery is intentionally more formal.' },
  });

  fireEvent.change(screen.getByLabelText('Character A status'), {
    target: { value: 'approved' },
  });
  fireEvent.change(screen.getByLabelText('Character A portrayal status'), {
    target: { value: 'approved' },
  });
  fireEvent.change(screen.getByLabelText('Character B status'), {
    target: { value: 'approved' },
  });
  fireEvent.change(screen.getByLabelText('Composition status'), {
    target: { value: 'approved' },
  });

  await screen.findByText('Approved for preview.');
  fireEvent.click(screen.getByRole('button', { name: 'Manuscript' }));
  const preview = await screen.findByLabelText('manuscript preview');
  expect(preview).toHaveTextContent('Stage Mara: We should decide what happens next.');
  expect(screen.getByLabelText('Character A name')).toHaveValue('Character A');
});


test('prepares candidate releases visibly without approving or publishing them', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  fireEvent.change(screen.getByLabelText('Character A status'), {
    target: { value: 'approved' },
  });
  fireEvent.change(screen.getByLabelText('Character B status'), {
    target: { value: 'approved' },
  });
  fireEvent.change(screen.getByLabelText('Composition status'), {
    target: { value: 'approved' },
  });

  await waitFor(() => expect(screen.getByRole('button', { name: 'Prepare candidate releases' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Prepare candidate releases' }));
  await screen.findByText(/Prepared 2 Engine-validated candidate releases/);

  const bundle = screen.getByLabelText('Candidate release bundle') as HTMLTextAreaElement;
  expect(bundle.value).toContain('"schema": "yayay.studio-release-bundle/0.1"');
  expect(bundle.value).toContain('"status": "candidate"');
  expect(bundle.value).not.toContain('"status": "approved"');
});


test('multiline character lists retain typed line breaks until committed', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  fireEvent.click(screen.getAllByText('Motivation & voice')[0]!);
  const values = screen.getByLabelText('Character A values');
  fireEvent.change(values, { target: { value: 'mercy\nhope' } });
  expect(values).toHaveValue('mercy\nhope');
  fireEvent.blur(values);

  await screen.findByText('Engine validation ready');
  fireEvent.click(screen.getByRole('button', { name: 'Export workspace JSON' }));
  const workspace = screen.getByLabelText('Workspace JSON') as HTMLTextAreaElement;
  expect(workspace.value).toContain('"mercy"');
  expect(workspace.value).toContain('"hope"');
});

test('authoring after approval returns edited artifacts and dependent composition to draft', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  fireEvent.change(screen.getByLabelText('Character A status'), { target: { value: 'approved' } });
  fireEvent.change(screen.getByLabelText('Character B status'), { target: { value: 'approved' } });
  fireEvent.change(screen.getByLabelText('Composition status'), { target: { value: 'approved' } });
  await screen.findByText('Approved for preview.');

  fireEvent.change(screen.getByLabelText('Character A name'), { target: { value: 'Revised speaker' } });
  expect(screen.getByLabelText('Character A status')).toHaveValue('draft');
  expect(screen.getByLabelText('Composition status')).toHaveValue('draft');
  expect(screen.getByRole('button', { name: 'Manuscript' })).toBeDisabled();
});


test('a referenced cue cannot be removed until the authored branch is retargeted', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  fireEvent.click(screen.getAllByRole('button', { name: '+ Add authored branch' })[0]!);
  await screen.findByText('Engine validation ready');
  const cueRemovals = screen.getAllByRole('button', { name: 'Remove' });
  expect(cueRemovals[3]).toBeDisabled();

  fireEvent.change(screen.getByLabelText('Cue 2 ID'), {
    target: { value: 'renamed-cue' },
  });
  await screen.findByText('Engine validation ready');

  fireEvent.click(screen.getByRole('button', { name: 'Export workspace JSON' }));
  const workspace = screen.getByLabelText('Workspace JSON') as HTMLTextAreaElement;
  const parsed = JSON.parse(workspace.value) as { draft: {
    cues: Array<{ id: string; branch: null | { options: Array<{ target: string | null }> } }>
  } };
  expect(parsed.draft.cues[1]?.id).toBe('renamed-cue');
  expect(parsed.draft.cues[0]?.branch?.options[0]?.target).toBe('renamed-cue');

  fireEvent.click(screen.getByRole('button', { name: 'Remove branch' }));
  expect(screen.getAllByRole('button', { name: 'Remove' })[3]).toBeEnabled();
});

test('importing an approved workspace explicitly resets approval for review', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  fireEvent.change(screen.getByLabelText('Character A status'), { target: { value: 'approved' } });
  fireEvent.change(screen.getByLabelText('Character B status'), { target: { value: 'approved' } });
  fireEvent.change(screen.getByLabelText('Composition status'), { target: { value: 'approved' } });
  await screen.findByText('Approved for preview.');

  fireEvent.click(screen.getByRole('button', { name: 'Export workspace JSON' }));
  fireEvent.click(screen.getByRole('button', { name: 'Import pasted JSON' }));
  await screen.findByText('Workspace imported and revalidated; approvals were reset to Draft for review.');

  expect(screen.getByLabelText('Character A status')).toHaveValue('draft');
  expect(screen.getByLabelText('Character B status')).toHaveValue('draft');
  expect(screen.getByLabelText('Composition status')).toHaveValue('draft');
  expect(screen.getByRole('button', { name: 'Manuscript' })).toBeDisabled();
});


test('editable role and cue identifiers retain focus while authoring', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  const role = screen.getByLabelText('Character A role ID');
  role.focus();
  fireEvent.change(role, { target: { value: 'story-hero' } });
  expect(role).toHaveFocus();
  expect(role).toHaveValue('story-hero');

  const cue = screen.getByLabelText('Cue 1 ID');
  cue.focus();
  fireEvent.change(cue, { target: { value: 'opening-line' } });
  expect(cue).toHaveFocus();
  expect(cue).toHaveValue('opening-line');

  await screen.findByText('Engine validation ready');
  fireEvent.click(screen.getByRole('button', { name: 'Export workspace JSON' }));
  const workspace = screen.getByLabelText('Workspace JSON') as HTMLTextAreaElement;
  expect(workspace.value).toContain('"roleId": "story-hero"');
  expect(workspace.value).toContain('"id": "opening-line"');
});


test('requires an explicit warning review before retrying composition preview', async () => {
  const warning = 'UNSUPPORTED_OPTIONAL:consumer.captioning/1';
  const previewSpy = vi.spyOn(authoring, 'previewStudioDraft')
    .mockResolvedValueOnce({
      ok: false, code: 'WARNINGS_REQUIRE_ACKNOWLEDGMENT', warnings: [warning],
    })
    .mockResolvedValueOnce({ ok: false, code: 'ACK_ARGUMENT_CAPTURED' });
  try {
    render(<App />);
    await screen.findByText('Engine validation ready');
    fireEvent.change(screen.getByLabelText('Character A status'), { target: { value: 'approved' } });
    fireEvent.change(screen.getByLabelText('Character B status'), { target: { value: 'approved' } });
    fireEvent.change(screen.getByLabelText('Composition status'), { target: { value: 'approved' } });
    await screen.findByText('Approved for preview.');

    fireEvent.click(screen.getByRole('button', { name: 'Manuscript' }));
    await screen.findByLabelText('Composition compatibility warnings');
    expect(screen.getByText(warning)).toBeVisible();
    expect(screen.getByLabelText('Acknowledge composition warnings')).not.toBeChecked();

    fireEvent.click(screen.getByLabelText('Acknowledge composition warnings'));
    fireEvent.click(screen.getByRole('button', { name: 'Manuscript' }));
    await screen.findByText('Preview stopped safely: ACK_ARGUMENT_CAPTURED');
    expect(previewSpy).toHaveBeenNthCalledWith(2, expect.any(Object), [], [warning]);
  } finally {
    previewSpy.mockRestore();
  }
});

test('a late preview result from an edited draft cannot be displayed', async () => {
  type PreviewResult = Awaited<ReturnType<typeof authoring.previewStudioDraft>>;
  let finish: (result: PreviewResult) => void = () => {};
  const previewSpy = vi.spyOn(authoring, 'previewStudioDraft').mockImplementationOnce(
    () => new Promise<PreviewResult>((resolve) => { finish = resolve; }),
  );
  try {
    render(<App />);
    await screen.findByText('Engine validation ready');
    fireEvent.change(screen.getByLabelText('Character A status'), { target: { value: 'approved' } });
    fireEvent.change(screen.getByLabelText('Character B status'), { target: { value: 'approved' } });
    fireEvent.change(screen.getByLabelText('Composition status'), { target: { value: 'approved' } });
    await screen.findByText('Approved for preview.');

    fireEvent.click(screen.getByRole('button', { name: 'Manuscript' }));
    expect(screen.getByText('Preparing Engine preview…')).toBeVisible();
    fireEvent.change(screen.getByLabelText('Character A name'), { target: { value: 'Changed source' } });

    await act(async () => { finish({ ok: false, code: 'STALE_PREVIEW_SENTINEL' }); });
    expect(screen.queryByText(/STALE_PREVIEW_SENTINEL/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText('manuscript preview')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Manuscript' })).toBeDisabled();
  } finally {
    previewSpy.mockRestore();
  }
});

test('a late release candidate result cannot appear after the underlying source changes', async () => {
  type ReleaseResult = Awaited<ReturnType<typeof authoring.prepareCandidateReleaseBundle>>;
  let finish: (result: ReleaseResult) => void = () => {};
  const releaseSpy = vi.spyOn(authoring, 'prepareCandidateReleaseBundle').mockImplementationOnce(
    () => new Promise<ReleaseResult>((resolve) => { finish = resolve; }),
  );
  try {
    render(<App />);
    await screen.findByText('Engine validation ready');

    fireEvent.click(screen.getByRole('button', { name: 'Prepare candidate releases' }));
    await screen.findByText('Preparing candidate releases…');
    fireEvent.change(screen.getByLabelText('Character A name'), { target: { value: 'Changed source' } });

    await act(async () => { finish({ ok: true, count: 1, source: 'STALE_RELEASE_SENTINEL' }); });
    expect(screen.queryByText(/Prepared 1 Engine-validated candidate release/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Candidate release bundle')).not.toBeInTheDocument();
  } finally {
    releaseSpy.mockRestore();
  }
});


test('switching an authored path invalidates the prior path preview', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');

  fireEvent.click(screen.getAllByRole('button', { name: '+ Add authored branch' })[0]!);
  await screen.findByText('Engine validation ready');

  fireEvent.change(screen.getByLabelText('Character A status'), { target: { value: 'approved' } });
  fireEvent.change(screen.getByLabelText('Character B status'), { target: { value: 'approved' } });
  fireEvent.change(screen.getByLabelText('Composition status'), { target: { value: 'approved' } });
  await screen.findByText('Approved for preview.');

  fireEvent.change(await screen.findByLabelText('Preview branch option'), {
    target: { value: 'line-1-continue' },
  });
  // Engine inspection is asynchronous: wait for the reachable path to be confirmed.
  await waitFor(() => expect(screen.getByRole('button', { name: 'Manuscript' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Manuscript' }));
  const first = await screen.findByLabelText('manuscript preview');
  expect(first).toHaveTextContent('Character B: Then let us make it deliberate.');

  fireEvent.change(await screen.findByLabelText('Preview branch option'), {
    target: { value: 'line-1-end' },
  });
  expect(screen.queryByLabelText('manuscript preview')).not.toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Manuscript' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Manuscript' }));
  const second = await screen.findByLabelText('manuscript preview');
  expect(second).not.toHaveTextContent('Character B: Then let us make it deliberate.');
});


test('two authored decisions preview their reached order and early end without stale output', async () => {
  render(<App />);
  await screen.findByText('Engine validation ready');
  fireEvent.click(screen.getAllByRole('button', { name: '+ Add authored branch' })[0]!);
  await screen.findByText('Engine validation ready');
  fireEvent.click(screen.getAllByRole('button', { name: '+ Add authored branch' })[0]!);
  await screen.findByText('Engine validation ready');

  fireEvent.change(screen.getByLabelText('Character A status'), { target: { value: 'approved' } });
  fireEvent.change(screen.getByLabelText('Character B status'), { target: { value: 'approved' } });
  fireEvent.change(screen.getByLabelText('Composition status'), { target: { value: 'approved' } });
  await screen.findByText('Approved for preview.');
  fireEvent.change(await screen.findByLabelText('Preview branch option'), {
    target: { value: 'line-1-continue' },
  });
  fireEvent.change(await screen.findByLabelText('Preview branch option 2'), {
    target: { value: 'line-2-end' },
  });
  await waitFor(() => expect(screen.getByRole('button', { name: 'Manuscript' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Manuscript' }));
  expect(await screen.findByLabelText('manuscript preview')).toHaveTextContent(
    'Character B: Then let us make it deliberate.',
  );

  fireEvent.change(await screen.findByLabelText('Preview branch option'), {
    target: { value: 'line-1-end' },
  });
  await waitFor(() => expect(screen.queryByLabelText('Preview branch option 2')).not.toBeInTheDocument());
  expect(screen.queryByLabelText('manuscript preview')).not.toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Manuscript' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Manuscript' }));
  expect(await screen.findByLabelText('manuscript preview')).not.toHaveTextContent(
    'Character B: Then let us make it deliberate.',
  );

  fireEvent.click(screen.getByRole('button', { name: 'Export workspace JSON' }));
  const source = (screen.getByLabelText('Workspace JSON') as HTMLTextAreaElement).value;
  const parsed = JSON.parse(source);
  expect(parsed.draft.cues.filter((cue: { branch: unknown }) => cue.branch !== null)).toHaveLength(2);
  fireEvent.click(screen.getByRole('button', { name: 'Import pasted JSON' }));
  await screen.findByText(/Workspace imported and revalidated; approvals were reset to Draft/);
  expect(screen.getByLabelText('Composition status')).toHaveValue('draft');
  expect(screen.getAllByRole('button', { name: 'Remove branch' })).toHaveLength(2);
});

test('a late workspace import cannot overwrite edits made during validation', async () => {
  type ImportResult = Awaited<ReturnType<typeof authoring.importStudioWorkspace>>;
  let complete: (result: ImportResult) => void = () => {};
  const importSpy = vi.spyOn(authoring, 'importStudioWorkspace').mockImplementationOnce(
    () => new Promise<ImportResult>((resolve) => { complete = resolve; }),
  );
  try {
    render(<App />);
    await screen.findByText('Engine validation ready');

    fireEvent.click(screen.getByRole('button', { name: 'Export workspace JSON' }));
    fireEvent.click(screen.getByRole('button', { name: 'Import pasted JSON' }));
    expect(screen.getByText('Validating workspace…')).toBeVisible();

    fireEvent.change(screen.getByLabelText('Character A name'), {
      target: { value: 'New edit must survive' },
    });
    expect(screen.getByText('Import cancelled because authoring changed during validation.')).toBeVisible();

    const imported = structuredClone(authoring.initialStudioDraft);
    const stale = {
      ...imported,
      characters: [
        { ...imported.characters[0]!, name: 'Old import must not win' },
        ...imported.characters.slice(1),
      ],
    };
    await act(async () => { complete({ ok: true, draft: stale, migratedFrom: null }); });

    expect(screen.getByLabelText('Character A name')).toHaveValue('New edit must survive');
    expect(screen.queryByText('Workspace imported and revalidated; approvals were reset to Draft for review.')).not.toBeInTheDocument();
  } finally {
    importSpy.mockRestore();
  }
});

test('changing pasted workspace JSON cancels its earlier validation result', async () => {
  type ImportResult = Awaited<ReturnType<typeof authoring.importStudioWorkspace>>;
  let complete: (result: ImportResult) => void = () => {};
  const importSpy = vi.spyOn(authoring, 'importStudioWorkspace').mockImplementationOnce(
    () => new Promise<ImportResult>((resolve) => { complete = resolve; }),
  );
  try {
    render(<App />);
    await screen.findByText('Engine validation ready');

    fireEvent.click(screen.getByRole('button', { name: 'Export workspace JSON' }));
    fireEvent.click(screen.getByRole('button', { name: 'Import pasted JSON' }));

    const input = screen.getByLabelText('Workspace JSON');
    fireEvent.change(input, { target: { value: '{"schema":"different-source"}' } });

    const imported = structuredClone(authoring.initialStudioDraft);
    await act(async () => { complete({ ok: true, draft: imported, migratedFrom: null }); });

    expect(input).toHaveValue('{"schema":"different-source"}');
    expect(screen.getByLabelText('Composition status')).toHaveValue('draft');
    expect(screen.queryByText('Workspace imported and revalidated; approvals were reset to Draft for review.')).not.toBeInTheDocument();
  } finally {
    importSpy.mockRestore();
  }
});


test('an Engine diff limit does not crash authoring or prevent explicit workspace export', async () => {
  const compareSpy = vi.spyOn(authoring, 'compareStudioDrafts').mockImplementation(() => {
    throw Object.assign(new Error('Comparison has too many changes'), { code: 'DIFF_LIMIT' });
  });
  try {
    render(<App />);
    await screen.findByText('Engine validation ready');
    expect(screen.getByRole('status')).toHaveTextContent('Revision comparison exceeded the Engine limit.');

    fireEvent.change(screen.getByLabelText('Character A name'), {
      target: { value: 'Still editable' },
    });
    expect(screen.getByLabelText('Character A name')).toHaveValue('Still editable');
    fireEvent.click(screen.getByRole('button', { name: 'Export workspace JSON' }));
    const source = screen.getByLabelText('Workspace JSON') as HTMLTextAreaElement;
    expect(source.value).toContain('Still editable');
  } finally {
    compareSpy.mockRestore();
  }
});
