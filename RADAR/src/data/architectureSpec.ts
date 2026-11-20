export interface TreeNode {
  path: string;
  name: string;
  kind: 'dir' | 'file';
  status: 'Hazır' | 'Sonraki Aşama';
  role: string;
  depth: number;
}

export interface SchemaColumn {
  name: string;
  sqlType: string;
  constraints: string;
  description: string;
}

export interface SchemaTableSpec {
  id: 'arama_kriterleri' | 'ilanlar' | 'analizler';
  name: string;
  summary: string;
  primaryKey: string;
  relations: string[];
  indexes: string[];
  columns: SchemaColumn[];
}

export interface PipelineStep {
  order: string;
  title: string;
  module: string;
  mechanism: string;
  detail: string;
}

export const PROJECT_TREE: TreeNode[] = [
  { path: 'backend/', name: 'backend/', kind: 'dir', status: 'Hazır', role: 'Python 3.10+ FastAPI, SQLite, CDP & Gemini API katmanı', depth: 0 },
  { path: 'backend/__init__.py', name: '__init__.py', kind: 'file', status: 'Hazır', role: 'Python paket tanımı', depth: 1 },
  { path: 'backend/requirements.txt', name: 'requirements.txt', kind: 'file', status: 'Hazır', role: 'Sabitlenmiş Python bağımlılıkları', depth: 1 },
  { path: 'backend/.env.example', name: '.env.example', kind: 'file', status: 'Hazır', role: 'Ortam değişkeni şablonu (API anahtarı, CDP, IMAP, Telegram)', depth: 1 },
  { path: 'backend/database.py', name: 'database.py', kind: 'file', status: 'Hazır', role: 'SQLite WAL bağlantısı, 3 tablo şeması, CRUD ve emsal sorguları', depth: 1 },
  { path: 'backend/scraper.py', name: 'scraper.py', kind: 'file', status: 'Hazır', role: 'Playwright connect_over_cdp (9222) + Gmail IMAP yedek tarayıcı', depth: 1 },
  { path: 'backend/scheduler.py', name: 'scheduler.py', kind: 'file', status: 'Hazır', role: 'APScheduler saatlik/manuel tarama, mükerrer ve maks_fiyat filtresi', depth: 1 },
  { path: 'backend/tests/test_database.py', name: 'tests/test_database.py', kind: 'file', status: 'Hazır', role: 'Gerçek SQLite şema, tekillik, FK ve emsal birim testleri', depth: 1 },
  { path: 'backend/tests/test_scraper_scheduler.py', name: 'tests/test_scraper_scheduler.py', kind: 'file', status: 'Hazır', role: 'DOM/IMAP ayrıştırma, Cloudflare koruması ve zamanlayıcı testleri', depth: 1 },
  { path: 'backend/analyzer.py', name: 'analyzer.py', kind: 'file', status: 'Hazır', role: 'google-genai (gemini-2.5-flash) son 20 emsal kıyaslaması ve katı JSON çıktı', depth: 1 },
  { path: 'backend/notifier.py', name: 'notifier.py', kind: 'file', status: 'Hazır', role: 'Telegram Bot API formatlı fırsat bildirimi (FIRSAT veya skor >= 7)', depth: 1 },
  { path: 'backend/tests/test_analyzer_notifier.py', name: 'tests/test_analyzer_notifier.py', kind: 'file', status: 'Hazır', role: 'Gemini JSON doğrulama, yetersiz emsal ve Telegram eşik testleri', depth: 1 },
  { path: 'backend/main.py', name: 'main.py', kind: 'file', status: 'Sonraki Aşama', role: 'FastAPI REST API uç noktaları ve yaşam döngüsü', depth: 1 },
  { path: 'frontend/', name: 'frontend/', kind: 'dir', status: 'Hazır', role: 'React 19, Tailwind CSS v4 ve Vite Türkçe kontrol paneli', depth: 0 },
  { path: 'frontend/src/App.tsx', name: 'src/App.tsx', kind: 'file', status: 'Hazır', role: 'Ana yerleşim ve navigasyon kabuğu', depth: 1 },
  { path: 'frontend/src/components/', name: 'src/components/', kind: 'dir', status: 'Hazır', role: 'Mimari, şema, bağımlılık ve kaynak kod bileşenleri', depth: 1 },
];

