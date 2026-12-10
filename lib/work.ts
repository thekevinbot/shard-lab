import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { setTimeout as sleep } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { expect, inject, test } from 'vitest';
// @ts-expect-error plain JS module
import { burn } from './burn.mjs';

export const model = JSON.parse(readFileSync(new URL('../calibration/model.json', import.meta.url), 'utf8'));
const burnScript = fileURLToPath(new URL('./burn.mjs', import.meta.url));

const rate = () => inject('rate') as number;

const child = (idleMs: number, threads = model.childThreads, memMB = model.childMemMB) =>
  new Promise<void>((resolve, reject) => {
    const poll = setInterval(() => burn(Math.round(model.pollBurnMs * rate())), model.pollMs);
    const p = spawn(process.execPath, [burnScript, String(Math.round(idleMs * rate())), String(threads), String(memMB)], { stdio: 'inherit' });
    p.on('error', reject);
    p.on('exit', code => {
      clearInterval(poll);
      code === 0 ? resolve() : reject(new Error(`burn exited ${code}`));
    });
  });

// One test of `ms`, the time it took on the reference runner at 2 workers: a CPU part, stretched there by contention, then waiting.
export const work = async (ms: number) => {
  const cpuIdle = (ms * model.cpuFraction) / model.w2Slowdown;
  if (ms < model.childMinMs) {
    burn(Math.round(cpuIdle * rate()));
  } else {
    await child(cpuIdle);
  }
  await sleep(ms * (1 - model.cpuFraction));
};

export const setupWork = async () => {
  burn(Math.round(model.setupCpuMs * rate()));
  await sleep(model.setupSleepMs);
};

export const specFile = (durations: number[]) => {
  durations.forEach((ms, i) => {
    test(`case ${i + 1} (${ms}ms)`, { timeout: Math.max(20_000, ms * 4) }, () => work(ms));
  });
};

// An operation with a fixed amount of work, timed against a budget the way tf's timing specs are.
const timed = async (idleMs: number) => {
  const t = performance.now();
  await child(idleMs);
  return performance.now() - t;
};

export const timingFile = (name: string) => {
  const { opMs, ops, factor } = model.timing;
  test(`${name} stays within ${factor}x of its idle time`, { timeout: 120_000 }, async () => {
    const ratios: number[] = [];
    for (let i = 0; i < ops; i++) ratios.push((await timed(opMs)) / opMs);
    console.log(`[timing] ${name} ratios=${ratios.map(r => r.toFixed(2)).join(',')}`);
    expect(Math.max(...ratios)).toBeLessThan(factor);
  });
};

export const budgetFile = (durations: number[]) => {
  const { opMs, factor } = model.budget;
  durations.forEach((ms, i) => {
    test(`budget ${i + 1} (${ms}ms)`, { timeout: Math.max(60_000, ms * 4) }, async () => {
      const n = Math.max(1, Math.round(ms / (opMs / model.cpuFraction)));
      const ratios: number[] = [];
      for (let j = 0; j < n; j++) {
        ratios.push((await timed(opMs)) / opMs);
        await sleep(opMs * (1 / model.cpuFraction - 1));
      }
      const median = [...ratios].sort((a, b) => a - b)[Math.floor(n / 2)] as number;
      console.log(`[budget] ${i + 1} n=${n} median=${median.toFixed(2)} max=${Math.max(...ratios).toFixed(2)}`);
      expect(median).toBeLessThan(factor);
    });
  });
};
