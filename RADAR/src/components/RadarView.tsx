import { useMemo, useState } from 'react';
import {
  ArrowDownRight,
  ArrowUpRight,
  ExternalLink,
  Minus,
  Plus,
  Search,
  Settings2,
} from 'lucide-react';
import type { AnalizDurumu, IlanKaydi, KategoriTipi, SistemDurumu, SiteAdi } from '../types/api';
import {
  farkRozetiOlustur,
  formatMetrekareVeyaKm,
  formatTl,
  KATEGORI_ETIKETLERI,
  radarIlanlariniSuz,
  SITE_ETIKETLERI,
  type RadarSiralama,
} from '../utils/radarHelpers';

interface RadarViewProps {
  ilanlar: IlanKaydi[];
  durum: SistemDurumu | null;
  yukleniyor: boolean;
  onGoToCriteria: () => void;
  onGoToSettings: () => void;
}

export function RadarView({
  ilanlar,
  durum,
  yukleniyor,
  onGoToCriteria,
  onGoToSettings,
}: RadarViewProps) {
  const [arama, setArama] = useState('');
  const [kategori, setKategori] = useState<'tumu' | KategoriTipi>('tumu');
  const [analizDurum, setAnalizDurum] = useState<'tumu' | AnalizDurumu>('tumu');
  const [site, setSite] = useState<'tumu' | SiteAdi>('tumu');
  const [siralama, setSiralama] = useState<RadarSiralama>('yeni');

  const filtreliIlanlar = useMemo(
    () =>
      radarIlanlariniSuz(ilanlar, {
        arama,
        kategori,
        durum: analizDurum,
        site,
        siralama,
      }),
    [ilanlar, arama, kategori, analizDurum, site, siralama],
  );

  const ozetKartlar = [
    {
      etiket: 'Aktif Takip',
      deger: durum?.aktif_kriter_sayisi ?? 0,
      alt: 'Saat başı kriter',
    },
    {
      etiket: 'Yakalanan İlan',
      deger: durum?.toplam_ilan_sayisi ?? ilanlar.length,
      alt: 'Emsal havuzunda',
    },
    {
      etiket: 'Fırsat İlanı',
      deger: durum?.firsat_sayisi ?? 0,
      alt: 'Piyasa altı tespit',
    },
    {
      etiket: 'Telegram',
      deger: durum?.bildirim_gonderilen_sayisi ?? 0,
      alt: 'Skor ≥ 7 iletildi',
    },
  ];

  return (
    <div className="space-y-6 sm:space-y-8">
      <section className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
          <span>Sahibinden · Hepsiemlak · Emlakjet · Arabam.com</span>
        </div>
        <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-50">
          Fırsat Radarı
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400 max-w-2xl leading-relaxed">
          Yeni ilanlar veritabanındaki en yakın 20 emsalle kıyaslanır; fiyat limiti altındaki güçlü
          fırsatlar burada ve Telegram üzerinden listelenir.
        </p>
      </section>

      <section
        aria-label="Özet metrikler"
        className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-0 sm:border sm:border-slate-200 sm:dark:border-slate-800 sm:rounded-2xl sm:bg-white sm:dark:bg-slate-900 sm:divide-y lg:divide-y-0 sm:divide-x sm:divide-slate-200 sm:dark:divide-slate-800 sm:overflow-hidden"
      >
        {ozetKartlar.map((kart) => (
          <div
            key={kart.etiket}
            className="rounded-2xl sm:rounded-none border border-slate-200 dark:border-slate-800 sm:border-0 bg-white dark:bg-slate-900 p-4 sm:p-5 space-y-1"
          >
            <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{kart.etiket}</p>
            <p className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50 font-mono tabular-nums">
              {kart.deger}
            </p>
            <p className="text-xs text-slate-500 dark:text-slate-400">{kart.alt}</p>
          </div>
        ))}
      </section>

      <section aria-label="İlan filtreleri" className="space-y-3">
        <div className="flex items-center gap-2 overflow-x-auto no-scrollbar -mx-4 px-4 sm:mx-0 sm:px-0">
          <div
            role="group"
            aria-label="Kategori filtresi"
            className="inline-flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800/80 rounded-xl shrink-0"
          >
            {(['tumu', 'konut', 'arac'] as const).map((secenek) => (
              <button
                key={secenek}
                type="button"
                onClick={() => setKategori(secenek)}
                className={`min-h-[40px] px-3.5 text-xs sm:text-sm font-medium rounded-lg transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600 ${
                  kategori === secenek
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-50 shadow-xs'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                {secenek === 'tumu' ? 'Tümü' : KATEGORI_ETIKETLERI[secenek]}
              </button>
            ))}
          </div>

          <div
            role="group"
            aria-label="Analiz durumu filtresi"
            className="inline-flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800/80 rounded-xl shrink-0"
          >
            {(
              [
                { id: 'tumu', etiket: 'Tüm Durumlar' },
                { id: 'FIRSAT', etiket: 'Fırsat' },
                { id: 'NORMAL', etiket: 'Normal' },
                { id: 'PAHALI', etiket: 'Pahalı' },
              ] as const
            ).map((secenek) => (
              <button
                key={secenek.id}
                type="button"
                onClick={() => setAnalizDurum(secenek.id)}
                className={`min-h-[40px] px-3.5 text-xs sm:text-sm font-medium rounded-lg transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600 ${
                  analizDurum === secenek.id
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-50 shadow-xs'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                {secenek.etiket}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-12 gap-2.5">
          <div className="relative sm:col-span-6">
            <label htmlFor="radar-search" className="sr-only">
              İlanlarda ara
            </label>
            <Search
              className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400"
              aria-hidden="true"
            />
            <input
              id="radar-search"
              type="search"
              value={arama}
              onChange={(e) => setArama(e.target.value)}
              placeholder="Başlık, konum veya ilan no..."
              className="w-full min-h-[44px] pl-10 pr-3.5 text-base sm:text-sm bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:border-sky-600 dark:focus:border-sky-500 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 sm:col-span-6 gap-2.5">
            <div>
              <label htmlFor="radar-site-filter" className="sr-only">
                Site filtresi
              </label>
              <select
                id="radar-site-filter"
                value={site}
                onChange={(e) => setSite(e.target.value as 'tumu' | SiteAdi)}
                className="w-full min-h-[44px] px-3 text-base sm:text-sm bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-800 dark:text-slate-200 focus:border-sky-600 focus:outline-none"
              >
                <option value="tumu">Tüm Siteler</option>
                <option value="sahibinden">Sahibinden</option>
                <option value="hepsiemlak">Hepsiemlak</option>
                <option value="emlakjet">Emlakjet</option>
                <option value="arabam">Arabam.com</option>
              </select>
            </div>

            <div>
              <label htmlFor="radar-sort" className="sr-only">
                Sıralama
              </label>
              <select
                id="radar-sort"
                value={siralama}
                onChange={(e) => setSiralama(e.target.value as RadarSiralama)}
                className="w-full min-h-[44px] px-3 text-base sm:text-sm bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-800 dark:text-slate-200 focus:border-sky-600 focus:outline-none"
              >
                <option value="yeni">En Yeni</option>
                <option value="skor">Fırsat Skoru</option>
                <option value="indirim">İndirim (%)</option>
                <option value="fiyat_artan">Düşük Fiyat</option>
              </select>
            </div>
          </div>
        </div>
      </section>

      {yukleniyor ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-5" aria-busy="true">
          {[1, 2].map((n) => (
            <div
              key={n}
              className="h-64 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 animate-pulse"
            />
          ))}
        </div>
      ) : filtreliIlanlar.length === 0 ? (
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-5 sm:px-6 py-10 sm:py-12 text-center space-y-5">
          <div className="max-w-lg mx-auto space-y-2">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-50">
              {ilanlar.length === 0
                ? 'Henüz yakalanmış ilan bulunmuyor'
                : 'Seçili filtrelere uygun ilan bulunamadı'}
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
              {ilanlar.length === 0
                ? 'Kriterler sekmesinden takip kurallarınızı ekleyin ve Ayarlar ekranından Gmail IMAP, Gemini ve Telegram bağlantılarınızı test edin.'
                : 'Arama metnini temizleyerek veya kategori/durum filtrelerini sıfırlayarak tüm kayıtlı ilanları görüntüleyebilirsiniz.'}
            </p>
          </div>
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-center gap-2.5 pt-1">
            {ilanlar.length === 0 ? (
              <>
                <button
                  type="button"
                  onClick={onGoToCriteria}
                  className="inline-flex items-center justify-center gap-2 min-h-[48px] px-5 rounded-xl bg-slate-900 dark:bg-sky-600 hover:bg-slate-800 dark:hover:bg-sky-500 text-sm font-medium text-white active:scale-[0.98] transition whitespace-nowrap"
                >
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  İlk Kriteri Ekle
                </button>
                <button
                  type="button"
                  onClick={onGoToSettings}
                  className="inline-flex items-center justify-center gap-2 min-h-[48px] px-5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-50 dark:hover:bg-slate-800 text-sm font-medium text-slate-700 dark:text-slate-200 active:scale-[0.98] transition whitespace-nowrap"
                >
                  <Settings2 className="h-4 w-4" aria-hidden="true" />
                  Bulut &amp; IMAP Ayarları
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setArama('');
                  setKategori('tumu');
                  setAnalizDurum('tumu');
                  setSite('tumu');
                }}
                className="min-h-[44px] px-5 rounded-xl border border-slate-300 dark:border-slate-700 text-sm font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
              >
                Filtreleri Temizle
              </button>
            )}
          </div>
        </section>
      ) : (
        <section
          aria-label="Yakalanan ilanlar"
          className="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-5"
        >
          {filtreliIlanlar.map((ilan) => {
            const farkRozeti = farkRozetiOlustur(ilan.fark_yuzdesi, ilan.emsal_ortalama_fiyat);
            const olcu = formatMetrekareVeyaKm(ilan.metrekare_veya_km, ilan.kategori);
            const skor = ilan.firsat_skoru;
            const skorYuzdesi = skor !== null ? Math.min(100, Math.max(0, (skor / 10) * 100)) : 0;

            return (
              <article
                key={ilan.ilan_no}
                className="flex flex-col justify-between rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 sm:p-6 space-y-5"
              >
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="space-y-1.5 min-w-0">
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-500 dark:text-slate-400">
                        <span className="font-medium text-slate-700 dark:text-slate-300">
                          {SITE_ETIKETLERI[ilan.site_adi] ?? ilan.site_adi}
                        </span>
                        <span aria-hidden="true">·</span>
                        <span>{KATEGORI_ETIKETLERI[ilan.kategori]}</span>
                        <span aria-hidden="true">·</span>
                        <span className="truncate">{ilan.konum}</span>
                      </div>
                      <h2 className="text-base font-semibold text-slate-900 dark:text-slate-50 leading-snug">
                        {ilan.baslik}
                      </h2>
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">
                        <span>No: {ilan.ilan_no}</span>
                        {olcu && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span>{olcu}</span>
                          </>
                        )}
                        {ilan.yil && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span>{ilan.yil}</span>
                          </>
                        )}
                      </div>
                    </div>

                    <div
                      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold tabular-nums whitespace-nowrap shrink-0 ${
                        farkRozeti.ton === 'cheap'
                          ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300'
                          : farkRozeti.ton === 'expensive'
                            ? 'bg-rose-50 text-rose-700 dark:bg-rose-950/70 dark:text-rose-300'
                            : 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300'
                      }`}
                    >
                      {farkRozeti.ton === 'cheap' && (
                        <ArrowDownRight className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      {farkRozeti.ton === 'expensive' && (
                        <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      {farkRozeti.ton === 'neutral' && (
                        <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>{farkRozeti.etiket}</span>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-4 py-3.5 border-y border-slate-100 dark:border-slate-800">
                    <div>
                      <p className="text-xs text-slate-500 dark:text-slate-400">İlan Fiyatı</p>
                      <p className="text-lg font-bold text-slate-900 dark:text-slate-50 font-mono tabular-nums mt-0.5">
                        {formatTl(ilan.fiyat)}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-500 dark:text-slate-400">Emsal Ortalaması</p>
                      <p className="text-lg font-semibold text-slate-700 dark:text-slate-300 font-mono tabular-nums mt-0.5">
                        {ilan.emsal_ortalama_fiyat && ilan.emsal_ortalama_fiyat > 0
                          ? formatTl(ilan.emsal_ortalama_fiyat)
                          : 'Yetersiz emsal'}
                      </p>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-600 dark:text-slate-400">
                        Fırsat Skoru
                        {ilan.durum ? ` · ${ilan.durum}` : ''}
                      </span>
                      <span className="font-mono font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
                        {skor !== null ? `${skor} / 10` : 'Bekleniyor'}
                      </span>
                    </div>
                    <div
                      className="h-2 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden"
                      aria-hidden="true"
                    >
                      <div
                        className={`h-full rounded-full transition-all ${
                          skor !== null && skor >= 7
                            ? 'bg-emerald-600 dark:bg-emerald-500'
                            : skor !== null && skor >= 5
                              ? 'bg-sky-600 dark:bg-sky-500'
                              : 'bg-slate-400 dark:bg-slate-600'
                        }`}
                        style={{ width: `${skorYuzdesi}%` }}
                      />
                    </div>
                  </div>

                  <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
                    {ilan.ai_yorumu ||
                      'Bu ilan emsal havuzuna kaydedildi; Gemini karşılaştırma analizi henüz tamamlanmadı.'}
                  </p>
                </div>

                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-3 border-t border-slate-100 dark:border-slate-800">
                  <div className="text-xs text-slate-500 dark:text-slate-400 truncate">
                    <span>{ilan.eklenme_tarihi}</span>
                    <span aria-hidden="true"> · </span>
                    <span>
                      {ilan.bildirim_gonderildi_mi ? 'Telegram iletildi' : 'Telegram beklemede'}
                    </span>
                  </div>

                  <a
                    href={ilan.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center justify-center gap-1.5 min-h-[44px] px-4 rounded-xl bg-slate-900 dark:bg-sky-600 hover:bg-slate-800 dark:hover:bg-sky-500 text-sm font-medium text-white active:scale-[0.98] transition whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600"
                  >
                    <span>İlana Git</span>
                    <ExternalLink className="h-4 w-4" aria-hidden="true" />
                  </a>
                </div>
              </article>
            );
          })}
        </section>
      )}
    </div>
  );
}
