export interface ParsedRequirement {
  name: string;
  version: string;
  category: string;
  rawLine: string;
}

export interface CodeSection {
  id: string;
  label: string;
  startLine: number;
  endLine: number;
  lineCount: number;
}

/**
 * requirements.txt içeriğini yorum başlıklarına göre kategorize ederek ayrıştırır.
 */
export function parseRequirementsTxt(rawContent: string): ParsedRequirement[] {
  const lines = rawContent.split(/\r?\n/);
  const items: ParsedRequirement[] = [];
  let currentCategory = 'Genel';

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) continue;

    if (trimmed.startsWith('#')) {
      const heading = trimmed.replace(/^#+\s*/, '').trim();
      if (heading && !heading.toLowerCase().startsWith('not:')) {
        currentCategory = heading;
      }
      continue;
    }

    const match = trimmed.match(/^([a-zA-Z0-9_.\-\[\]]+)\s*([=<>!~]+.+)?$/);
    if (match) {
      items.push({
        name: match[1],
        version: match[2]?.trim() ?? 'En güncel',
        category: currentCategory,
        rawLine: trimmed,
      });
    }
  }

  return items;
}

/**
 * database.py içindeki SCHEMA_SQL bloğunu çıkarır.
 */
export function extractSchemaSql(databasePySource: string): string {
  const match = databasePySource.match(/SCHEMA_SQL\s*=\s*"""([\s\S]*?)"""/);
  if (!match) {
    return '';
  }
  return match[1].trim();
}

export type BackendSourceKey =
  | 'main'
  | 'database'
  | 'scraper'
  | 'scheduler'
  | 'analyzer'
  | 'notifier'
  | 'dockerfile'
  | 'render'
  | 'baslatma';

/**
 * Seçilen backend veya bulut dağıtım dosyasını mantıksal bölümlere ayırır.
 */