export const PIPELINE_STEPS: PipelineStep[] = [
  {
    order: '01',
    title: 'Doğrulanmış Veri Toplama',
    module: 'scraper.py (Aktif)',
    mechanism: 'Playwright CDP (9222) + Gmail IMAP Yedek',
    detail: 'Açık Chrome oturumuna bağlanarak 3–7 sn rastgele beklemeyle ilanları okur; erişim kısıtında e-posta bildirimlerini ayrıştırır.',
  },
  {
    order: '02',
    title: 'Tekil Kayıt ve Emsal Havuzu',
    module: 'database.py (Aktif)',
    mechanism: 'SQLite WAL · ilan_no UNIQUE',
    detail: 'Her ilan tekil ilan_no ile kaydedilir; yeni ilanlar aynı kategori ve bölgedeki geçmiş ilanlarla m²/km ve yıl yakınlığına göre eşleştirilir.',
  },
  {
    order: '03',
    title: 'Saatlik Tarama ve Fiyat Filtresi',
    module: 'scheduler.py (Aktif)',
    mechanism: 'APScheduler (Saat Başı) · maks_fiyat',
    detail: 'Her saat başı veya manuel tetiklemeyle çalışır; yalnızca yeni (ilan_no tekil) ve maks_fiyat altındaki ilanları AI aşamasına aktarır.',
  },
  {
    order: '04',
    title: 'AI Emsal Analizi ve Bildirim',
    module: 'analyzer + notifier',
    mechanism: 'gemini-2.5-flash (JSON) · Telegram',
    detail: 'Son 20 emsal üzerinden 1–10 fırsat skoru üretir; fiyat limiti altındaki FIRSAT veya skor ≥ 7 ilanlarını Telegram ile bildirir.',
  },
];

