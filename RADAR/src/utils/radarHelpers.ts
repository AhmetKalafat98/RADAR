import type {
  AnalizDurumu,
  IlanKaydi,
  KategoriTipi,
  SiteAdi,
} from '../types/api';

export const SITE_ETIKETLERI: Record<SiteAdi, string> = {
  sahibinden: 'Sahibinden',
  hepsiemlak: 'Hepsiemlak',
  emlakjet: 'Emlakjet',
  arabam: 'Arabam.com',
};

export const KATEGORI_ETIKETLERI: Record<KategoriTipi, string> = {
  konut: 'Konut',
  arac: 'Araç',
};

export interface FarkRozetiBilgisi {
  etiket: string;
  ton: 'cheap' | 'neutral' | 'expensive';
}

export function formatTl(tutar: number | null | undefined): string {
  if (tutar === null || tutar === undefined || !Number.isFinite(tutar) || tutar <= 0) {
    return '—';
  }
  return `${new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 0 }).format(Math.round(tutar))} TL`;
}

export function formatMetrekareVeyaKm(
  deger: number | null | undefined,
  kategori: KategoriTipi,
): string | null {
  if (deger === null || deger === undefined || !Number.isFinite(deger) || deger <= 0) {
    return null;
  }
  const bicimli = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 0 }).format(
    Math.round(deger),
  );
  return kategori === 'konut' ? `${bicimli} m²` : `${bicimli} km`;
}

export function farkRozetiOlustur(
  farkYuzdesi: number | null | undefined,
  emsalOrtalama?: number | null,
): FarkRozetiBilgisi {
  if (
    farkYuzdesi === null ||
    farkYuzdesi === undefined ||
    !Number.isFinite(farkYuzdesi) ||
    (emsalOrtalama !== undefined && emsalOrtalama !== null && emsalOrtalama <= 0)
  ) {
    return { etiket: 'Emsal Biriktiriliyor', ton: 'neutral' };
  }

  const yuvarlak = Math.round(Math.abs(farkYuzdesi));
  if (farkYuzdesi <= -1) {
    return { etiket: `%${yuvarlak} Daha Ucuz`, ton: 'cheap' };
  }
  if (farkYuzdesi >= 1) {
    return { etiket: `%${yuvarlak} Daha Pahalı`, ton: 'expensive' };
  }
  return { etiket: 'Emsale Yakın', ton: 'neutral' };
}

export function kalanSureHesapla(hedefIso: string | null | undefined, simdiMs: number = Date.now()): string {
  let hedefMs: number;
  if (hedefIso) {
    const parsed = Date.parse(hedefIso);
    if (Number.isFinite(parsed) && parsed > simdiMs) {
      hedefMs = parsed;
    } else {
      const birSonrakiSaat = new Date(simdiMs);
      birSonrakiSaat.setMinutes(0, 0, 0);
      birSonrakiSaat.setHours(birSonrakiSaat.getHours() + 1);
      hedefMs = birSonrakiSaat.getTime();
    }
  } else {
    const birSonrakiSaat = new Date(simdiMs);
    birSonrakiSaat.setMinutes(0, 0, 0);
    birSonrakiSaat.setHours(birSonrakiSaat.getHours() + 1);
    hedefMs = birSonrakiSaat.getTime();
  }

  const toplamSaniye = Math.max(0, Math.floor((hedefMs - simdiMs) / 1000));
  const saat = Math.floor(toplamSaniye / 3600);
  const dakika = Math.floor((toplamSaniye % 3600) / 60);
  const saniye = toplamSaniye % 60;

  const dk = String(dakika).padStart(2, '0');
  const sn = String(saniye).padStart(2, '0');
  if (saat > 0) {
    return `${String(saat).padStart(2, '0')}:${dk}:${sn}`;
  }
  return `${dk}:${sn}`;
}

export interface KriterFormGirdisi {
  site_adi: SiteAdi;
  kategori: KategoriTipi;
  arama_url: string;
  konum: string;
  maks_fiyat: string;
}

export function kriterFormDogrula(girdi: KriterFormGirdisi): string | null {
  const url = girdi.arama_url.trim();
  if (!url) {
    return 'Arama URL adresi zorunludur.';
  }
  if (!url.startsWith('http://') && !url.startsWith('https://')) {
    return 'Arama URL adresi http:// veya https:// ile başlamalıdır.';
  }
  if (girdi.konum.trim().length < 2) {
    return 'Lütfen geçerli bir il / ilçe konumu girin.';
  }
  const temizFiyat = Number(girdi.maks_fiyat.replace(/\./g, '').replace(/,/g, '.').trim());
  if (!Number.isFinite(temizFiyat) || temizFiyat <= 0) {
    return 'Maksimum fiyat 0 TL değerinden büyük olmalıdır.';
  }
  return null;
}

export function temizFiyatSayisi(metin: string): number {
  const temiz = metin.replace(/\./g, '').replace(/,/g, '.').trim();
  return Number(temiz);
}

export type RadarSiralama = 'yeni' | 'skor' | 'indirim' | 'fiyat_artan';

export interface RadarFiltre {
  arama: string;
  kategori: 'tumu' | KategoriTipi;
  durum: 'tumu' | AnalizDurumu;
  site: 'tumu' | SiteAdi;
  siralama: RadarSiralama;
}

export function radarIlanlariniSuz(ilanlar: IlanKaydi[], filtre: RadarFiltre): IlanKaydi[] {
  const sorgu = filtre.arama.trim().toLocaleLowerCase('tr-TR');

  const suzulmus = ilanlar.filter((ilan) => {
    if (filtre.kategori !== 'tumu' && ilan.kategori !== filtre.kategori) {
      return false;
    }
    if (filtre.durum !== 'tumu' && ilan.durum !== filtre.durum) {
      return false;
    }
    if (filtre.site !== 'tumu' && ilan.site_adi !== filtre.site) {
      return false;
    }
    if (sorgu) {
      const hedef = `${ilan.baslik} ${ilan.konum} ${ilan.ilan_no} ${ilan.ai_yorumu ?? ''}`.toLocaleLowerCase(
        'tr-TR',
      );
      if (!hedef.includes(sorgu)) {
        return false;
      }
    }
    return true;
  });

  return suzulmus.sort((a, b) => {
    if (filtre.siralama === 'skor') {
      const sa = a.firsat_skoru ?? -1;
      const sb = b.firsat_skoru ?? -1;
      if (sb !== sa) return sb - sa;
      return a.fiyat - b.fiyat;
    }
    if (filtre.siralama === 'indirim') {
      const fa = a.fark_yuzdesi ?? 9999;
      const fb = b.fark_yuzdesi ?? 9999;
      return fa - fb;
    }
    if (filtre.siralama === 'fiyat_artan') {
      return a.fiyat - b.fiyat;
    }
    return b.eklenme_tarihi.localeCompare(a.eklenme_tarihi) || b.id - a.id;
  });
}
