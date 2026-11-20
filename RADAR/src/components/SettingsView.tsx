import { useEffect, useState, type FormEvent } from 'react';
import {
  Check,
  CheckCircle2,
  Cloud,
  Code2,
  Copy,
  Database,
  Mail,
  Send,
  Smartphone,
  Sparkles,
  XCircle,
} from 'lucide-react';
import type { AyarDurumu, AyarGuncelleVerisi } from '../types/api';
import type { BaglantiTestSonucu } from '../services/api';
import { PWAInstallButton } from './PWAInstallButton';

interface SettingsViewProps {
  ayarlar: AyarDurumu | null;
  yukleniyor: boolean;
  onSaveAyarlar: (payload: AyarGuncelleVerisi) => Promise<void>;
  onTestImap: (
    overrides?: Partial<
      Pick<AyarGuncelleVerisi, 'imap_host' | 'imap_port' | 'imap_folder' | 'imap_email'>
    >,
  ) => Promise<BaglantiTestSonucu>;
  onTestGemini: () => Promise<BaglantiTestSonucu>;
  onTestTelegram: () => Promise<BaglantiTestSonucu>;
  onOpenCodeInspector: () => void;
}

type ServisAnahtari = 'imap' | 'gemini' | 'telegram';
type BulutPlatform = 'render' | 'railway';

interface TestDurumu {
  calisiyor: boolean;
  sonuc: { tip: 'ok' | 'err'; metin: string } | null;
}

const BULUT_ADIMLARI: Record<
  BulutPlatform,
  {
    ozet: string;
    adimlar: Array<{ baslik: string; aciklama: string }>;
    komutEtiketi: string;
    komut: string;
  }
> = {
  render: {
    ozet: 'Proje kökündeki render.yaml ve Dockerfile ile tek konteynerde React + FastAPI + /var/data kalıcı SQLite diski otomatik kurulur.',
    adimlar: [
      {
        baslik: '1. Blueprint ile Bağlayın',
        aciklama: 'Render panelinde New → Blueprint seçip GitHub reponuzu bağlayın.',
      },
      {
        baslik: '2. Gizli Değişkenleri Girin',
        aciklama:
          'GEMINI_API_KEY, IMAP_EMAIL, IMAP_APP_PASSWORD, TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID değerlerini Environment Variables bölümüne ekleyin.',
      },
      {
        baslik: '3. Kalıcı Disk & Sağlık Kontrolü',
        aciklama:
          '/var/data (1 GB) kalıcı disk ve /healthz sağlık kontrolü otomatik bağlanır.',
      },
    ],
    komutEtiketi: 'Docker tek-sunucu testi',
    komut:
      'docker build -t ilan-radar . && docker run -p 8000:8000 --env-file backend/.env -v ilan_radar_data:/var/data ilan-radar',
  },
  railway: {
    ozet: 'Railway proje kökündeki çok aşamalı Dockerfile dosyasını otomatik derler ve PORT ortam değişkenini atar.',
    adimlar: [
      {
        baslik: '1. Repoyu Dağıtın',
        aciklama: 'New Project → Deploy from GitHub Repo adımıyla projeyi oluşturun.',
      },
      {
        baslik: '2. Volume Bağlayın',
        aciklama:
          '/var/data mount yolunda Volume ekleyin; DATABASE_URL=sqlite:////var/data/ilan_takip.db ayarlayın.',
      },
      {
        baslik: '3. Değişkenler & Healthcheck',
        aciklama:
          'Variables sekmesine 5 gizli değişkeni ekleyin ve Healthcheck Path alanına /healthz yazın.',
      },
    ],
    komutEtiketi: 'Yerel tek-sunucu testi',
    komut: 'npm run build && uvicorn backend.main:app --host 0.0.0.0 --port 8000',
  },
};