export const SCHEMA_TABLES: SchemaTableSpec[] = [
  {
    id: 'arama_kriterleri',
    name: 'arama_kriterleri',
    summary: 'Saatlik taranacak konut ve araç arama bağlantıları ile tavan fiyat kurallarını saklar.',
    primaryKey: 'id (INTEGER AUTOINCREMENT)',
    relations: ['ilanlar.kriter_id → arama_kriterleri.id (ON DELETE CASCADE)'],
    indexes: ['idx_kriter_aktif_kategori (aktif_mi, kategori)'],
    columns: [
      { name: 'id', sqlType: 'INTEGER', constraints: 'PRIMARY KEY AUTOINCREMENT', description: 'Benzersiz kriter kimliği.' },
      { name: 'kategori', sqlType: 'TEXT', constraints: "NOT NULL · CHECK IN ('konut','arac')", description: 'İlan kategorisi (konut veya arac).' },
      { name: 'site_adi', sqlType: 'TEXT', constraints: "NOT NULL · CHECK IN ('sahibinden','hepsiemlak','emlakjet','arabam')", description: 'Hedef ilan platformu.' },
      { name: 'arama_url', sqlType: 'TEXT', constraints: 'NOT NULL', description: 'Filtrelenmiş kategori/arama sayfası URL adresi.' },
      { name: 'konum', sqlType: 'TEXT', constraints: 'NOT NULL', description: 'İl / İlçe veya bölge adı (emsal eşleşmesinde kullanılır).' },
      { name: 'maks_fiyat', sqlType: 'REAL', constraints: 'NOT NULL · CHECK > 0', description: 'Yakalanacak ilanlar için üst fiyat eşiği (TL).' },
      { name: 'ozellikler_json', sqlType: 'TEXT', constraints: "NOT NULL · DEFAULT '{}'", description: 'Oda sayısı, yakıt, vites gibi esnek kriter özellikleri (JSON).' },
      { name: 'aktif_mi', sqlType: 'INTEGER', constraints: 'NOT NULL · DEFAULT 1 · CHECK IN (0,1)', description: 'Saatlik zamanlayıcıya dahil edilme durumu.' },
    ],
  },
  {
    id: 'ilanlar',
    name: 'ilanlar',
    summary: 'Tarayıcı veya e-posta kaynağından yakalanan tüm ilanların tekil kaydını ve emsal geçmişini tutar.',
    primaryKey: 'id (INTEGER AUTOINCREMENT) · ilan_no (UNIQUE)',
    relations: [
      'kriter_id → arama_kriterleri.id (ON DELETE CASCADE)',
      'analizler.ilan_no → ilanlar.ilan_no (ON DELETE CASCADE)',
    ],
    indexes: [
      'idx_ilanlar_kriter_site (kriter_id, site_adi)',
      'idx_ilanlar_konum_fiyat (konum, fiyat)',
      'idx_ilanlar_eklenme_tarihi (eklenme_tarihi DESC)',
    ],
    columns: [
      { name: 'id', sqlType: 'INTEGER', constraints: 'PRIMARY KEY AUTOINCREMENT', description: 'Dahili satır kimliği.' },
      { name: 'ilan_no', sqlType: 'TEXT', constraints: 'NOT NULL · UNIQUE', description: 'Platform ilan numarası; mükerrer kaydı önler.' },
      { name: 'kriter_id', sqlType: 'INTEGER', constraints: 'NOT NULL · FOREIGN KEY', description: 'İlanı yakalayan arama kriterinin kimliği.' },
      { name: 'site_adi', sqlType: 'TEXT', constraints: "NOT NULL · CHECK IN ('sahibinden','hepsiemlak','emlakjet','arabam')", description: 'İlanın geldiği kaynak site.' },
      { name: 'baslik', sqlType: 'TEXT', constraints: 'NOT NULL', description: 'İlan başlığı.' },
      { name: 'fiyat', sqlType: 'REAL', constraints: 'NOT NULL · CHECK >= 0', description: 'Güncel ilan fiyatı (TL).' },
      { name: 'konum', sqlType: 'TEXT', constraints: 'NOT NULL', description: 'İl / İlçe / Mahalle konum metni.' },
      { name: 'metrekare_veya_km', sqlType: 'REAL', constraints: 'NULLABLE', description: 'Konut için m², araç için kilometre değeri.' },
      { name: 'yil', sqlType: 'INTEGER', constraints: 'NULLABLE', description: 'Konut için bina yapım yılı, araç için model yılı.' },
      { name: 'ozellikler_json', sqlType: 'TEXT', constraints: "NOT NULL · DEFAULT '{}'", description: 'Kat, bina yaşı, tramer, boya/değişen, paket donanımı (JSON).' },
      { name: 'url', sqlType: 'TEXT', constraints: 'NOT NULL', description: 'İlan detay sayfası bağlantısı.' },
      { name: 'eklenme_tarihi', sqlType: 'TEXT', constraints: "NOT NULL · DEFAULT (datetime('now','localtime'))", description: 'Kaydın veritabanına eklendiği yerel tarih-saat.' },
    ],
  },
  {
    id: 'analizler',
    name: 'analizler',
    summary: 'Her yeni ilan için emsal ortalama fiyatı, fark yüzdesi, Gemini AI yorumu ve Telegram bildirim durumunu saklar.',
    primaryKey: 'id (INTEGER AUTOINCREMENT) · ilan_no (UNIQUE)',
    relations: ['ilan_no → ilanlar.ilan_no (ON DELETE CASCADE)'],
    indexes: ['idx_analizler_durum_bildirim (durum, bildirim_gonderildi_mi)'],
    columns: [
      { name: 'id', sqlType: 'INTEGER', constraints: 'PRIMARY KEY AUTOINCREMENT', description: 'Analiz kayıt kimliği.' },
      { name: 'ilan_no', sqlType: 'TEXT', constraints: 'NOT NULL · UNIQUE · FOREIGN KEY', description: 'Analiz edilen ilanın tekil numarası (1:1 ilişki).' },
      { name: 'emsal_ortalama_fiyat', sqlType: 'REAL', constraints: 'NOT NULL', description: 'Veritabanındaki son 20 benzer emsalin ortalama fiyatı (TL).' },
      { name: 'fark_yuzdesi', sqlType: 'REAL', constraints: 'NOT NULL', description: 'İlan fiyatının emsal ortalamasına göre yüzdesel farkı (negatif = ucuz).' },
      { name: 'firsat_skoru', sqlType: 'INTEGER', constraints: 'NOT NULL · 1–10 (Bildirim eşiği ≥ 7)', description: 'Gemini 2.5 Flash tarafından üretilen 1–10 arası fırsat puanı.' },
      { name: 'durum', sqlType: 'TEXT', constraints: "NOT NULL · CHECK IN ('FIRSAT','NORMAL','PAHALI')", description: 'Katı sınıflandırma etiketi.' },
      { name: 'ai_yorumu', sqlType: 'TEXT', constraints: 'NOT NULL', description: 'Konut/araç kriterlerine dayalı en fazla 3 cümlelik Türkçe değerlendirme.' },
      { name: 'bildirim_gonderildi_mi', sqlType: 'INTEGER', constraints: 'NOT NULL · DEFAULT 0 · CHECK IN (0,1)', description: 'Telegram bildiriminin gönderilip gönderilmediği.' },
    ],
  },
];
