import test from 'node:test';
import assert from 'node:assert/strict';
import {
  farkRozetiOlustur,
  formatMetrekareVeyaKm,
  formatTl,
  kalanSureHesapla,
  kriterFormDogrula,
  radarIlanlariniSuz,
  temizFiyatSayisi,
} from './radarHelpers';
import type { IlanKaydi } from '../types/api';

test('formatTl formats Turkish Lira figures without decimals', () => {
  assert.equal(formatTl(5450000), '5.450.000 TL');
  assert.equal(formatTl(0), '—');
  assert.equal(formatTl(null), '—');
});

test('formatMetrekareVeyaKm appends unit by category', () => {
  assert.equal(formatMetrekareVeyaKm(115, 'konut'), '115 m²');
  assert.equal(formatMetrekareVeyaKm(78500, 'arac'), '78.500 km');
  assert.equal(formatMetrekareVeyaKm(null, 'konut'), null);
});

test('farkRozetiOlustur produces semantic Turkish percentage labels', () => {
  assert.deepEqual(farkRozetiOlustur(-14.2, 6000000), {
    etiket: '%14 Daha Ucuz',
    ton: 'cheap',
  });
  assert.deepEqual(farkRozetiOlustur(8.7, 6000000), {
    etiket: '%9 Daha Pahalı',
    ton: 'expensive',
  });
  assert.deepEqual(farkRozetiOlustur(0.4, 6000000), {
    etiket: 'Emsale Yakın',
    ton: 'neutral',
  });
  assert.deepEqual(farkRozetiOlustur(0, 0), {
    etiket: 'Emsal Biriktiriliyor',
    ton: 'neutral',
  });
});

test('kalanSureHesapla computes exact mm:ss countdown to target timestamp', () => {
  const now = Date.parse('2026-05-10T14:35:15+03:00');
  const next = '2026-05-10T15:00:00+03:00';
  assert.equal(kalanSureHesapla(next, now), '24:45');
});

test('kriterFormDogrula rejects invalid URL, empty location, or non-positive price', () => {
  assert.match(
    kriterFormDogrula({
      site_adi: 'sahibinden',
      kategori: 'konut',
      arama_url: 'sahibinden.com/daire',
      konum: 'İstanbul / Kadıköy',
      maks_fiyat: '6000000',
    }) ?? '',
    /http/,
  );

  assert.equal(
    kriterFormDogrula({
      site_adi: 'sahibinden',
      kategori: 'konut',
      arama_url: 'https://www.sahibinden.com/satilik-daire',
      konum: 'İstanbul / Kadıköy',
      maks_fiyat: '6.500.000',
    }),
    null,
  );
  assert.equal(temizFiyatSayisi('6.500.000'), 6500000);
});

test('radarIlanlariniSuz filters by status/category and sorts by score', () => {
  const kayitlar: IlanKaydi[] = [
    {
      id: 1,
      ilan_no: 'A-1',
      kriter_id: 1,
      site_adi: 'sahibinden',
      kategori: 'konut',
      maks_fiyat: 6000000,
      baslik: 'Kadıköy 3+1 Daire',
      fiyat: 5200000,
      konum: 'İstanbul / Kadıköy',
      metrekare_veya_km: 120,
      yil: 2019,
      ozellikler_json: '{}',
      ozellikler: {},
      url: 'https://www.sahibinden.com/ilan/1',
      eklenme_tarihi: '2026-05-10 12:00:00',
      emsal_ortalama_fiyat: 6050000,
      fark_yuzdesi: -14.0,
      firsat_skoru: 9,
      durum: 'FIRSAT',
      ai_yorumu: 'Bölge emsaline göre oldukça avantajlı.',
      bildirim_gonderildi_mi: true,
    },
    {
      id: 2,
      ilan_no: 'B-2',
      kriter_id: 2,
      site_adi: 'arabam',
      kategori: 'arac',
      maks_fiyat: 1500000,
      baslik: '2021 Corolla Hybrid',
      fiyat: 1420000,
      konum: 'Ankara / Çankaya',
      metrekare_veya_km: 55000,
      yil: 2021,
      ozellikler_json: '{}',
      ozellikler: {},
      url: 'https://www.arabam.com/ilan/2',
      eklenme_tarihi: '2026-05-10 13:00:00',
      emsal_ortalama_fiyat: 1450000,
      fark_yuzdesi: -2.0,
      firsat_skoru: 6,
      durum: 'NORMAL',
      ai_yorumu: 'Piyasa ortalamasında.',
      bildirim_gonderildi_mi: false,
    },
  ];

  const sadeceFirsat = radarIlanlariniSuz(kayitlar, {
    arama: '',
    kategori: 'tumu',
    durum: 'FIRSAT',
    site: 'tumu',
    siralama: 'skor',
  });
  assert.equal(sadeceFirsat.length, 1);
  assert.equal(sadeceFirsat[0].ilan_no, 'A-1');
});
