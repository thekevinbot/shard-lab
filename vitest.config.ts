import { configDefaults, defineConfig } from 'vitest/config';

// SUITE=budget runs only the timing budgets, one file at a time, after the suite (as tf does).
const budget = process.env.SUITE === 'budget';

export default defineConfig({
  test: {
    include: budget ? ['tests/budget/**/*.test.ts'] : ['tests/specs/**/*.test.ts'],
    exclude: configDefaults.exclude,
    globalSetup: ['lib/global-setup.ts'],
    setupFiles: budget ? [] : ['lib/setup.ts'],
    maxWorkers: '50%',
    testTimeout: 20_000,
    ...(budget ? { fileParallelism: false } : {}),
  },
});
