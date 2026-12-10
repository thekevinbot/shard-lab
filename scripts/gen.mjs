// Writes the synthetic suite from calibration/*.tsv: one spec file per real spec file, same path, test count and duration.
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, relative } from 'node:path';

const model = JSON.parse(readFileSync('calibration/model.json', 'utf8'));
const rows = file =>
  readFileSync(file, 'utf8')
    .trim()
    .split('\n')
    .slice(1)
    .map(line => {
      const [path, tests, ms] = line.split('\t');
      return { path, tests: Number(tests), ms: Number(ms) };
    });

// Splits a file's time over its tests unevenly but deterministically, so tests within a file differ as real ones do.
const split = ({ path, tests, ms }) => {
  let seed = [...path].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);
  const weights = Array.from({ length: tests }, () => {
    seed = (seed * 1103515245 + 12345) >>> 0;
    return 0.25 + (seed / 2 ** 32) * 1.5;
  });
  const total = weights.reduce((a, b) => a + b, 0);
  return weights.map(w => Math.round((ms * w) / total));
};

const write = (path, body) => {
  mkdirSync(dirname(path), { recursive: true });
  const lib = relative(dirname(path), 'lib/work.ts');
  writeFileSync(path, body.replace('LIB', lib.startsWith('.') ? lib : `./${lib}`));
};

rmSync('tests', { recursive: true, force: true });
for (const row of rows('calibration/files.tsv')) {
  write(row.path, `import { specFile } from 'LIB';\n\nspecFile(${JSON.stringify(split(row))});\n`);
}
for (let i = 1; i <= model.timing.files; i++) {
  write(`tests/specs/timing/timing-${i}.test.ts`, `import { timingFile } from 'LIB';\n\ntimingFile('timing-${i}');\n`);
}
for (const row of rows('calibration/budget.tsv')) {
  write(row.path, `import { budgetFile } from 'LIB';\n\nbudgetFile(${JSON.stringify(split(row))});\n`);
}
