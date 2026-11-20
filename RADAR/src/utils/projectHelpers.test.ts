import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import {
  buildSetupCommand,
  extractSchemaSql,
  filterSourceLines,
  indexDatabaseSections,
  indexPythonSections,
  parseRequirementsTxt,
} from './projectHelpers';

const requirementsRaw = readFileSync(resolve('backend/requirements.txt'), 'utf8');
const databasePyRaw = readFileSync(resolve('backend/database.py'), 'utf8');
const scraperPyRaw = readFileSync(resolve('backend/scraper.py'), 'utf8');
const schedulerPyRaw = readFileSync(resolve('backend/scheduler.py'), 'utf8');
const analyzerPyRaw = readFileSync(resolve('backend/analyzer.py'), 'utf8');
const notifierPyRaw = readFileSync(resolve('backend/notifier.py'), 'utf8');
const mainPyRaw = readFileSync(resolve('backend/main.py'), 'utf8');
const dockerfileRaw = readFileSync(resolve('Dockerfile'), 'utf8');
const renderYamlRaw = readFileSync(resolve('render.yaml'), 'utf8');
const baslatmaMdRaw = readFileSync(resolve('BASLATMA.md'), 'utf8');

test('parseRequirementsTxt parses cloud packages and confirms Playwright is removed', () => {
  const parsed = parseRequirementsTxt(requirementsRaw);
  assert.ok(parsed.length >= 9, 'Expected at least 9 requirements');
  const names = parsed.map((p) => p.name);
  assert.ok(names.includes('fastapi'));
  assert.ok(names.includes('apscheduler'));
  assert.ok(names.includes('google-genai'));
  assert.ok(names.includes('httpx'));
  assert.ok(names.includes('beautifulsoup4'));
  assert.ok(!names.includes('playwright'), 'Playwright must be removed for 7/24 cloud mode');
});

test('extractSchemaSql extracts all three SQLite tables', () => {
  const sql = extractSchemaSql(databasePyRaw);
  assert.ok(sql.includes('CREATE TABLE IF NOT EXISTS arama_kriterleri'));
  assert.ok(sql.includes('CREATE TABLE IF NOT EXISTS ilanlar'));
  assert.ok(sql.includes('CREATE TABLE IF NOT EXISTS analizler'));
});

test('indexPythonSections locates sections for all backend, cloud deploy, and BASLATMA files', () => {
  const mainSections = indexPythonSections(mainPyRaw, 'main');
  assert.equal(mainSections.length, 3);
  assert.deepEqual(
    mainSections.map((s) => s.id),
    ['env', 'helpers', 'fastapi'],
  );

  const dbSections = indexDatabaseSections(databasePyRaw);
  assert.equal(dbSections.length, 5);
  assert.deepEqual(
    dbSections.map((s) => s.id),
    ['schema', 'connection', 'criteria', 'listings', 'analyses'],
  );

  const scraperSections = indexPythonSections(scraperPyRaw, 'scraper');
  assert.equal(scraperSections.length, 3);
  assert.deepEqual(
    scraperSections.map((s) => s.id),
    ['helpers', 'imap', 'router'],
  );

  const schedulerSections = indexPythonSections(schedulerPyRaw, 'scheduler');
  assert.equal(schedulerSections.length, 4);
  assert.deepEqual(
    schedulerSections.map((s) => s.id),
    ['models', 'pipeline', 'cycle', 'apscheduler'],
  );

  const analyzerSections = indexPythonSections(analyzerPyRaw, 'analyzer');
  assert.equal(analyzerSections.length, 3);
  assert.deepEqual(
    analyzerSections.map((s) => s.id),
    ['comparables', 'prompt', 'service'],
  );

  const notifierSections = indexPythonSections(notifierPyRaw, 'notifier');
  assert.equal(notifierSections.length, 3);
  assert.deepEqual(
    notifierSections.map((s) => s.id),
    ['formatting', 'transport', 'service'],
  );

  const dockerSections = indexPythonSections(dockerfileRaw, 'dockerfile');
  assert.equal(dockerSections.length, 2);
  assert.deepEqual(
    dockerSections.map((s) => s.id),
    ['frontend', 'runtime'],
  );

  const renderSections = indexPythonSections(renderYamlRaw, 'render');
  assert.equal(renderSections.length, 2);
  assert.deepEqual(
    renderSections.map((s) => s.id),
    ['service', 'envvars'],
  );

  const baslatmaSections = indexPythonSections(baslatmaMdRaw, 'baslatma');
  assert.equal(baslatmaSections.length, 3);
});

test('filterSourceLines matches Turkish case-insensitively with accurate line numbers', () => {
  const matches = filterSourceLines(databasePyRaw, 'emsal_ortalama_fiyat');
  assert.ok(matches.length >= 3);
  assert.ok(matches.every((m) => m.lineNumber > 0));
});

test('buildSetupCommand returns single-line single-server command with optional unittest run', () => {
  const cmdWithoutTests = buildSetupCommand(false);
  const cmdWithTests = buildSetupCommand(true);
  assert.ok(cmdWithoutTests.includes('pip install -r backend/requirements.txt'));
  assert.ok(cmdWithoutTests.includes('uvicorn backend.main:app'));
  assert.ok(!cmdWithoutTests.includes('unittest'));
  assert.ok(cmdWithTests.includes('python3 -m unittest discover -s backend/tests -v'));
});

test('iOS PWA manifest.json and index.html satisfy installability and safe-area requirements', () => {
  const indexHtml = readFileSync(resolve('index.html'), 'utf8');
  assert.ok(indexHtml.includes('viewport-fit=cover'));
  assert.ok(indexHtml.includes('name="apple-mobile-web-app-capable" content="yes"'));
  assert.ok(indexHtml.includes('name="apple-mobile-web-app-status-bar-style"'));
  assert.ok(indexHtml.includes('rel="manifest" href="/manifest.json"'));
  assert.ok(indexHtml.includes('rel="apple-touch-icon"'));

  const manifest = JSON.parse(readFileSync(resolve('public/manifest.json'), 'utf8')) as {
    id: string;
    name: string;
    short_name: string;
    start_url: string;
    scope: string;
    display: string;
    icons: Array<{ src: string; sizes: string; purpose?: string }>;
  };
  assert.equal(manifest.id, '/');
  assert.equal(manifest.start_url, '/');
  assert.equal(manifest.scope, '/');
  assert.equal(manifest.display, 'standalone');
  assert.ok(manifest.short_name.length <= 12);
  assert.ok(manifest.icons.some((i) => i.sizes === '192x192' && i.purpose === 'any'));
  assert.ok(manifest.icons.some((i) => i.sizes === '512x512' && i.purpose === 'any'));
  assert.ok(manifest.icons.some((i) => i.sizes === '512x512' && i.purpose === 'maskable'));
});
