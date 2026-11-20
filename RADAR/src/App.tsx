import { useCallback, useEffect, useState } from 'react';
import { Clock, Moon, RefreshCw, Sun, X } from 'lucide-react';
import mainPySource from '../backend/main.py?raw';
import databasePySource from '../backend/database.py?raw';
import scraperPySource from '../backend/scraper.py?raw';
import schedulerPySource from '../backend/scheduler.py?raw';
import analyzerPySource from '../backend/analyzer.py?raw';
import notifierPySource from '../backend/notifier.py?raw';
import dockerfileSource from '../Dockerfile?raw';
import renderYamlSource from '../render.yaml?raw';
import baslatmaMdSource from '../BASLATMA.md?raw';
import { Sidebar, type WorkspaceTab } from './components/Sidebar';
import { BottomTabBar } from './components/BottomTabBar';
import { PWAInstallButton } from './components/PWAInstallButton';
import { OfflineIndicator } from './components/OfflineIndicator';
import { RadarView } from './components/RadarView';
import { CriteriaView } from './components/CriteriaView';
import { SettingsView } from './components/SettingsView';
import { CodeInspectorView, type BackendFileEntry } from './components/CodeInspectorView';
import {
  createKriter,
  deleteKriter,
  fetchAyarlar,
  fetchDurum,
  fetchIlanlar,
  fetchKriterler,
  testGeminiConnection,
  testImapConnection,
  testTelegramConnection,
  toggleKriterDurum,
  triggerManualScan,
  updateAyarlar,
  updateKriter,
} from './services/api';
import type {
  AramaKriteri,
  AyarDurumu,
  AyarGuncelleVerisi,
  IlanKaydi,
  KriterFormVerisi,
  SistemDurumu,
  TaramaRaporuOzeti,
} from './types/api';
import type { BackendSourceKey } from './utils/projectHelpers';
import { kalanSureHesapla } from './utils/radarHelpers';

const TAB_LABELS: Record<WorkspaceTab, string> = {
  radar: 'Fırsatlar',
  criteria: 'Kriterler',
  settings: 'Ayarlar',
  code: 'Kaynak Kod',
};

const BACKEND_FILES: BackendFileEntry[] = [
  {
    key: 'main',
    path: 'backend/main.py',
    subtitle: 'FastAPI API + derlenmiş React dist/ tek sunucu (StaticFiles)',
    source: mainPySource,
  },
  {
    key: 'database',
    path: 'backend/database.py',
    subtitle: 'DATABASE_URL / DB_PATH kalıcı SQLite WAL şeması ve emsal sorguları',
    source: databasePySource,
  },
  {
    key: 'scraper',
    path: 'backend/scraper.py',
    subtitle: '7/24 Bulut Gmail IMAP (imaplib) e-posta HTML ilan ayrıştırıcısı',
    source: scraperPySource,
  },
  {
    key: 'scheduler',
    path: 'backend/scheduler.py',
    subtitle: 'APScheduler saatlik/manuel IMAP tarama ve maks_fiyat filtresi',
    source: schedulerPySource,
  },
  {
    key: 'analyzer',
    path: 'backend/analyzer.py',
    subtitle: 'google-genai (gemini-2.5-flash) son 20 emsal kıyaslaması',
    source: analyzerPySource,
  },
  {
    key: 'notifier',
    path: 'backend/notifier.py',
    subtitle: 'Telegram Bot API formatlı fırsat bildirimleri',
    source: notifierPySource,
  },
  {
    key: 'dockerfile',
    path: 'Dockerfile',
    subtitle: 'Çok aşamalı Node + Python 3.11 tek konteyner bulut imajı',
    source: dockerfileSource,
  },
  {
    key: 'render',
    path: 'render.yaml',
    subtitle: 'Render.com Blueprint (Docker + /var/data kalıcı disk + /healthz)',
    source: renderYamlSource,
  },
  {
    key: 'baslatma',
    path: 'BASLATMA.md',
    subtitle: 'Render.com, Railway ve Gmail Uygulama Şifresi kurulum rehberi',
    source: baslatmaMdSource,
  },
];

const THEME_STORAGE_KEY = 'ilan-radar-theme';