export function SettingsView({
  ayarlar,
  yukleniyor,
  onSaveAyarlar,
  onTestImap,
  onTestGemini,
  onTestTelegram,
  onOpenCodeInspector,
}: SettingsViewProps) {
  const [imapHost, setImapHost] = useState('imap.gmail.com');
  const [imapPort, setImapPort] = useState('993');
  const [imapFolder, setImapFolder] = useState('INBOX');
  const [imapEmail, setImapEmail] = useState('');
  const [imapLookbackDays, setImapLookbackDays] = useState('3');
  const [imapMarkSeen, setImapMarkSeen] = useState(false);
  const [tz, setTz] = useState('Europe/Istanbul');

  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [kayitMesaj, setKayitMesaj] = useState<string | null>(null);
  const [kayitHata, setKayitHata] = useState<string | null>(null);

  const [testDurumlari, setTestDurumlari] = useState<Record<ServisAnahtari, TestDurumu>>({
    imap: { calisiyor: false, sonuc: null },
    gemini: { calisiyor: false, sonuc: null },
    telegram: { calisiyor: false, sonuc: null },
  });
  const [tumuTestCalisiyor, setTumuTestCalisiyor] = useState(false);

  const [seciliPlatform, setSeciliPlatform] = useState<BulutPlatform>('render');
  const [kopyalananKod, setKopyalananKod] = useState<string | null>(null);

  useEffect(() => {
    if (!ayarlar) return;
    setImapHost(ayarlar.imap_host);
    setImapPort(String(ayarlar.imap_port));
    setImapFolder(ayarlar.imap_folder || 'INBOX');
    setImapEmail(ayarlar.imap_email);
    setImapLookbackDays(String(ayarlar.imap_lookback_days || 3));
    setImapMarkSeen(Boolean(ayarlar.imap_mark_seen));
    setTz(ayarlar.tz);
  }, [ayarlar]);

  const servisTestEt = async (servis: ServisAnahtari) => {
    setTestDurumlari((prev) => ({
      ...prev,
      [servis]: { calisiyor: true, sonuc: null },
    }));

    try {
      let yanit: BaglantiTestSonucu;
      if (servis === 'imap') {
        yanit = await onTestImap({
          imap_host: imapHost.trim() || undefined,
          imap_port: Number(imapPort) || undefined,
          imap_folder: imapFolder.trim() || undefined,
          imap_email: imapEmail.trim() || undefined,
        });
      } else if (servis === 'gemini') {
        yanit = await onTestGemini();
      } else {
        yanit = await onTestTelegram();
      }
      setTestDurumlari((prev) => ({
        ...prev,
        [servis]: {
          calisiyor: false,
          sonuc: { tip: yanit.basarili ? 'ok' : 'err', metin: yanit.mesaj },
        },
      }));
    } catch (err) {
      setTestDurumlari((prev) => ({
        ...prev,
        [servis]: {
          calisiyor: false,
          sonuc: {
            tip: 'err',
            metin: err instanceof Error ? err.message : 'Bağlantı doğrulanamadı.',
          },
        },
      }));
    }
  };

  const handleTestAll = async () => {
    if (tumuTestCalisiyor) return;
    setTumuTestCalisiyor(true);
    try {
      await servisTestEt('imap');
      await servisTestEt('gemini');
      await servisTestEt('telegram');
    } finally {
      setTumuTestCalisiyor(false);
    }
  };

  const handleSave = async (event: FormEvent) => {
    event.preventDefault();
    setKayitMesaj(null);
    setKayitHata(null);
    setKaydediliyor(true);

    try {
      await onSaveAyarlar({
        imap_host: imapHost.trim() || 'imap.gmail.com',
        imap_port: Number(imapPort) || 993,
        imap_folder: imapFolder.trim() || 'INBOX',
        imap_email: imapEmail.trim(),
        imap_lookback_days: Math.min(30, Math.max(1, Number(imapLookbackDays) || 3)),
        imap_mark_seen: imapMarkSeen,
        tz: tz.trim() || 'Europe/Istanbul',
      });
      setKayitMesaj('Gmail IMAP sunucu ve e-posta ayarları kaydedildi.');
    } catch (err) {
      setKayitHata(err instanceof Error ? err.message : 'Ayarlar kaydedilemedi.');
    } finally {
      setKaydediliyor(false);
    }
  };

  const handleCopy = async (id: string, metin: string) => {
    try {
      await navigator.clipboard.writeText(metin);
      setKopyalananKod(id);
      window.setTimeout(() => setKopyalananKod(null), 2000);
    } catch {
      setKopyalananKod(null);
    }
  };

  const testKartlari: Array<{
    id: ServisAnahtari;
    baslik: string;
    altBilgi: string;
    envEtiket: string;
    hazir: boolean;
    ikon: typeof Mail;
  }> = [
    {
      id: 'imap',
      baslik: 'Gmail IMAP Köprüsü',
      altBilgi: ayarlar?.imap_email_maskeli
        ? `${ayarlar.imap_email_maskeli} · 16 haneli Uygulama Şifresi`
        : 'E-posta adresi ve 16 haneli Google Uygulama Şifresi',
      envEtiket: 'IMAP_EMAIL + IMAP_APP_PASSWORD',
      hazir: Boolean(ayarlar?.gmail_yapilandirildi),
      ikon: Mail,
    },
    {
      id: 'gemini',
      baslik: 'Gemini 2.5 Flash AI',
      altBilgi: 'Son 20 emsal kıyaslaması ve fırsat skorlama',
      envEtiket: 'GEMINI_API_KEY',
      hazir: Boolean(ayarlar?.gemini_api_key_tanimli),
      ikon: Sparkles,
    },
    {
      id: 'telegram',
      baslik: 'Telegram Bildirim Botu',
      altBilgi: 'Fırsat (Skor ≥ 7) anlık telefon bildirimi',
      envEtiket: 'TELEGRAM_BOT_TOKEN + CHAT_ID',
      hazir: Boolean(ayarlar?.telegram_bot_token_tanimli && ayarlar?.telegram_chat_id_tanimli),
      ikon: Send,
    },
  ];

  const aktifRehber = BULUT_ADIMLARI[seciliPlatform];

  return (
    <div className="space-y-6 sm:space-y-8">
      <section className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
          <span className="font-mono">Gmail IMAP</span>
          <span aria-hidden="true">·</span>
          <span>Gemini 2.5 Flash</span>
          <span aria-hidden="true">·</span>
          <span>Telegram Bot</span>
        </div>
        <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-50">
          Ayarlar ve Bağlantı Testi
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400 max-w-2xl leading-relaxed">
          Telefonunuzdan tek dokunuşla Gmail IMAP, Gemini API ve Telegram bağlantılarını doğrulayın.
          Gizli anahtarlar güvenlik gereği yalnızca sunucu ortam değişkenlerinden okunur.
        </p>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 sm:gap-6 items-start">
        <section
          aria-labelledby="baglanti-test-baslik"
          className="lg:col-span-6 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden"
        >
          <div className="px-5 sm:px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3">
            <div>
              <h2
                id="baglanti-test-baslik"
                className="text-base font-semibold text-slate-900 dark:text-slate-50"
              >
                Canlı Bağlantı Test Merkezi
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                Sunucudaki gizli anahtarları dışarı sızdırmadan gerçek bağlantı testi yapar.
              </p>
            </div>
          </div>

          <ul className="divide-y divide-slate-200 dark:divide-slate-800">
            {testKartlari.map((kart) => {
              const Icon = kart.ikon;
              const durum = testDurumlari[kart.id];

              return (
                <li key={kart.id} className="px-5 sm:px-6 py-4 space-y-3">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-start gap-3 min-w-0">
                      <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 shrink-0 mt-0.5">
                        <Icon className="h-5 w-5" aria-hidden="true" />
                      </span>
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                          <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                            {kart.baslik}
                          </p>
                          <span
                            className={`text-xs font-medium ${
                              kart.hazir
                                ? 'text-emerald-700 dark:text-emerald-400'
                                : 'text-amber-700 dark:text-amber-400'
                            }`}
                          >
                            {yukleniyor ? '...' : kart.hazir ? 'Tanımlı' : 'Sunucu Env gerekli'}
                          </span>
                        </div>
                        <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                          {kart.altBilgi}
                        </p>
                        <p className="text-[11px] font-mono text-slate-400 dark:text-slate-500 mt-0.5">
                          {kart.envEtiket}
                        </p>
                      </div>
                    </div>

                    <button
                      type="button"
                      disabled={durum.calisiyor || tumuTestCalisiyor}
                      onClick={() => void servisTestEt(kart.id)}
                      aria-label={`${kart.baslik} test et`}
                      className="inline-flex items-center justify-center min-h-[44px] min-w-[84px] px-3.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-50 text-xs sm:text-sm font-medium text-slate-800 dark:text-slate-100 active:scale-[0.98] transition whitespace-nowrap shrink-0"
                    >
                      {durum.calisiyor ? 'Test...' : 'Test Et'}
                    </button>
                  </div>

                  {durum.sonuc && (
                    <div
                      role="status"
                      className={`flex items-start gap-2 rounded-xl px-3.5 py-2.5 text-xs border ${
                        durum.sonuc.tip === 'ok'
                          ? 'border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300'
                          : 'border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950/50 text-amber-800 dark:text-amber-300'
                      }`}
                    >
                      {durum.sonuc.tip === 'ok' ? (
                        <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                      ) : (
                        <XCircle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                      )}
                      <span>{durum.sonuc.metin}</span>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>

          <div className="px-5 sm:px-6 py-4 border-t border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 space-y-3">
            <button
              type="button"
              disabled={tumuTestCalisiyor}
              onClick={() => void handleTestAll()}
              className="w-full min-h-[48px] rounded-xl bg-slate-900 dark:bg-sky-600 hover:bg-slate-800 dark:hover:bg-sky-500 disabled:opacity-60 text-sm font-medium text-white active:scale-[0.99] transition"
            >
              {tumuTestCalisiyor ? 'Tüm Servisler Test Ediliyor...' : 'Tüm Bağlantıları Test Et'}
            </button>

            <div className="flex items-start gap-2 text-xs text-slate-500 dark:text-slate-400">
              <Database className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
              <div className="min-w-0">
                <span className="font-medium text-slate-700 dark:text-slate-300">
                  SQLite Veritabanı:
                </span>{' '}
                <span className="font-mono break-all">
                  {ayarlar?.db_path_aktif || '/var/data/ilan_takip.db'}
                </span>
              </div>
            </div>
          </div>
        </section>

        <section
          aria-labelledby="calisma-ayarlari-baslik"
          className="lg:col-span-6 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 sm:p-6 space-y-5"
        >
          <div>
            <h2
              id="calisma-ayarlari-baslik"
              className="text-base font-semibold text-slate-900 dark:text-slate-50"
            >
              Gmail IMAP Bağlantı Bilgileri
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              Bildirim maillerinin okunacağı Gmail adresi ve klasör ayarları (16 haneli uygulama
              şifresi sunucu ortamında saklanır).
            </p>
          </div>

          <form onSubmit={handleSave} className="space-y-4">
            <div className="space-y-1.5">
              <label
                htmlFor="ayar-imap-email"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Gmail Bildirim Adresi
              </label>
              <input
                id="ayar-imap-email"
                type="email"
                autoComplete="email"
                value={imapEmail}
                onChange={(e) => setImapEmail(e.target.value)}
                placeholder="ornek@gmail.com"
                className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:border-sky-600 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="sm:col-span-2 space-y-1.5">
                <label
                  htmlFor="ayar-imap-host"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  IMAP Sunucusu
                </label>
                <input
                  id="ayar-imap-host"
                  type="text"
                  value={imapHost}
                  onChange={(e) => setImapHost(e.target.value)}
                  className="w-full min-h-[44px] px-3.5 text-base sm:text-sm font-mono bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 focus:border-sky-600 focus:outline-none"
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="ayar-imap-port"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  IMAP Port
                </label>
                <input
                  id="ayar-imap-port"
                  type="number"
                  inputMode="numeric"
                  value={imapPort}
                  onChange={(e) => setImapPort(e.target.value)}
                  className="w-full min-h-[44px] px-3.5 text-base sm:text-sm font-mono tabular-nums bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 focus:border-sky-600 focus:outline-none"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="space-y-1.5">
                <label
                  htmlFor="ayar-imap-folder"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  IMAP Klasörü
                </label>
                <input
                  id="ayar-imap-folder"
                  type="text"
                  value={imapFolder}
                  onChange={(e) => setImapFolder(e.target.value)}
                  placeholder="INBOX"
                  className="w-full min-h-[44px] px-3.5 text-base sm:text-sm font-mono bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 focus:border-sky-600 focus:outline-none"
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="ayar-lookback-days"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Tarama Penceresi (Gün)
                </label>
                <input
                  id="ayar-lookback-days"
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={30}
                  value={imapLookbackDays}
                  onChange={(e) => setImapLookbackDays(e.target.value)}
                  className="w-full min-h-[44px] px-3.5 text-base sm:text-sm font-mono tabular-nums bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 focus:border-sky-600 focus:outline-none"
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="ayar-tz"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Saat Dilimi
                </label>
                <input
                  id="ayar-tz"
                  type="text"
                  value={tz}
                  onChange={(e) => setTz(e.target.value)}
                  className="w-full min-h-[44px] px-3.5 text-base sm:text-sm font-mono bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 focus:border-sky-600 focus:outline-none"
                />
              </div>
            </div>

            <label className="flex items-center gap-3 min-h-[44px] text-sm text-slate-700 dark:text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={imapMarkSeen}
                onChange={(e) => setImapMarkSeen(e.target.checked)}
                className="h-5 w-5 rounded border-slate-300 dark:border-slate-600 text-sky-600 focus:ring-sky-600 shrink-0"
              />
              <span>Okunan bildirim e-postalarını Gmail&apos;de okundu işaretle</span>
            </label>

            {kayitHata && (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 dark:border-rose-900 bg-rose-50 dark:bg-rose-950/50 px-4 py-3 text-xs text-rose-700 dark:text-rose-300"
              >
                {kayitHata}
              </div>
            )}
            {kayitMesaj && (
              <div
                role="status"
                className="rounded-xl border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/50 px-4 py-3 text-xs text-emerald-700 dark:text-emerald-300"
              >
                {kayitMesaj}
              </div>
            )}

            <button
              type="submit"
              disabled={kaydediliyor}
              className="w-full sm:w-auto min-h-[48px] px-6 rounded-xl bg-slate-900 dark:bg-sky-600 hover:bg-slate-800 dark:hover:bg-sky-500 disabled:opacity-60 text-sm font-medium text-white active:scale-[0.99] transition"
            >
              {kaydediliyor ? 'Kaydediliyor...' : 'IMAP Ayarlarını Kaydet'}
            </button>
          </form>
        </section>
      </div>

      <section
        aria-labelledby="ios-pwa-kart-baslik"
        className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
      >
        <div className="flex items-start gap-3">
          <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-sky-50 dark:bg-sky-950/70 text-sky-600 dark:text-sky-400 shrink-0">
            <Smartphone className="h-5 w-5" aria-hidden="true" />
          </span>
          <div className="space-y-0.5">
            <h2
              id="ios-pwa-kart-baslik"
              className="text-base font-semibold text-slate-900 dark:text-slate-50"
            >
              iPhone Ana Ekrana Ekle (Tam Ekran PWA)
            </h2>
            <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400">
              Safari adres çubuğu olmadan tam ekran iOS uygulaması gibi kullanmak için ana ekranınıza
              ekleyin.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <PWAInstallButton alwaysShowGuideFallback />
          <button
            type="button"
            onClick={onOpenCodeInspector}
            className="lg:hidden inline-flex items-center justify-center gap-1.5 min-h-[44px] px-4 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm font-medium text-slate-700 dark:text-slate-200 active:scale-[0.98] transition"
          >
            <Code2 className="h-4 w-4" aria-hidden="true" />
            <span>Kaynak Kod</span>
          </button>
        </div>
      </section>

      <section
        aria-labelledby="bulut-rehber-baslik"
        className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 sm:p-6 space-y-5"
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-0.5">
            <h2
              id="bulut-rehber-baslik"
              className="text-base font-semibold text-slate-900 dark:text-slate-50 flex items-center gap-2"
            >
              <Cloud className="h-4 w-4 text-sky-600 dark:text-sky-400" aria-hidden="true" />
              <span>7/24 Bulut Sunucusu Dağıtımı (Render / Railway)</span>
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">{aktifRehber.ozet}</p>
          </div>

          <div
            role="group"
            aria-label="Bulut platformu seçimi"
            className="grid grid-cols-2 sm:inline-flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-xl w-full sm:w-auto shrink-0"
          >
            {(['render', 'railway'] as const).map((platform) => (
              <button
                key={platform}
                type="button"
                onClick={() => setSeciliPlatform(platform)}
                className={`min-h-[44px] px-4 text-xs sm:text-sm font-medium rounded-lg transition-colors whitespace-nowrap ${
                  seciliPlatform === platform
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-50 shadow-xs'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                {platform === 'render' ? 'Render.com' : 'Railway'}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
          {aktifRehber.adimlar.map((adim) => (
            <div
              key={adim.baslik}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/50 p-4 space-y-1.5"
            >
              <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                {adim.baslik}
              </p>
              <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                {adim.aciklama}
              </p>
            </div>
          ))}
        </div>

        <div className="space-y-2">
          <p className="text-xs font-semibold text-slate-800 dark:text-slate-200">
            {aktifRehber.komutEtiketi}:
          </p>
          <div className="flex items-center justify-between gap-3 rounded-xl bg-slate-950 text-slate-100 px-4 py-2.5">
            <code className="text-xs font-mono overflow-x-auto whitespace-nowrap">
              {aktifRehber.komut}
            </code>
            <button
              type="button"
              onClick={() => void handleCopy(seciliPlatform, aktifRehber.komut)}
              className="inline-flex items-center justify-center gap-1.5 min-h-[44px] px-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-100 whitespace-nowrap shrink-0"
            >
              {kopyalananKod === seciliPlatform ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                  Kopyalandı
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  Kopyala
                </>
              )}
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
