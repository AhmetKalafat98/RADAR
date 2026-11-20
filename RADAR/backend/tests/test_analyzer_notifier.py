"""backend/analyzer.py ve backend/notifier.py için kapsamlı birim testleri."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from backend import analyzer as anl
from backend import database as db
from backend import notifier as ntf


class TestAnalyzer(unittest.TestCase):
    """Gemini JSON doğrulaması, yetersiz emsal havuz kaydı ve konut/araç istemlerini doğrular."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "analyzer_test.db"
        db.init_db(self.db_path)

        self.konut_kriter_id = db.kriter_ekle(
            kategori="konut",
            site_adi="sahibinden",
            arama_url="https://www.sahibinden.com/satilik-daire/istanbul-kadikoy",
            konum="İstanbul / Kadıköy",
            maks_fiyat=6_500_000,
            db_path=self.db_path,
        )
        self.arac_kriter_id = db.kriter_ekle(
            kategori="arac",
            site_adi="arabam",
            arama_url="https://www.arabam.com/ikinci-el/otomobil/volkswagen-golf",
            konum="Ankara / Çankaya",
            maks_fiyat=1_500_000,
            db_path=self.db_path,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_emsal_yoksa_havuza_kaydeder_ve_analizde_belirtir(self) -> None:
        kriter = db.kriter_getir(self.konut_kriter_id, db_path=self.db_path)
        assert kriter is not None

        yeni_ilan = {
            "ilan_no": "SHB-ILK-1",
            "site_adi": "sahibinden",
            "baslik": "Kadıköy Moda 3+1 120 m² Ara Kat",
            "fiyat": 5_800_000,
            "konum": "İstanbul / Kadıköy",
            "metrekare_veya_km": 120,
            "yil": 2019,
            "ozellikler": {"kat": "3. kat", "bina_yasi": 7},
            "url": "https://www.sahibinden.com/ilan/SHB-ILK-1/detay",
        }

        analizci = anl.EmsalAnalizci(db_path=self.db_path)
        sonuc = analizci.ilan_analiz_et(ilan=yeni_ilan, kriter=kriter)

        self.assertFalse(sonuc.yeterli_emsal_var_mi)
        self.assertEqual(sonuc.emsal_sayisi, 0)
        self.assertEqual(sonuc.durum, "NORMAL")
        self.assertIn("yeterli emsal", sonuc.ai_yorumu.lower())
        self.assertTrue(db.ilan_var_mi("SHB-ILK-1", db_path=self.db_path))

    def test_konut_ve_arac_emsal_analizi_kati_json_ile_kaydedilir(self) -> None:
        # 3 adet geçmiş konut emsali ekle
        for no, fiyat, m2, yil in [
            ("K-1", 6_600_000, 120, 2018),
            ("K-2", 6_800_000, 125, 2019),
            ("K-3", 6_700_000, 122, 2020),
        ]:
            db.ilan_ekle(
                ilan_no=no,
                kriter_id=self.konut_kriter_id,
                site_adi="sahibinden",
                baslik=f"Kadıköy 3+1 {m2} m² Daire",
                fiyat=fiyat,
                konum="İstanbul / Kadıköy",
                metrekare_veya_km=m2,
                yil=yil,
                ozellikler={"kat": "4. kat", "bina_yasi": 6},
                url=f"https://www.sahibinden.com/ilan/{no}/detay",
                db_path=self.db_path,
            )

        hedef = {
            "ilan_no": "K-FIRSAT",
            "site_adi": "sahibinden",
            "baslik": "Kadıköy Acil 3+1 124 m² Ara Kat Daire",
            "fiyat": 5_500_000,
            "konum": "İstanbul / Kadıköy",
            "metrekare_veya_km": 124,
            "yil": 2019,
            "ozellikler": {"kat": "3. kat", "bina_yasi": 7},
            "url": "https://www.sahibinden.com/ilan/K-FIRSAT/detay",
        }

        yakalanan_istem: dict[str, str] = {}

        def test_gemini_fn(sistem: str, kullanici: str) -> str:
            yakalanan_istem["sistem"] = sistem
            yakalanan_istem["kullanici"] = kullanici
            return json.dumps(
                {
                    "emsal_ortalama_fiyat": 6700000.0,
                    "fark_yuzdesi": -17.91,
                    "firsat_skoru": 9,
                    "durum": "FIRSAT",
                    "ai_yorumu": (
                        "Bölge emsal ortalamasının %17.9 altında fiyatlanmış. "
                        "Metrekare birim fiyatı ve bina yaşı rakiplerine göre belirgin avantaj sunuyor."
                    ),
                },
                ensure_ascii=False,
            )

        kriter = db.kriter_getir(self.konut_kriter_id, db_path=self.db_path)
        assert kriter is not None

        analizci = anl.EmsalAnalizci(db_path=self.db_path, gemini_cagri_fn=test_gemini_fn)
        sonuc = analizci.ilan_analiz_et(ilan=hedef, kriter=kriter)

        self.assertTrue(sonuc.yeterli_emsal_var_mi)
        self.assertEqual(sonuc.emsal_sayisi, 3)
        self.assertEqual(sonuc.firsat_skoru, 9)
        self.assertEqual(sonuc.durum, "FIRSAT")
        self.assertIn("m² birim fiyatı", yakalanan_istem["sistem"])
        self.assertIn("m2_birim_fiyat_tl", yakalanan_istem["kullanici"])

        kayitli = db.ilan_getir("K-FIRSAT", db_path=self.db_path)
        assert kayitli is not None
        self.assertEqual(kayitli["firsat_skoru"], 9)
        self.assertEqual(kayitli["durum"], "FIRSAT")

    def test_gecersiz_skor_veya_bozuk_json_reddedilir(self) -> None:
        with self.assertRaises(anl.AnalizHatasi):
            anl.analiz_json_dogrula("bu-json-degil", "X-1", 5, True)

        with self.assertRaises(anl.AnalizHatasi):
            anl.analiz_json_dogrula(
                json.dumps(
                    {
                        "emsal_ortalama_fiyat": 1000000,
                        "fark_yuzdesi": -10,
                        "firsat_skoru": 15,  # 1-10 dışı geçersiz
                        "durum": "FIRSAT",
                        "ai_yorumu": "Geçersiz skor testi.",
                    }
                ),
                "X-2",
                5,
                True,
            )


class TestNotifier(unittest.TestCase):
    """Telegram bildirim eşikleri, HTML biçimlendirme ve mükerrer gönderim korumasını doğrular."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "notifier_test.db"
        db.init_db(self.db_path)

        self.kriter_id = db.kriter_ekle(
            kategori="arac",
            site_adi="arabam",
            arama_url="https://www.arabam.com/ikinci-el/otomobil/volkswagen-golf",
            konum="Ankara / Çankaya",
            maks_fiyat=1_400_000,
            db_path=self.db_path,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_bildirim_esik_kurallari(self) -> None:
        # Limit üstü fiyat -> FIRSAT olsa bile gönderilmemeli
        self.assertFalse(
            ntf.bildirim_gonderilmeli_mi(
                ilan={"fiyat": 1_550_000},
                analiz={"durum": "FIRSAT", "firsat_skoru": 9, "bildirim_gonderildi_mi": False},
                maks_fiyat=1_400_000,
            )
        )
        # Limit altı + NORMAL + skor 6 -> gönderilmemeli
        self.assertFalse(
            ntf.bildirim_gonderilmeli_mi(
                ilan={"fiyat": 1_250_000},
                analiz={"durum": "NORMAL", "firsat_skoru": 6, "bildirim_gonderildi_mi": False},
                maks_fiyat=1_400_000,
            )
        )
        # Limit altı + NORMAL + skor 7 -> gönderilmeli
        self.assertTrue(
            ntf.bildirim_gonderilmeli_mi(
                ilan={"fiyat": 1_250_000},
                analiz={"durum": "NORMAL", "firsat_skoru": 7, "bildirim_gonderildi_mi": False},
                maks_fiyat=1_400_000,
            )
        )
        # Limit altı + FIRSAT + skor 6 -> gönderilmeli
        self.assertTrue(
            ntf.bildirim_gonderilmeli_mi(
                ilan={"fiyat": 1_250_000},
                analiz={"durum": "FIRSAT", "firsat_skoru": 6, "bildirim_gonderildi_mi": False},
                maks_fiyat=1_400_000,
            )
        )

    def test_telegram_gonderim_ve_veritabani_isaretleme(self) -> None:
        db.ilan_ekle(
            ilan_no="ARB-99",
            kriter_id=self.kriter_id,
            site_adi="arabam",
            baslik="2021 VW Golf 1.5 TSI <Hatasız> & Boyasız",
            fiyat=1_290_000,
            konum="Ankara / Çankaya",
            metrekare_veya_km=52_000,
            yil=2021,
            url="https://www.arabam.com/ilan/ARB-99",
            db_path=self.db_path,
        )
        db.analiz_kaydet(
            ilan_no="ARB-99",
            emsal_ortalama_fiyat=1_460_000,
            fark_yuzdesi=-11.64,
            firsat_skoru=8,
            durum="FIRSAT",
            ai_yorumu="Düşük km ve boyasız olmasıyla emsallerinden %11.6 daha uygun.",
            bildirim_gonderildi_mi=False,
            db_path=self.db_path,
        )

        gonderilen_istekler: list[tuple[str, dict[str, Any]]] = []

        def sahte_post(url: str, payload: dict[str, Any], _timeout: float) -> tuple[int, dict[str, Any]]:
            gonderilen_istekler.append((url, payload))
            return 200, {"ok": True, "result": {"message_id": 42}}

        bildirimci = ntf.TelegramBildirimci(
            bot_token="123456:TEST_TOKEN",
            chat_id="987654321",
            db_path=self.db_path,
            http_post_fn=sahte_post,
        )

        ilk_tur = bildirimci.bekleyen_firsatlari_gonder()
        ikinci_tur = bildirimci.bekleyen_firsatlari_gonder()

        self.assertEqual(ilk_tur, 1)
        self.assertEqual(ikinci_tur, 0)
        self.assertEqual(len(gonderilen_istekler), 1)

        url, payload = gonderilen_istekler[0]
        self.assertTrue(url.endswith("/bot123456:TEST_TOKEN/sendMessage"))
        self.assertEqual(payload["parse_mode"], "HTML")
        self.assertIn("1.290.000 TL", payload["text"])
        self.assertIn("1.460.000 TL", payload["text"])
        self.assertIn("-%11,6", payload["text"])
        self.assertIn("&lt;Hatasız&gt; &amp; Boyasız", payload["text"])
        self.assertIn("https://www.arabam.com/ilan/ARB-99", payload["text"])


if __name__ == "__main__":
    unittest.main()
