import { setupWork } from './work.ts';

// Per-file harness cost: tf's setup file starts a proxy and its certificates for each spec file.
await setupWork();
