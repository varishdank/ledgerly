import angular from 'angular-eslint';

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
];
