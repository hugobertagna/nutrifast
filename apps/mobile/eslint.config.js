// https://docs.expo.dev/guides/using-eslint/
const { defineConfig } = require('eslint/config');
const expoConfig = require('eslint-config-expo/flat');

module.exports = defineConfig([
  expoConfig,
  {
    ignores: ['dist/*', 'src/api/schema.d.ts'],
  },
  {
    rules: {
      // French copy is full of apostrophes; React Native renders text nodes, not HTML entities.
      'react/no-unescaped-entities': 'off',
    },
  },
]);
