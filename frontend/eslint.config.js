import angular from 'angular-eslint';
import templateParser from '@angular-eslint/template-parser';
import templatePlugin from '@angular-eslint/eslint-plugin-template';

export default [
  {
    ignores: ['dist/**', 'node_modules/**', 'e2e-results/**', 'playwright-report/**'],
  },
  ...angular.configs.tsRecommended,
  {
    files: ['src/**/*.ts'],
    rules: {
      '@angular-eslint/directive-selector': [
        'error',
        { type: 'attribute', prefix: 'app', style: 'camelCase' },
      ],
      '@angular-eslint/component-selector': [
        'error',
        { type: 'element', prefix: 'app', style: 'kebab-case' },
      ],
    },
  },
  {
    files: ['src/**/*.html'],
    languageOptions: {
      parser: templateParser,
    },
    plugins: {
      '@angular-eslint/template': templatePlugin,
    },
    rules: {
      ...angular.configs.templateRecommended.rules,
      ...angular.configs.templateAccessibility.rules,
      // Formatting helpers (formatMoney, dates, labels) are called from
      // templates by design in this codebase; purity rules would fight
      // that everywhere for little gain.
      '@angular-eslint/template/no-call-expression': 'off',
    },
  },
];
