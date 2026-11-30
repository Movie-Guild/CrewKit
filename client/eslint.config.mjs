// Prüfung „ohne Warnungen“ (2026-10-28): ersetzt die ESLint-Prüfung, die in Create React App beim Bauen lief.
// Aufruf: npm run lint (0 Warnungen erlaubt). Regeln wie vorher wichtig: Hooks, unbenutzte/undefinierte Namen.
import js from '@eslint/js'
import globals from 'globals'
import react from 'eslint-plugin-react'
import reactHooks from 'eslint-plugin-react-hooks'

export default [
  { ignores: ['build/**', 'node_modules/**'] },
  {
    files: ['src/**/*.{js,jsx}'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: { ...globals.browser },
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
    plugins: { react, 'react-hooks': reactHooks },
    settings: { react: { version: '18.2' } },
    rules: {
      ...js.configs.recommended.rules,
      'react/jsx-uses-vars': 'error',          // Komponenten, die nur in JSX vorkommen, gelten als benutzt
      'react/jsx-uses-react': 'error',         // wie in CRA: `import React` gilt als benutzt (alte JSX-Schreibweise)
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'warn',
      'no-unused-vars': ['warn', { args: 'none', ignoreRestSiblings: true, caughtErrors: 'none' }],
    },
  },
]
