"""backend/main.py, backend/database.py (DATABASE_URL) ve backend/bridge.py için birim testleri."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from backend import database as db
from backend.bridge import istek_isle
from backend.main import (
    env_ayarlarini_guncelle,
    env_durumu_oku,
    frontend_dosya_yolu_coz,
    gemini_baglantisini_test_et,
    ilanlari_filtrele_ve_sirala,
    imap_baglantisini_test_et,
    sonraki_saat_basi_hesapla,
)


class TestMainHelpersAndBridge(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "api_test.db"
        self.env_path = Path(self._tmp.name) / ".env"
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_database_url_cozumleme(self) -> None:
        self.assertEqual(
            db._sqlite_yolu_cozumle("sqlite:////var/data/ilan_takip.db"),
            Path("/var/data/ilan_takip.db"),
        )
        self.assertEqual(
            db._sqlite_yolu_cozumle("sqlite:///data/yerel.db"),
            Path("data/yerel.db"),
        )
        self.assertEqual(db._sqlite_yolu_cozumle(":memory:"), Path(":memory:"))
        self.assertEqual(db._sqlite_yolu_cozumle("sqlite:///:memory:"), Path(":memory:"))
        with self.assertRaises(ValueError):
            db._sqlite_yolu_cozumle("postgresql://user:pass@host/db")

    def test_env_maskeleme_ve_guvenli_imap_guncelleme(self) -> None:
        self.env_path.write_text(
            "\n".join(
                [
                    "GEMINI_API_KEY=TestSecretKeyValue12345",
                    "TELEGRAM_BOT_TOKEN=123456:ABCDEF",
                    "TELEGRAM_CHAT_ID=987654321",
                    "IMAP_HOST=imap.gmail.com",
                    "IMAP_PORT=993",
                    "IMAP_FOLDER=INBOX",
                    "IMAP_EMAIL=ornek.kullanici@gmail.com",
                    "IMAP_APP_PASSWORD=gizli-uygulama-sifresi",
                    "IMAP_MARK_SEEN=false",
                    "IMAP_LOOKBACK_DAYS=3",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        durum = env_durumu_oku(self.env_path)
        self.assertEqual(durum["veri_kaynagi_modu"], "imap")
        self.assertTrue(durum["gemini_api_key_tanimli"])
        self.assertTrue(durum["telegram_bot_token_tanimli"])
        self.assertTrue(durum["telegram_chat_id_tanimli"])
        self.assertTrue(durum["gmail_yapilandirildi"])
        self.assertNotIn("TestSecretKeyValue12345", str(durum))
        self.assertNotIn("123456:ABCDEF", str(durum))
        self.assertNotIn("gizli-uygulama-sifresi", str(durum))
        self.assertIn("@gmail.com", durum["imap_email_maskeli"])

        # Gizli anahtar güncellemesi reddedilmeli
        with self.assertRaises(ValueError):
            env_ayarlarini_guncelle({"GEMINI_API_KEY": "yeni"}, self.env_path)

        # Gizli olmayan IMAP ayarları güncellenirken gizli satırlar korunmalı
        guncel = env_ayarlarini_guncelle(
            {
                "IMAP_FOLDER": "IlanBildirimleri",
                "IMAP_LOOKBACK_DAYS": 5,
                "IMAP_MARK_SEEN": True,
            },
            self.env_path,
        )
        self.assertEqual(guncel["imap_folder"], "IlanBildirimleri")
        self.assertEqual(guncel["imap_lookback_days"], 5)
        self.assertTrue(guncel["imap_mark_seen"])
        ham_metin = self.env_path.read_text(encoding="utf-8")
        self.assertIn("GEMINI_API_KEY=TestSecretKeyValue12345", ham_metin)
        self.assertIn("TELEGRAM_BOT_TOKEN=123456:ABCDEF", ham_metin)
        self.assertIn("IMAP_APP_PASSWORD=gizli-uygulama-sifresi", ham_metin)

    def test_frontend_dist_statik_ve_spa_fallback_cozumu(self) -> None:
        dist_dir = Path(self._tmp.name) / "dist"
        (dist_dir / "assets").mkdir(parents=True)
        index_file = dist_dir / "index.html"
        js_file = dist_dir / "assets" / "app.js"
        index_file.write_text("<html><body>OK</body></html>", encoding="utf-8")
        js_file.write_text("console.log('ok');", encoding="utf-8")

        self.assertEqual(frontend_dosya_yolu_coz("", dist_dir), index_file.resolve())
        self.assertEqual(frontend_dosya_yolu_coz("assets/app.js", dist_dir), js_file.resolve())
        self.assertEqual(frontend_dosya_yolu_coz("kriterler/duzenle", dist_dir), index_file.resolve())
        # Path traversal girişimi dist dışına çıkamaz
        self.assertIsNone(frontend_dosya_yolu_coz("../.env", dist_dir))

    def test_sonraki_saat_basi_hesaplama(self) -> None:
        ornek_an = datetime(2026, 5, 10, 14, 37, 22, tzinfo=ZoneInfo("Europe/Istanbul"))
        sonraki = sonraki_saat_basi_hesapla(simdi=ornek_an, tz_adi="Europe/Istanbul")
        self.assertTrue(sonraki.startswith("2026-05-10T15:00:00"))

    def test_bridge_kriter_crud_ve_ilan_filtreleme(self) -> None:
        status, olusan = istek_isle(
            "kriter_ekle",
            {
                "kategori": "konut",
                "site_adi": "sahibinden",
                "arama_url": "https://www.sahibinden.com/satilik-daire/istanbul-kadikoy",
                "konum": "İstanbul / Kadıköy",
                "maks_fiyat": 6500000,
                "ozellikler": {"oda_sayisi": "3+1", "min_m2": 100},
                "aktif_mi": True,
            },
            db_path=self.db_path,
        )
        self.assertEqual(status, 201)
        kriter_id = olusan["kriter"]["id"]

        # Güncelleme
        status, guncel = istek_isle(
            "kriter_guncelle",
            {
                "kriter_id": kriter_id,
                "kategori": "konut",
                "site_adi": "hepsiemlak",
                "arama_url": "https://www.hepsiemlak.com/kadikoy-satilik",
                "konum": "İstanbul / Kadıköy",
                "maks_fiyat": 6100000,
                "ozellikler": {"oda_sayisi": "2+1"},
                "aktif_mi": True,
            },
            db_path=self.db_path,
        )
        self.assertEqual(status, 200)
        self.assertEqual(guncel["kriter"]["site_adi"], "hepsiemlak")
        self.assertEqual(guncel["kriter"]["maks_fiyat"], 6100000.0)

        # İlan + Analiz kaydı ve filtreleme
        db.ilan_ekle(
            ilan_no="HE-5501",
            kriter_id=kriter_id,
            site_adi="hepsiemlak",
            baslik="Moda Merkezi 2+1 Yatırımlık Fırsat",
            fiyat=5200000,
            konum="İstanbul / Kadıköy",
            url="https://www.hepsiemlak.com/ilan/5501",
            metrekare_veya_km=95,
            yil=2018,
            db_path=self.db_path,
        )
        db.analiz_kaydet(
            ilan_no="HE-5501",
            emsal_ortalama_fiyat=6050000,
            fark_yuzdesi=-14.05,
            firsat_skoru=9,
            durum="FIRSAT",
            ai_yorumu="Emsal ortalamasının %14 altında güçlü fırsat.",
            db_path=self.db_path,
        )

        status, liste = istek_isle(
            "ilanlar_listele",
            {"durum": "FIRSAT", "min_skor": 7, "arama": "Moda", "siralama": "skor"},
            db_path=self.db_path,
        )
        self.assertEqual(status, 200)
        self.assertEqual(liste["toplam"], 1)
        self.assertEqual(liste["ilanlar"][0]["ilan_no"], "HE-5501")

        # Durum pasife alma ve silme
        status, pasif = istek_isle(
            "kriter_durum",
            {"kriter_id": kriter_id, "aktif_mi": False},
            db_path=self.db_path,
        )
        self.assertEqual(status, 200)
        self.assertFalse(pasif["kriter"]["aktif_mi"])

        status, silinen = istek_isle(
            "kriter_sil",
            {"kriter_id": kriter_id},
            db_path=self.db_path,
        )
        self.assertEqual(status, 200)
        self.assertEqual(silinen["silinen_id"], kriter_id)

    def test_ilanlari_siralama_indirim_ve_skor(self) -> None:
        kayitlar = [
            {"ilan_no": "1", "fiyat": 4000000, "firsat_skoru": 6, "fark_yuzdesi": -3.0},
            {"ilan_no": "2", "fiyat": 3500000, "firsat_skoru": 9, "fark_yuzdesi": -16.5},
            {"ilan_no": "3", "fiyat": 5000000, "firsat_skoru": None, "fark_yuzdesi": None},
        ]
        en_yuksek_skor = ilanlari_filtrele_ve_sirala(kayitlar, siralama="skor")
        self.assertEqual([x["ilan_no"] for x in en_yuksek_skor], ["2", "1", "3"])

        en_buyuk_indirim = ilanlari_filtrele_ve_sirala(kayitlar, siralama="indirim")
        self.assertEqual([x["ilan_no"] for x in en_buyuk_indirim], ["2", "1", "3"])

    def test_imap_ve_gemini_eksik_bilgi_dogrulama(self) -> None:
        self.env_path.write_text("IMAP_HOST=imap.gmail.com\nIMAP_PORT=993\n", encoding="utf-8")
        ok_imap, msg_imap = imap_baglantisini_test_et(env_path=self.env_path, imap_email="test@gmail.com")
        self.assertFalse(ok_imap)
        self.assertIn("IMAP_APP_PASSWORD", msg_imap)

        ok_gem, msg_gem = gemini_baglantisini_test_et(env_path=self.env_path)
        if not ok_gem:
            self.assertTrue("GEMINI_API_KEY" in msg_gem or "Gemini API" in msg_gem)


if __name__ == "__main__":
    unittest.main(verbosity=2)
