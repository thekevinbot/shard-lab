import { fileURLToPath } from 'node:url';
import { isMainThread, Worker, workerData } from 'node:worker_threads';

export const burn = iters => {
  let x = 1;
  for (let i = 0; i < iters; i++) {
    x ^= x << 13;
    x ^= x >>> 17;
    x ^= x << 5;
  }
  return x;
};

// Iterations per idle millisecond on this machine, so work is set in "idle ms" and contention stretches it.
export const measureRate = () => {
  burn(5e6);
  const rates = [];
  for (let i = 0; i < 5; i++) {
    const iters = 2e7;
    const t = performance.now();
    burn(iters);
    rates.push(iters / (performance.now() - t));
  }
  return rates.sort((a, b) => a - b)[2];
};

// Child entry: node burn.mjs <iters> <threads> <memMB>. Stands in for a tf process a spec launches.
const self = fileURLToPath(import.meta.url);
if (isMainThread && process.argv[1] === self) {
  const [iters, threads, memMB] = process.argv.slice(2).map(Number);
  const mem = Buffer.alloc(memMB * 1024 * 1024, 1);
  const workers = Array.from({ length: Math.max(0, threads - 1) }, () => new Worker(self, { workerData: iters }));
  burn(iters);
  await Promise.all(workers.map(w => new Promise(resolve => w.on('exit', resolve))));
  process.exitCode = mem[0] === 1 ? 0 : 1;
} else if (!isMainThread) {
  burn(workerData);
}
