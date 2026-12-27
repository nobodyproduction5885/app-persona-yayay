import { render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import App from '../../src/App';

test('renders the real authoring workspace and validates through the Engine', async () => {
  render(<App />);

  expect(screen.getByRole('main', { name: 'YAYAY Studio' })).toBeInTheDocument();
  expect(screen.getByRole('heading', { level: 1, name: 'Character & narrative studio' })).toBeVisible();
  for (const name of ['Workspace', 'Composition', 'Characters', 'Cues', 'Changes', 'Preview']) {
    expect(screen.getByRole('heading', { name })).toBeVisible();
  }

  expect(await screen.findByText('Engine validation ready')).toBeVisible();
  expect(screen.getByText('No game, renderer, asset generator, or speech engine is required to author here.')).toBeVisible();
  expect(screen.getByRole('button', { name: 'Export workspace JSON' })).toBeEnabled();
  expect(screen.getByRole('button', { name: 'Prepare candidate releases' })).toBeEnabled();
});
