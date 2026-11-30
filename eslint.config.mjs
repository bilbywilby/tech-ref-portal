import js from '@eslint/js';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  { ignores: [
      "**/ARCHIVE/**", "**/archive/**", "**/wwwroot/**", "**/bin/**", "**/obj/**", "**/dist/**", "**/build/**", "**/*bundle*.js", "**/*.min.js",'dist/**', 'node_modules/**', 'coverage/**'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ['**/*.ts'],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'module',
    },
    rules: {
      'no-console': 'off',
    },
  }
);
