import express, { type Request, type Response } from 'express';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.PORT || 3000);
const FASTAPI_URL = process.env.FASTAPI_URL?.trim().replace(/\/$/, '') || '';

interface BridgeResult {
  status: number;
  body: unknown;
}

function runPythonBridge(command: string, payload: Record<string, unknown> = {}): Promise<BridgeResult> {
  return new Promise((resolve, reject) => {
    const pythonCmd = process.env.PYTHON_BIN || 'python3';
    const child = spawn(pythonCmd, ['-m', 'backend.bridge', command], {
      cwd: __dirname,
      env: process.env,
      stdio: ['pipe', 'pipe', 'pipe'],
    });

    let stdout = '';
    let stderr = '';

    child.stdout.on('data', (chunk: Buffer) => {
      stdout += chunk.toString('utf8');
    });
    child.stderr.on('data', (chunk: Buffer) => {
      stderr += chunk.toString('utf8');
    });
    child.on('error', (err) => {
      reject(err);
    });
    child.on('close', (code) => {
      const trimmed = stdout.trim();
      if (!trimmed) {
        reject(new Error(stderr.trim() || `Python köprüsü çıkış kodu: ${code}`));
        return;
      }
      try {
        const lastLine = trimmed.split('\n').pop() || trimmed;
        const parsed = JSON.parse(lastLine) as BridgeResult;
        resolve(parsed);
      } catch (parseErr) {
        reject(new Error(`Köprü JSON çözümleme hatası: ${String(parseErr)} | ${stderr.trim()}`));
      }
    });

    child.stdin.write(JSON.stringify(payload));
    child.stdin.end();
  });
}

async function tryProxyFastApi(req: Request, res: Response): Promise<boolean> {
  if (!FASTAPI_URL) {
    return false;
  }
  try {
    const targetUrl = `${FASTAPI_URL}${req.originalUrl}`;
    const hasBody = !['GET', 'HEAD'].includes(req.method.toUpperCase());
    const upstream = await fetch(targetUrl, {
      method: req.method,
      headers: {
        'content-type': 'application/json',
        accept: 'application/json',
      },
      body: hasBody ? JSON.stringify(req.body ?? {}) : undefined,
      signal: AbortSignal.timeout(30_000),
    });
    const text = await upstream.text();
    res.status(upstream.status);
    res.type(upstream.headers.get('content-type') || 'application/json');
    res.send(text);
    return true;
  } catch {
    return false;
  }
}

let bridgeQueue: Promise<unknown> = Promise.resolve();

function runPythonBridgeSerialized(
  command: string,
  payload: Record<string, unknown> = {},
): Promise<BridgeResult> {
  const next = bridgeQueue.then(
    () => runPythonBridge(command, payload),
    () => runPythonBridge(command, payload),
  );
  bridgeQueue = next.catch(() => undefined);
  return next;
}

async function handleApi(
  req: Request,
  res: Response,
  bridgeCommand: string,
  payload: Record<string, unknown> = {},
): Promise<void> {
  const proxied = await tryProxyFastApi(req, res);
  if (proxied) {
    return;
  }

  try {
    const result = await runPythonBridgeSerialized(bridgeCommand, payload);
    res.status(result.status).json(result.body);
  } catch (err) {
    res.status(500).json({
      detail: err instanceof Error ? err.message : 'Sunucu işlem hatası oluştu.',
    });
  }
}

async function startServer(): Promise<void> {
  const app = express();
  app.use(express.json({ limit: '1mb' }));

  app.get('/api/durum', (req, res) => {
    void handleApi(req, res, 'durum');
  });

  app.get('/api/kriterler', (req, res) => {
    void handleApi(req, res, 'kriterler_listele', {
      sadece_aktif: req.query.sadece_aktif === 'true',
      kategori: typeof req.query.kategori === 'string' ? req.query.kategori : undefined,
    });
  });

  app.post('/api/kriterler', (req, res) => {
    void handleApi(req, res, 'kriter_ekle', req.body ?? {});
  });

  app.put('/api/kriterler/:kriterId', (req, res) => {
    void handleApi(req, res, 'kriter_guncelle', {
      ...(req.body ?? {}),
      kriter_id: Number(req.params.kriterId),
    });
  });

  app.patch('/api/kriterler/:kriterId/durum', (req, res) => {
    void handleApi(req, res, 'kriter_durum', {
      ...(req.body ?? {}),
      kriter_id: Number(req.params.kriterId),
    });
  });

  app.delete('/api/kriterler/:kriterId', (req, res) => {
    void handleApi(req, res, 'kriter_sil', {
      kriter_id: Number(req.params.kriterId),
    });
  });

  app.get('/api/ilanlar', (req, res) => {
    void handleApi(req, res, 'ilanlar_listele', {
      kriter_id: req.query.kriter_id,
      site_adi: req.query.site_adi,
      kategori: req.query.kategori,
      durum: req.query.durum,
      min_skor: req.query.min_skor,
      arama: req.query.arama,
      siralama: req.query.siralama,
      limit: req.query.limit ? Number(req.query.limit) : 100,
      offset: req.query.offset ? Number(req.query.offset) : 0,
    });
  });

  app.post('/api/tara-simdi', (req, res) => {
    void handleApi(req, res, 'tara_simdi', req.body ?? {});
  });

  app.get('/api/ayarlar', (req, res) => {
    void handleApi(req, res, 'ayarlar_getir');
  });

  app.put('/api/ayarlar', (req, res) => {
    void handleApi(req, res, 'ayarlar_guncelle', req.body ?? {});
  });

  app.post('/api/ayarlar/imap-test', (req, res) => {
    void handleApi(req, res, 'imap_test', req.body ?? {});
  });

  app.post('/api/ayarlar/gemini-test', (req, res) => {
    void handleApi(req, res, 'gemini_test');
  });

  app.post('/api/ayarlar/telegram-test', (req, res) => {
    void handleApi(req, res, 'telegram_test');
  });

  const isProd = process.env.NODE_ENV === 'production';
  const distDir = path.resolve(__dirname, 'dist');

  if (!isProd) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else if (fs.existsSync(distDir)) {
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`İlan Radar sunucusu http://0.0.0.0:${PORT} adresinde hazır.`);
  });
}

void startServer();