function baslangicTemasi(): 'light' | 'dark' {
  if (typeof window === 'undefined') return 'light';
  const kayitli = window.localStorage.getItem(THEME_STORAGE_KEY);
  if (kayitli === 'dark' || kayitli === 'light') {
    return kayitli;
  }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

export default function App() {
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('radar');
  const [activeFileKey, setActiveFileKey] = useState<BackendSourceKey>('main');
  const [theme, setTheme] = useState<'light' | 'dark'>(baslangicTemasi);

  const [durum, setDurum] = useState<SistemDurumu | null>(null);
  const [kriterler, setKriterler] = useState<AramaKriteri[]>([]);
  const [ilanlar, setIlanlar] = useState<IlanKaydi[]>([]);
  const [ayarlar, setAyarlar] = useState<AyarDurumu | null>(null);

  const [yukleniyor, setYukleniyor] = useState(true);
  const [apiHata, setApiHata] = useState<string | null>(null);
  const [taramaCalisiyor, setTaramaCalisiyor] = useState(false);
  const [sonTaramaRaporu, setSonTaramaRaporu] = useState<TaramaRaporuOzeti | null>(null);
  const [kalanSure, setKalanSure] = useState<string>(() => kalanSureHesapla(null));

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle('dark', theme === 'dark');
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  }, [theme]);

  const verileriYenile = useCallback(async () => {
    try {
      setApiHata(null);
      const [durumRes, kriterRes, ilanRes, ayarRes] = await Promise.all([
        fetchDurum(),
        fetchKriterler(),
        fetchIlanlar(),
        fetchAyarlar(),
      ]);
      setDurum(durumRes);
      setKriterler(kriterRes);
      setIlanlar(ilanRes);
      setAyarlar(ayarRes);
      setKalanSure(kalanSureHesapla(durumRes.sonraki_tarama_zamani));
    } catch (err) {
      setApiHata(
        err instanceof Error ? err.message : 'Backend sunucusu ile bağlantı kurulamadı.',
      );
    } finally {
      setYukleniyor(false);
    }
  }, []);

  useEffect(() => {
    void verileriYenile();
  }, [verileriYenile]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setKalanSure(kalanSureHesapla(durum?.sonraki_tarama_zamani));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [durum?.sonraki_tarama_zamani]);

  const handleManualScan = async (kriterId?: number) => {
    if (taramaCalisiyor) return;
    setTaramaCalisiyor(true);
    setApiHata(null);
    try {
      const rapor = await triggerManualScan(kriterId);
      setSonTaramaRaporu(rapor);
      await verileriYenile();
    } catch (err) {
      setApiHata(err instanceof Error ? err.message : 'Manuel tarama başlatılamadı.');
    } finally {
      setTaramaCalisiyor(false);
    }
  };

  const handleCreateKriter = async (payload: KriterFormVerisi) => {
    await createKriter(payload);
    await verileriYenile();
  };

  const handleUpdateKriter = async (kriterId: number, payload: KriterFormVerisi) => {
    await updateKriter(kriterId, payload);
    await verileriYenile();
  };

  const handleToggleKriter = async (kriterId: number, aktifMi: boolean) => {
    try {
      await toggleKriterDurum(kriterId, aktifMi);
      await verileriYenile();
    } catch (err) {
      setApiHata(err instanceof Error ? err.message : 'Kriter durumu güncellenemedi.');
    }
  };

  const handleDeleteKriter = async (kriterId: number) => {
    try {
      await deleteKriter(kriterId);
      await verileriYenile();
    } catch (err) {
      setApiHata(err instanceof Error ? err.message : 'Kriter silinemedi.');
    }
  };

  const handleSaveAyarlar = async (payload: AyarGuncelleVerisi) => {
    const guncel = await updateAyarlar(payload);
    setAyarlar(guncel);
  };

  return (
    <div className="min-h-dvh flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        listingCount={ilanlar.length}
        criteriaCount={kriterler.length}
        moduleCount={BACKEND_FILES.length}
      />

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 bg-white/85 dark:bg-slate-900/85 backdrop-blur-xl border-b border-slate-200/80 dark:border-slate-800/80 pt-safe">
          <div className="h-14 lg:h-16 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-2.5">
            <nav aria-label="Konum yolu" className="flex items-center gap-2 text-sm min-w-0">
              <span className="font-bold tracking-tight text-slate-900 dark:text-slate-50 lg:font-normal lg:text-slate-500 lg:dark:text-slate-400 whitespace-nowrap shrink-0">
                İlan Radar
              </span>
              <span className="text-slate-300 dark:text-slate-700 shrink-0" aria-hidden="true">
                /
              </span>
              <span className="font-semibold text-slate-900 dark:text-slate-50 truncate">
                {TAB_LABELS[activeTab]}
              </span>
            </nav>

            <div className="flex items-center gap-2 shrink-0">
              <div
                aria-label="Sonraki saatlik taramaya kalan süre"
                className="flex items-center gap-1 text-xs text-slate-600 dark:text-slate-300 whitespace-nowrap shrink-0 pr-0.5"
              >
                <Clock className="h-3.5 w-3.5 text-slate-400 dark:text-slate-500" aria-hidden="true" />
                <span className="hidden md:inline text-slate-500 dark:text-slate-400">
                  Sonraki tarama:
                </span>
                <span className="font-mono font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
                  {kalanSure}
                </span>
              </div>

              <div className="hidden sm:block">
                <PWAInstallButton compact />
              </div>

              <button
                type="button"
                onClick={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
                aria-label={theme === 'dark' ? 'Açık temaya geç' : 'Koyu temaya geç'}
                title={theme === 'dark' ? 'Açık Tema' : 'Koyu Tema'}
                className="inline-flex h-11 w-11 items-center justify-center rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-50 active:scale-95 transition shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600"
              >
                {theme === 'dark' ? (
                  <Sun className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Moon className="h-4 w-4" aria-hidden="true" />
                )}
              </button>

              <button
                type="button"
                disabled={taramaCalisiyor}
                onClick={() => void handleManualScan()}
                className="inline-flex items-center justify-center gap-1.5 min-h-[44px] px-3.5 sm:px-4 rounded-xl bg-slate-900 dark:bg-sky-600 hover:bg-slate-800 dark:hover:bg-sky-500 disabled:opacity-60 text-xs sm:text-sm font-medium text-white active:scale-[0.98] transition whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600"
              >
                <RefreshCw
                  className={`h-4 w-4 ${taramaCalisiyor ? 'animate-spin' : ''}`}
                  aria-hidden="true"
                />
                <span className="sm:hidden">{taramaCalisiyor ? 'Taranıyor' : 'Tara'}</span>
                <span className="hidden sm:inline">
                  {taramaCalisiyor ? 'Taranıyor...' : 'Şimdi Tara'}
                </span>
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 pt-5 sm:pt-7 pb-tabbar-safe lg:pb-10 max-w-6xl w-full mx-auto space-y-6">
          {apiHata && (
            <div
              role="alert"
              className="flex items-start justify-between gap-3 rounded-2xl border border-rose-200 dark:border-rose-900 bg-rose-50 dark:bg-rose-950/50 px-4 py-3 text-xs sm:text-sm text-rose-700 dark:text-rose-300"
            >
              <span className="pt-1">{apiHata}</span>
              <button
                type="button"
                onClick={() => setApiHata(null)}
                aria-label="Hata mesajını kapat"
                className="inline-flex h-11 w-11 -mr-2 -my-1.5 items-center justify-center rounded-xl text-rose-500 hover:text-rose-700 dark:hover:text-rose-200 shrink-0"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

          {sonTaramaRaporu && (
            <section
              role="status"
              aria-label="Son manuel tarama özeti"
              className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-5 py-4 space-y-2"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="space-y-1">
                  <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                    Manuel Tarama Özeti · {sonTaramaRaporu.bitis_zamani}
                  </p>
                  <p className="text-xs text-slate-600 dark:text-slate-400 font-mono tabular-nums">
                    Taranan kriter: {sonTaramaRaporu.taranan_kriter_sayisi} · Bulunan:{' '}
                    {sonTaramaRaporu.bulunan_ham_ilan_sayisi} · Yeni kaydedilen:{' '}
                    {sonTaramaRaporu.yeni_kaydedilen_sayisi} · AI analizine aktarılan:{' '}
                    {sonTaramaRaporu.ai_asamasina_aktarilan_sayisi}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSonTaramaRaporu(null)}
                  aria-label="Tarama özetini kapat"
                  className="inline-flex h-11 w-11 -mr-2 -mt-2 items-center justify-center rounded-xl text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 shrink-0"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              {sonTaramaRaporu.hatalar.length > 0 && (
                <ul className="pt-1 space-y-1 text-xs text-amber-800 dark:text-amber-300">
                  {sonTaramaRaporu.hatalar.map((hata, index) => (
                    <li key={index}>· {hata}</li>
                  ))}
                </ul>
              )}
            </section>
          )}

          {activeTab === 'radar' && (
            <RadarView
              ilanlar={ilanlar}
              durum={durum}
              yukleniyor={yukleniyor}
              onGoToCriteria={() => setActiveTab('criteria')}
              onGoToSettings={() => setActiveTab('settings')}
            />
          )}

          {activeTab === 'criteria' && (
            <CriteriaView
              kriterler={kriterler}
              yukleniyor={yukleniyor}
              taramaCalisiyor={taramaCalisiyor}
              onCreate={handleCreateKriter}
              onUpdate={handleUpdateKriter}
              onToggleAktif={handleToggleKriter}
              onDelete={handleDeleteKriter}
              onScanSingle={(kriterId) => handleManualScan(kriterId)}
            />
          )}

          {activeTab === 'settings' && (
            <SettingsView
              ayarlar={ayarlar}
              yukleniyor={yukleniyor}
              onSaveAyarlar={handleSaveAyarlar}
              onTestImap={testImapConnection}
              onTestGemini={testGeminiConnection}
              onTestTelegram={testTelegramConnection}
              onOpenCodeInspector={() => setActiveTab('code')}
            />
          )}

          {activeTab === 'code' && (
            <CodeInspectorView
              files={BACKEND_FILES}
              activeFileKey={activeFileKey}
              onSelectFile={setActiveFileKey}
            />
          )}
        </main>
      </div>

      <BottomTabBar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        listingCount={ilanlar.length}
        criteriaCount={kriterler.length}
      />
      <OfflineIndicator />
    </div>
  );
}
