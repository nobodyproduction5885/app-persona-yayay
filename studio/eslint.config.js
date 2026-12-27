import js from '@eslint/js';
import globals from 'globals';

export default [
  { ignores: ['dist/**', 'node_modules/**', 'reports/**', 'src/**', 'tests/**/*.ts', 'tests/**/*.tsx', '*.config.ts'] },
  js.configs.recommended,
  {
    files: ['eslint.config.js', 'scripts/**/*.mjs', 'tests/**/*.mjs'],
    languageOptions: { globals: globals.node },
  },
];
