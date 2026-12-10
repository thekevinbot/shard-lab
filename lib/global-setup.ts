import type { TestProject } from 'vitest/node';
// @ts-expect-error plain JS module
import { measureRate } from './burn.mjs';

declare module 'vitest' {
  interface ProvidedContext {
    rate: number;
  }
}

export default (project: TestProject) => {
  const rate = measureRate();
  console.log(`[rate] ${Math.round(rate)} iterations per idle ms`);
  project.provide('rate', rate);
};
