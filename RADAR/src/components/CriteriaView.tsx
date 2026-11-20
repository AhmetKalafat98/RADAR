import { useState, type FormEvent } from 'react';
import {
  ExternalLink,
  Pause,
  Pencil,
  Play,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import type {
  AramaKriteri,
  KategoriTipi,
  KriterFormVerisi,
  SiteAdi,
} from '../types/api';
import {
  formatTl,
  KATEGORI_ETIKETLERI,
  kriterFormDogrula,
  SITE_ETIKETLERI,
  temizFiyatSayisi,
} from '../utils/radarHelpers';

interface CriteriaViewProps {
  kriterler: AramaKriteri[];
  yukleniyor: boolean;
  taramaCalisiyor: boolean;
  onCreate: (payload: KriterFormVerisi) => Promise<void>;
  onUpdate: (kriterId: number, payload: KriterFormVerisi) => Promise<void>;
  onToggleAktif: (kriterId: number, aktifMi: boolean) => Promise<void>;
  onDelete: (kriterId: number) => Promise<void>;
  onScanSingle: (kriterId: number) => Promise<void>;
}

interface FormState {
  site_adi: SiteAdi;
  kategori: KategoriTipi;
  arama_url: string;
  konum: string;
  maks_fiyat: string;
  aktif_mi: boolean;
  oda_sayisi: string;
  min_m2: string;
  maks_bina_yasi: string;
  kat_tercihi: string;
  marka_model: string;
  maks_km: string;
  min_yil: string;
  paket_hasar: string;
}

const BOS_FORM: FormState = {
  site_adi: 'sahibinden',
  kategori: 'konut',
  arama_url: '',
  konum: '',
  maks_fiyat: '',
  aktif_mi: true,
  oda_sayisi: '',
  min_m2: '',
  maks_bina_yasi: '',
  kat_tercihi: '',
  marka_model: '',
  maks_km: '',
  min_yil: '',
  paket_hasar: '',
};

function kriterdenForma(kriter: AramaKriteri): FormState {
  const oz = kriter.ozellikler ?? {};
  return {
    site_adi: kriter.site_adi,
    kategori: kriter.kategori,
    arama_url: kriter.arama_url,
    konum: kriter.konum,
    maks_fiyat: String(Math.round(kriter.maks_fiyat)),
    aktif_mi: kriter.aktif_mi,
    oda_sayisi: String(oz.oda_sayisi ?? ''),
    min_m2: String(oz.min_m2 ?? ''),
    maks_bina_yasi: String(oz.maks_bina_yasi ?? ''),
    kat_tercihi: String(oz.kat_tercihi ?? ''),
    marka_model: String(oz.marka_model ?? ''),
    maks_km: String(oz.maks_km ?? ''),
    min_yil: String(oz.min_yil ?? ''),
    paket_hasar: String(oz.paket_hasar ?? ''),
  };
}

function formdanOzellikler(form: FormState): Record<string, string | number> {
  const sonuc: Record<string, string | number> = {};
  if (form.kategori === 'konut') {
    if (form.oda_sayisi.trim()) sonuc.oda_sayisi = form.oda_sayisi.trim();
    if (form.min_m2.trim() && Number(form.min_m2) > 0) sonuc.min_m2 = Number(form.min_m2);
    if (form.maks_bina_yasi.trim() && Number(form.maks_bina_yasi) >= 0) {
      sonuc.maks_bina_yasi = Number(form.maks_bina_yasi);
    }
    if (form.kat_tercihi.trim()) sonuc.kat_tercihi = form.kat_tercihi.trim();
  } else {
    if (form.marka_model.trim()) sonuc.marka_model = form.marka_model.trim();
    if (form.maks_km.trim() && Number(form.maks_km) > 0) sonuc.maks_km = Number(form.maks_km);
    if (form.min_yil.trim() && Number(form.min_yil) >= 1980) sonuc.min_yil = Number(form.min_yil);
    if (form.paket_hasar.trim()) sonuc.paket_hasar = form.paket_hasar.trim();
  }
  return sonuc;
}

function ozellikMetinleri(kriter: AramaKriteri): string[] {
  const oz = kriter.ozellikler ?? {};
  const etiketler: string[] = [];
  if (oz.oda_sayisi) etiketler.push(String(oz.oda_sayisi));
  if (oz.min_m2) etiketler.push(`Min ${oz.min_m2} m²`);
  if (oz.maks_bina_yasi !== undefined && oz.maks_bina_yasi !== '') {
    etiketler.push(`Maks ${oz.maks_bina_yasi} yaş`);
  }
  if (oz.kat_tercihi) etiketler.push(String(oz.kat_tercihi));
  if (oz.marka_model) etiketler.push(String(oz.marka_model));
  if (oz.maks_km) {
    etiketler.push(
      `Maks ${new Intl.NumberFormat('tr-TR').format(Number(oz.maks_km))} km`,
    );
  }
  if (oz.min_yil) etiketler.push(`${oz.min_yil}+ model`);
  if (oz.paket_hasar) etiketler.push(String(oz.paket_hasar));
  return etiketler;
}

export function CriteriaView({
  kriterler,
  yukleniyor,
  taramaCalisiyor,
  onCreate,
  onUpdate,
  onToggleAktif,
  onDelete,
  onScanSingle,
}: CriteriaViewProps) {
  const [form, setForm] = useState<FormState>(BOS_FORM);
  const [duzenlenenId, setDuzenlenenId] = useState<number | null>(null);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [formHata, setFormHata] = useState<string | null>(null);
  const [formBasari, setFormBasari] = useState<string | null>(null);
  const [silOnayId, setSilOnayId] = useState<number | null>(null);

  const onizlemeFiyat = temizFiyatSayisi(form.maks_fiyat);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setFormHata(null);
    setFormBasari(null);

    const dogrulamaHatasi = kriterFormDogrula({
      site_adi: form.site_adi,
      kategori: form.kategori,
      arama_url: form.arama_url,
      konum: form.konum,
      maks_fiyat: form.maks_fiyat,
    });
    if (dogrulamaHatasi) {
      setFormHata(dogrulamaHatasi);
      return;
    }

    const payload: KriterFormVerisi = {
      site_adi: form.site_adi,
      kategori: form.kategori,
      arama_url: form.arama_url.trim(),
      konum: form.konum.trim(),
      maks_fiyat: temizFiyatSayisi(form.maks_fiyat),
      ozellikler: formdanOzellikler(form),
      aktif_mi: form.aktif_mi,
    };

    setKaydediliyor(true);
    try {
      if (duzenlenenId !== null) {
        await onUpdate(duzenlenenId, payload);
        setFormBasari(`Kriter #${duzenlenenId} güncellendi.`);
        setDuzenlenenId(null);
      } else {
        await onCreate(payload);
        setFormBasari('Yeni arama kriteri SQLite veritabanına eklendi.');
      }
      setForm(BOS_FORM);
    } catch (err) {
      setFormHata(err instanceof Error ? err.message : 'Kriter kaydedilemedi.');
    } finally {
      setKaydediliyor(false);
    }
  };

  const handleEditStart = (kriter: AramaKriteri) => {
    setDuzenlenenId(kriter.id);
    setForm(kriterdenForma(kriter));
    setFormHata(null);
    setFormBasari(null);
    setSilOnayId(null);
    if (typeof window !== 'undefined') {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const handleCancelEdit = () => {
    setDuzenlenenId(null);
    setForm(BOS_FORM);
    setFormHata(null);
  };

  return (
    <div className="space-y-6 sm:space-y-8">
      <section className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
          <span>SQLite · arama_kriterleri</span>
          <span aria-hidden="true">·</span>
          <span className="font-mono tabular-nums">{kriterler.length} kayıtlı kriter</span>
        </div>
        <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-50">
          Kriter Yönetimi
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400 max-w-2xl leading-relaxed">
          İlan sitelerinde filtrelediğiniz arama adreslerini, bölgeyi ve maksimum fiyat sınırını
          tanımlayın. Saatlik zamanlayıcı yalnızca aktif kriterleri tarar.
        </p>
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 sm:gap-6 items-start">
        <section
          aria-labelledby="kriter-form-baslik"
          className="xl:col-span-5 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 sm:p-6 space-y-5"
        >
          <div className="flex items-center justify-between gap-3">
            <h2
              id="kriter-form-baslik"
              className="text-base font-semibold text-slate-900 dark:text-slate-50"
            >
              {duzenlenenId !== null
                ? `Kriter #${duzenlenenId} Düzenle`
                : 'Yeni Takip Kriteri Ekle'}
            </h2>
            {duzenlenenId !== null && (
              <button
                type="button"
                onClick={handleCancelEdit}
                className="min-h-[44px] px-3 text-xs sm:text-sm font-medium text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100"
              >
                Vazgeç
              </button>
            )}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label
                  htmlFor="kriter-site"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Site Seçimi
                </label>
                <select
                  id="kriter-site"
                  value={form.site_adi}
                  onChange={(e) => {
                    const secilen = e.target.value as SiteAdi;
                    setForm((prev) => ({
                      ...prev,
                      site_adi: secilen,
                      kategori: secilen === 'arabam' ? 'arac' : prev.kategori,
                    }));
                  }}
                  className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 focus:border-sky-600 focus:outline-none"
                >
                  <option value="sahibinden">Sahibinden</option>
                  <option value="hepsiemlak">Hepsiemlak</option>
                  <option value="emlakjet">Emlakjet</option>
                  <option value="arabam">Arabam.com</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <span className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Kategori
                </span>
                <div
                  role="group"
                  aria-label="Kategori seçimi"
                  className="grid grid-cols-2 gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-xl"
                >
                  {(['konut', 'arac'] as const).map((kat) => (
                    <button
                      key={kat}
                      type="button"
                      onClick={() => setForm((prev) => ({ ...prev, kategori: kat }))}
                      className={`min-h-[38px] text-xs sm:text-sm font-medium rounded-lg transition-colors ${
                        form.kategori === kat
                          ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-50 shadow-xs'
                          : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
                      }`}
                    >
                      {KATEGORI_ETIKETLERI[kat]}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="kriter-url"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Arama URL&apos;si
              </label>
              <input
                id="kriter-url"
                type="url"
                required
                value={form.arama_url}
                onChange={(e) => setForm((prev) => ({ ...prev, arama_url: e.target.value }))}
                placeholder="https://www.sahibinden.com/satilik-daire/istanbul-kadikoy"
                className="w-full min-h-[44px] px-3.5 text-base sm:text-xs font-mono bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:border-sky-600 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label
                  htmlFor="kriter-konum"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Konum (İl / İlçe)
                </label>
                <input
                  id="kriter-konum"
                  type="text"
                  required
                  value={form.konum}
                  onChange={(e) => setForm((prev) => ({ ...prev, konum: e.target.value }))}
                  placeholder="İstanbul / Kadıköy"
                  className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:border-sky-600 focus:outline-none"
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="kriter-fiyat"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Maksimum Fiyat (TL)
                </label>
                <input
                  id="kriter-fiyat"
                  type="text"
                  inputMode="numeric"
                  required
                  value={form.maks_fiyat}
                  onChange={(e) => setForm((prev) => ({ ...prev, maks_fiyat: e.target.value }))}
                  placeholder="6500000"
                  className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:border-sky-600 focus:outline-none font-mono tabular-nums"
                />
                {Number.isFinite(onizlemeFiyat) && onizlemeFiyat > 0 && (
                  <p className="text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">
                    Üst sınır: {formatTl(onizlemeFiyat)}
                  </p>
                )}
              </div>
            </div>

            <div className="pt-2 border-t border-slate-100 dark:border-slate-800 space-y-3">
              <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                İstenen Özellikler ({form.kategori === 'konut' ? 'Konut' : 'Araç'})
              </p>

              {form.kategori === 'konut' ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label
                      htmlFor="oz-oda"
                      className="block text-xs text-slate-600 dark:text-slate-400"
                    >
                      Oda Sayısı
                    </label>
                    <input
                      id="oz-oda"
                      type="text"
                      value={form.oda_sayisi}
                      onChange={(e) => setForm((prev) => ({ ...prev, oda_sayisi: e.target.value }))}
                      placeholder="3+1 veya 2+1"
                      className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 focus:border-sky-600 focus:outline-none"
                    />
                  </div>
                  <div className="space-y-1">
                    <label
                      htmlFor="oz-m2"
                      className="block text-xs text-slate-600 dark:text-slate-400"
                    >
                      Minimum m²
                    </label>
                    <input
                      id="oz-m2"
                      type="number"
                      inputMode="numeric"
                      min={0}
                      value={form.min_m2}
                      onChange={(e) => setForm((prev) => ({ ...prev, min_m2: e.target.value }))}
                      placeholder="100"
                      className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 font-mono tabular-nums focus:border-sky-600 focus:outline-none"
                    />
                  </div>
                  <div className="space-y-1">
                    <label
                      htmlFor="oz-yas"
                      className="block text-xs text-slate-600 dark:text-slate-400"
                    >
                      Maks. Bina Yaşı
                    </label>
                    <input
                      id="oz-yas"
                      type="number"
                      inputMode="numeric"
                      min={0}
                      value={form.maks_bina_yasi}
                      onChange={(e) =>
                        setForm((prev) => ({ ...prev, maks_bina_yasi: e.target.value }))
                      }
                      placeholder="10"
                      className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 font-mono tabular-nums focus:border-sky-600 focus:outline-none"
                    />
                  </div>
                  <div className="space-y-1">
                    <label
                      htmlFor="oz-kat"
                      className="block text-xs text-slate-600 dark:text-slate-400"
                    >
                      Kat Tercihi
                    </label>
                    <input
                      id="oz-kat"
                      type="text"
                      value={form.kat_tercihi}
                      onChange={(e) =>
                        setForm((prev) => ({ ...prev, kat_tercihi: e.target.value }))
                      }
                      placeholder="Ara kat, bahçe hariç"
                      className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 focus:border-sky-600 focus:outline-none"
                    />
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label
                      htmlFor="oz-model"
                      className="block text-xs text-slate-600 dark:text-slate-400"
                    >
                      Marka / Model
                    </label>
                    <input
                      id="oz-model"
                      type="text"
                      value={form.marka_model}
                      onChange={(e) =>
                        setForm((prev) => ({ ...prev, marka_model: e.target.value }))
                      }
                      placeholder="Toyota Corolla Hybrid"
                      className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 focus:border-sky-600 focus:outline-none"
                    />
                  </div>
                  <div className="space-y-1">
                    <label
                      htmlFor="oz-km"
                      className="block text-xs text-slate-600 dark:text-slate-400"
                    >
                      Maksimum Km
                    </label>
                    <input
                      id="oz-km"
                      type="number"
                      inputMode="numeric"
                      min={0}
                      value={form.maks_km}
                      onChange={(e) => setForm((prev) => ({ ...prev, maks_km: e.target.value }))}
                      placeholder="120000"
                      className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 font-mono tabular-nums focus:border-sky-600 focus:outline-none"
                    />
                  </div>
                  <div className="space-y-1">
                    <label
                      htmlFor="oz-yil"
                      className="block text-xs text-slate-600 dark:text-slate-400"
                    >
                      Minimum Model Yılı
                    </label>
                    <input
                      id="oz-yil"
                      type="number"
                      inputMode="numeric"
                      min={1980}
                      max={2030}
                      value={form.min_yil}
                      onChange={(e) => setForm((prev) => ({ ...prev, min_yil: e.target.value }))}
                      placeholder="2020"
                      className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 font-mono tabular-nums focus:border-sky-600 focus:outline-none"
                    />
                  </div>
                  <div className="space-y-1">
                    <label
                      htmlFor="oz-paket"
                      className="block text-xs text-slate-600 dark:text-slate-400"
                    >
                      Paket / Hasar Notu
                    </label>
                    <input
                      id="oz-paket"
                      type="text"
                      value={form.paket_hasar}
                      onChange={(e) =>
                        setForm((prev) => ({ ...prev, paket_hasar: e.target.value }))
                      }
                      placeholder="Boyasız, ağır hasarsız"
                      className="w-full min-h-[44px] px-3.5 text-base sm:text-sm bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-xl text-slate-900 dark:text-slate-100 focus:border-sky-600 focus:outline-none"
                    />
                  </div>
                </div>
              )}
            </div>

            <label className="flex items-center gap-3 min-h-[44px] text-sm text-slate-700 dark:text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={form.aktif_mi}
                onChange={(e) => setForm((prev) => ({ ...prev, aktif_mi: e.target.checked }))}
                className="h-5 w-5 rounded border-slate-300 dark:border-slate-600 text-sky-600 focus:ring-sky-600 shrink-0"
              />
              <span>Saatlik otomatik taramaya dahil et</span>
            </label>

            {formHata && (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 dark:border-rose-900 bg-rose-50 dark:bg-rose-950/50 px-4 py-3 text-xs text-rose-700 dark:text-rose-300"
              >
                {formHata}
              </div>
            )}

            {formBasari && (
              <div
                role="status"
                className="rounded-xl border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/50 px-4 py-3 text-xs text-emerald-700 dark:text-emerald-300"
              >
                {formBasari}
              </div>
            )}

            <div className="flex items-center gap-2.5 pt-1">
              <button
                type="submit"
                disabled={kaydediliyor}
                className="flex-1 min-h-[48px] px-5 rounded-xl bg-slate-900 dark:bg-sky-600 hover:bg-slate-800 dark:hover:bg-sky-500 disabled:opacity-60 text-sm font-medium text-white active:scale-[0.99] transition whitespace-nowrap"
              >
                {kaydediliyor
                  ? 'Kaydediliyor...'
                  : duzenlenenId !== null
                    ? 'Değişiklikleri Kaydet'
                    : 'Kriteri Kaydet'}
              </button>
              {duzenlenenId !== null && (
                <button
                  type="button"
                  onClick={handleCancelEdit}
                  className="min-h-[48px] px-4 rounded-xl border border-slate-300 dark:border-slate-700 text-sm font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
                >
                  İptal
                </button>
              )}
            </div>
          </form>
        </section>

        <section
          aria-labelledby="aktif-takipler-baslik"
          className="xl:col-span-7 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden"
        >
          <div className="px-5 sm:px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3">
            <div>
              <h2
                id="aktif-takipler-baslik"
                className="text-base font-semibold text-slate-900 dark:text-slate-50"
              >
                Aktif Takipler Listesi
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                Kayıtlı kriterleri düzenleyebilir, duraklatabilir veya tekil tarama başlatabilirsiniz.
              </p>
            </div>
            <span className="text-xs font-mono tabular-nums text-slate-500 dark:text-slate-400 shrink-0">
              {kriterler.filter((k) => k.aktif_mi).length} / {kriterler.length} aktif
            </span>
          </div>

          {yukleniyor ? (
            <div className="p-5 sm:p-6 space-y-3" aria-busy="true">
              {[1, 2].map((n) => (
                <div
                  key={n}
                  className="h-24 rounded-xl bg-slate-100 dark:bg-slate-800 animate-pulse"
                />
              ))}
            </div>
          ) : kriterler.length === 0 ? (
            <div className="px-5 sm:px-6 py-12 text-center space-y-2">
              <p className="text-sm font-medium text-slate-800 dark:text-slate-200">
                Henüz kayıtlı takip kriteri yok
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
                Formu kullanarak Sahibinden, Hepsiemlak, Emlakjet veya Arabam.com arama
                bağlantınızı ekleyin.
              </p>
            </div>
          ) : (
            <ul className="divide-y divide-slate-200 dark:divide-slate-800">
              {kriterler.map((kriter) => {
                const ozellikler = ozellikMetinleri(kriter);
                const silOnayda = silOnayId === kriter.id;

                return (
                  <li key={kriter.id} className="p-5 sm:p-6 space-y-3.5">
                    <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                      <div className="space-y-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-500 dark:text-slate-400">
                          <span className="font-mono text-slate-400 dark:text-slate-500">
                            #{kriter.id}
                          </span>
                          <span className="font-semibold text-slate-800 dark:text-slate-200">
                            {SITE_ETIKETLERI[kriter.site_adi] ?? kriter.site_adi}
                          </span>
                          <span aria-hidden="true">·</span>
                          <span>{KATEGORI_ETIKETLERI[kriter.kategori]}</span>
                          <span aria-hidden="true">·</span>
                          <span
                            className={
                              kriter.aktif_mi
                                ? 'font-medium text-emerald-700 dark:text-emerald-400'
                                : 'text-slate-500 dark:text-slate-400'
                            }
                          >
                            {kriter.aktif_mi ? 'Aktif' : 'Duraklatıldı'}
                          </span>
                        </div>

                        <h3 className="text-base font-semibold text-slate-900 dark:text-slate-50">
                          {kriter.konum}
                        </h3>

                        {ozellikler.length > 0 && (
                          <p className="text-xs text-slate-600 dark:text-slate-400">
                            {ozellikler.join(' · ')}
                          </p>
                        )}

                        <a
                          href={kriter.arama_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 py-1 text-xs font-mono text-sky-700 dark:text-sky-400 hover:underline max-w-full truncate"
                        >
                          <span className="truncate">{kriter.arama_url}</span>
                          <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        </a>
                      </div>

                      <div className="sm:text-right shrink-0">
                        <p className="text-xs text-slate-500 dark:text-slate-400">Maksimum Fiyat</p>
                        <p className="text-base font-bold text-slate-900 dark:text-slate-50 font-mono tabular-nums">
                          {formatTl(kriter.maks_fiyat)}
                        </p>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => void onToggleAktif(kriter.id, !kriter.aktif_mi)}
                        className="inline-flex items-center justify-center gap-1.5 min-h-[44px] px-3.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs sm:text-sm font-medium text-slate-700 dark:text-slate-200 active:scale-[0.98] transition"
                      >
                        {kriter.aktif_mi ? (
                          <>
                            <Pause className="h-4 w-4" aria-hidden="true" />
                            Duraklat
                          </>
                        ) : (
                          <>
                            <Play className="h-4 w-4" aria-hidden="true" />
                            Aktifleştir
                          </>
                        )}
                      </button>

                      <button
                        type="button"
                        onClick={() => handleEditStart(kriter)}
                        aria-label={`Kriter #${kriter.id} düzenle`}
                        className="inline-flex items-center justify-center gap-1.5 min-h-[44px] px-3.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs sm:text-sm font-medium text-slate-700 dark:text-slate-200 active:scale-[0.98] transition"
                      >
                        <Pencil className="h-4 w-4" aria-hidden="true" />
                        Düzenle
                      </button>

                      <button
                        type="button"
                        disabled={taramaCalisiyor}
                        onClick={() => void onScanSingle(kriter.id)}
                        aria-label={`Kriter #${kriter.id} şimdi tara`}
                        className="inline-flex items-center justify-center gap-1.5 min-h-[44px] px-3.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-50 text-xs sm:text-sm font-medium text-slate-700 dark:text-slate-200 active:scale-[0.98] transition"
                      >
                        <RefreshCw className="h-4 w-4" aria-hidden="true" />
                        Tara
                      </button>

                      {silOnayda ? (
                        <div className="inline-flex items-center gap-2 ml-auto">
                          <button
                            type="button"
                            onClick={async () => {
                              await onDelete(kriter.id);
                              setSilOnayId(null);
                              if (duzenlenenId === kriter.id) {
                                handleCancelEdit();
                              }
                            }}
                            className="min-h-[44px] px-3.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-xs sm:text-sm font-medium text-white transition-colors"
                          >
                            Silmeyi Onayla
                          </button>
                          <button
                            type="button"
                            onClick={() => setSilOnayId(null)}
                            className="min-h-[44px] px-3 rounded-xl text-xs sm:text-sm text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100"
                          >
                            Vazgeç
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setSilOnayId(kriter.id)}
                          aria-label={`Kriter #${kriter.id} sil`}
                          className="inline-flex items-center justify-center gap-1.5 min-h-[44px] px-3.5 rounded-xl text-xs sm:text-sm font-medium text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/50 active:scale-[0.98] transition ml-auto"
                        >
                          <Trash2 className="h-4 w-4" aria-hidden="true" />
                          Sil
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
