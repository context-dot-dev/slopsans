import { copyFile, mkdir } from 'node:fs/promises';

await mkdir('public', { recursive: true });
for (const file of [
  'SlopSans.woff2',
  'SlopSans.ttf',
  'OFL.txt',
  'EcoGPT-LICENSE.txt',
  'Less.mp4',
  'Less.vtt',
  'poster.jpg',
]) {
  await copyFile('../dist/' + file, 'public/' + file);
}

await mkdir('public/benchmarks', { recursive: true });
await copyFile('../eval/report.html', 'public/benchmarks/index.html');
await mkdir('public/docs/assets', { recursive: true });
await copyFile('../docs/assets/benchmark.svg', 'public/docs/assets/benchmark.svg');
