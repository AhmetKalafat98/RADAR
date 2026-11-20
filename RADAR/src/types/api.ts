export type SiteAdi = 'sahibinden' | 'hepsiemlak' | 'emlakjet' | 'arabam';
export type KategoriTipi = 'konut' | 'arac';
export type AnalizDurumu = 'FIRSAT' | 'NORMAL' | 'PAHALI';

export interface AramaKriteri {
  id: number;
  kategori: KategoriTipi;
  site_adi: SiteAdi;
  arama_url: string;
  konum: string;
  maks_fiyat: number;
  ozellikler_json: string;
  ozellikler: Record<string, string | number | boolean | null | undefined>;
  aktif_mi: boolean;
}

export interface KriterFormVerisi {
  kategori: KategoriTipi;
  site_adi: SiteAdi;
  arama_url: string;
  konum: string;
  maks_fiyat: number;
  ozellikler: Record<string, string | number>;
  aktif_mi: boolean;
}

export interface IlanKaydi {
  id: number;
  ilan_no: string;
  kriter_id: number;
  site_adi: SiteAdi;
  kategori: KategoriTipi;
  maks_fiyat: number;
  baslik: string;
  fiyat: number;
  konum: string;
  metrekare_veya_km: number | null;
  yil: number | null;
  ozellikler_json: string;
  ozellikler: Record<string, unknown>;
  url: string;
  eklenme_tarihi: string;
  emsal_ortalama_fiyat: number | null;
  fark_yuzdesi: number | null;
  firsat_skoru: number | null;
  durum: AnalizDurumu | null;
  ai_yorumu: string | null;
  bildirim_gonderildi_mi: boolean | null;
}

export interface TaramaRaporuOzeti {
  baslangic_zamani: string;
  bitis_zamani: string;
  tetikleme_tipi: string;
  taranan_kriter_sayisi: number;
  bulunan_ham_ilan_sayisi: number;
  mukerrer_atlanan_sayisi: number;
  yeni_kaydedilen_sayisi: number;
  fiyat_limiti_ustunde_sayisi: number;
  ai_asamasina_aktarilan_sayisi: number;
  hata_sayisi: number;
  hatalar: string[];
  ai_aday_ilan_nolari: string[];
}

export interface SistemDurumu {
  aktif_kriter_sayisi: number;
  toplam_ilan_sayisi: number;
  firsat_sayisi: number;
  bildirim_gonderilen_sayisi: number;
  veri_kaynagi_modu?: string;
  zamanlayici_aktif: boolean;
  tarama_calisiyor: boolean;
  sonraki_tarama_zamani: string;
  sunucu_zamani: string;
  son_rapor: TaramaRaporuOzeti | null;
}

export interface AyarDurumu {
  env_dosyasi_mevcut: boolean;
  env_dosya_yolu: string;
  veri_kaynagi_modu: 'imap';
  db_path_aktif: string;
  database_url_tanimli: boolean;
  gemini_api_key_tanimli: boolean;
  telegram_bot_token_tanimli: boolean;
  telegram_chat_id_tanimli: boolean;
  imap_app_password_tanimli: boolean;
  gmail_yapilandirildi: boolean;
  imap_email_maskeli: string;
  imap_email: string;
  imap_host: string;
  imap_port: number;
  imap_folder: string;
  imap_mark_seen: boolean;
  imap_lookback_days: number;
  tz: string;
}

export interface AyarGuncelleVerisi {
  imap_host?: string;
  imap_port?: number;
  imap_folder?: string;
  imap_email?: string;
  imap_mark_seen?: boolean;
  imap_lookback_days?: number;
  tz?: string;
}