export function indexPythonSections(
  source: string,
  fileKey: BackendSourceKey,
): CodeSection[] {
  const lines = source.split(/\r?\n/);

  const markerMap: Record<
    BackendSourceKey,
    Array<{ id: string; label: string; matcher: RegExp }>
  > = {
    main: [
      { id: 'env', label: '.env Okuma ve Güvenli Güncelleme', matcher: /^def env_durumu_oku\(/ },
      { id: 'helpers', label: 'Saat Başı, Sıralama ve SPA Yolu', matcher: /^def sonraki_saat_basi_hesapla\(/ },
      { id: 'fastapi', label: 'FastAPI API ve StaticFiles (dist/)', matcher: /^# FASTAPI UYGULAMASI/ },
    ],
    database: [
      { id: 'schema', label: 'Tablo Şeması ve İndeksler', matcher: /^SCHEMA_SQL\s*=/ },
      { id: 'connection', label: 'Bağlantı ve Kurulum', matcher: /^def get_connection\(/ },
      { id: 'criteria', label: 'Arama Kriterleri CRUD', matcher: /^# ARAMA KRİTERLERİ/ },
      { id: 'listings', label: 'İlanlar ve Emsal Sorguları', matcher: /^# İLANLAR VE EMSAL/ },
      { id: 'analyses', label: 'Analizler ve Bildirim Takibi', matcher: /^# ANALİZLER VE BİLDİRİM/ },
    ],
    scraper: [
      { id: 'helpers', label: 'Metin, Fiyat, Konum ve Özellik', matcher: /^# METİN, FİYAT, KONUM VE ÖZELLİK/ },
      { id: 'imap', label: 'Gmail IMAP HTML Ayrıştırıcı ve Motor', matcher: /^# GMAIL IMAP E-POSTA HTML AYRIŞTIRICI/ },
      { id: 'router', label: 'Birleşik Tarama Giriş Noktası', matcher: /^# BİRLEŞİK TARAMA GİRİŞ NOKTASI/ },
    ],
    scheduler: [
      { id: 'models', label: 'Rapor ve AI Adayı Modelleri', matcher: /^class AIAnalizAdayi/ },
      { id: 'pipeline', label: 'Mükerrer ve maks_fiyat Filtresi', matcher: /^def _kriteri_isle\(/ },
      { id: 'cycle', label: 'Saatlik ve Manuel Döngü', matcher: /^def tarama_dongusunu_calistir\(/ },
      { id: 'apscheduler', label: 'APScheduler Yöneticisi ve CLI', matcher: /^class ZamanlayiciYoneticisi/ },
    ],
    analyzer: [
      { id: 'comparables', label: 'Son 20 Emsal Hazırlama', matcher: /^# EMSAL HAZIRLAMA VE METRİK/ },
      { id: 'prompt', label: 'Gemini İstemi ve JSON Doğrulama', matcher: /^# GEMINI İSTEMİ VE KATI JSON/ },
      { id: 'service', label: 'Gemini 2.5 Flash ve Analiz Servisi', matcher: /^# GEMINI İSTEMCİSİ VE ANALİZ/ },
    ],
    notifier: [
      { id: 'formatting', label: 'Fiyat, Eşik ve HTML Mesaj', matcher: /^def para_formatla\(/ },
      { id: 'transport', label: 'HTTP Gönderim Katmanı', matcher: /^def _varsayilan_http_post\(/ },
      { id: 'service', label: 'TelegramBildirimci Servisi', matcher: /^class TelegramBildirimci/ },
    ],
    dockerfile: [
      { id: 'frontend', label: 'Aşama 1: React Vite Derlemesi', matcher: /^FROM node:22-alpine/ },
      { id: 'runtime', label: 'Aşama 2: FastAPI + StaticFiles', matcher: /^FROM python:3\.11-slim/ },
    ],
    render: [
      { id: 'service', label: 'Render Docker Servisi ve Disk', matcher: /^services:/ },
      { id: 'envvars', label: 'Ortam Değişkenleri', matcher: /^\s*envVars:/ },
    ],
    baslatma: [
      { id: 'gmail', label: '1-2. Site Bildirimleri ve Gmail Şifresi', matcher: /^## 1\. İlan Sitelerinde/ },
      { id: 'cloud', label: '3-4. Render.com ve Railway Dağıtımı', matcher: /^## 3\. Render\.com/ },
      { id: 'local', label: '5. Yerel Tek Sunucu Testi', matcher: /^## 5\. Yerel Tek Sunucu/ },
    ],
  };

  const found: Array<{ id: string; label: string; startLine: number }> = [];
  for (const marker of markerMap[fileKey]) {
    const idx = lines.findIndex((line) => marker.matcher.test(line));
    if (idx !== -1) {
      found.push({ id: marker.id, label: marker.label, startLine: idx + 1 });
    }
  }

  found.sort((a, b) => a.startLine - b.startLine);

  return found.map((entry, idx) => {
    const endLine = idx + 1 < found.length ? found[idx + 1].startLine - 1 : lines.length;
    return {
      id: entry.id,
      label: entry.label,
      startLine: entry.startLine,
      endLine,
      lineCount: Math.max(1, endLine - entry.startLine + 1),
    };
  });
}

/**
 * Geriye dönük uyumluluk için database.py bölüm indeksleyicisi.
 */
export function indexDatabaseSections(databasePySource: string): CodeSection[] {
  return indexPythonSections(databasePySource, 'database');
}

/**
 * Seçili arama terimine göre kod satırlarını filtreler.
 */
export function filterSourceLines(
  source: string,
  query: string,
  startLine = 1,
  endLine?: number,
): Array<{ lineNumber: number; text: string }> {
  const lines = source.split(/\r?\n/);
  const effectiveEnd = endLine ? Math.min(endLine, lines.length) : lines.length;
  const normalizedQuery = query.trim().toLocaleLowerCase('tr-TR');

  const result: Array<{ lineNumber: number; text: string }> = [];
  for (let i = Math.max(0, startLine - 1); i < effectiveEnd; i += 1) {
    const text = lines[i] ?? '';
    if (!normalizedQuery || text.toLocaleLowerCase('tr-TR').includes(normalizedQuery)) {
      result.push({ lineNumber: i + 1, text });
    }
  }
  return result;
}

/**
 * Kurulum ve test komutunu tek satırda üretir.
 */
export function buildSetupCommand(includeTests = true): string {
  const base =
    'npm run build && pip install -r backend/requirements.txt && uvicorn backend.main:app --host 0.0.0.0 --port 8000';
  return includeTests ? `${base} && python3 -m unittest discover -s backend/tests -v` : base;
}
