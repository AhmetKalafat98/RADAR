"""backend/database.py için kapsamlı SQLite birim testleri."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend import database as db


class TestDatabaseLayer(unittest.TestCase):
    """Tablo şeması, tekillik, emsal sorgusu ve analiz katmanını doğrular."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_ilan_takip.db"
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_tablolar_ve_sutunlar_olusturuluyor(self) -> None:
        with db.get_connection(self.db_path) as conn:
            tablolar = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            self.assertTrue({"arama_kriterleri", "ilanlar", "analizler"}.issubset(tablolar))

            kriter_sutunlar = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(arama_kriterleri)").fetchall()
            }
            self.assertTrue(
                {
                    "id",
                    "kategori",
                    "site_adi",
                    "arama_url",
                    "konum",
                    "maks_fiyat",
                    "ozellikler_json",
                    "aktif_mi",
                }.issubset(kriter_sutunlar)
            )

            ilan_sutunlar = {
                row["name"] for row in conn.execute("PRAGMA table_info(ilanlar)").fetchall()
            }
            self.assertTrue(
                {
                    "ilan_no",
                    "kriter_id",
                    "site_adi",
                    "baslik",
                    "fiyat",
                    "konum",
                    "metrekare_veya_km",
                    "yil",
                    "ozellikler_json",
                    "url",
                    "eklenme_tarihi",
                }.issubset(ilan_sutunlar)
            )

            analiz_sutunlar = {
                row["name"] for row in conn.execute("PRAGMA table_info(analizler)").fetchall()
            }
            self.assertTrue(
                {
                    "ilan_no",
                    "emsal_ortalama_fiyat",
                    "fark_yuzdesi",
                    "firsat_skoru",
                    "durum",
                    "ai_yorumu",
                    "bildirim_gonderildi_mi",
                }.issubset(analiz_sutunlar)
            )

    def test_kriter_ve_ilan_tekillik_kontrolu(self) -> None:
        kriter_id = db.kriter_ekle(
            kategori="konut",
            site_adi="sahibinden",
            arama_url="https://www.sahibinden.com/satilik-daire/istanbul-kadikoy",
            konum="İstanbul / Kadıköy",
            maks_fiyat=7500000,
            ozellikler={"oda_sayisi": "3+1", "min_m2": 110},
            db_path=self.db_path,
        )

        eklendi_ilk = db.ilan_ekle(
            ilan_no="120000001",
            kriter_id=kriter_id,
            site_adi="sahibinden",
            baslik="Kadıköy Merkezde 3+1 Geniş Daire",
            fiyat=6200000,
            konum="İstanbul / Kadıköy",
            metrekare_veya_km=125,
            yil=2018,
            ozellikler={"oda_sayisi": "3+1", "kat": 4},
            url="https://www.sahibinden.com/ilan/120000001/detay",
            db_path=self.db_path,
        )
        eklendi_tekrar = db.ilan_ekle(
            ilan_no="120000001",
            kriter_id=kriter_id,
            site_adi="sahibinden",
            baslik="Mükerrer Kayıt",
            fiyat=6200000,
            konum="İstanbul / Kadıköy",
            metrekare_veya_km=125,
            yil=2018,
            url="https://www.sahibinden.com/ilan/120000001/detay",
            db_path=self.db_path,
        )

        self.assertTrue(eklendi_ilk)
        self.assertFalse(eklendi_tekrar)
        self.assertTrue(db.ilan_var_mi("120000001", db_path=self.db_path))

    def test_emsal_sorgusu_ve_analiz_akisi(self) -> None:
        kriter_id = db.kriter_ekle(
            kategori="konut",
            site_adi="hepsiemlak",
            arama_url="https://www.hepsiemlak.com/izmir-karsiyaka-satilik",
            konum="İzmir / Karşıyaka",
            maks_fiyat=6000000,
            db_path=self.db_path,
        )

        for ilan_no, fiyat, m2, yil in [
            ("HE-1", 5400000, 120, 2019),
            ("HE-2", 5600000, 125, 2020),
            ("HE-3", 4500000, 122, 2019),
        ]:
            db.ilan_ekle(
                ilan_no=ilan_no,
                kriter_id=kriter_id,
                site_adi="hepsiemlak",
                baslik=f"Karşıyaka {m2} m² Daire",
                fiyat=fiyat,
                konum="İzmir / Karşıyaka",
                metrekare_veya_km=m2,
                yil=yil,
                url=f"https://www.hepsiemlak.com/ilan/{ilan_no}",
                db_path=self.db_path,
            )

        emsaller = db.emsal_ilanlari_getir(
            ilan_no="HE-3",
            kategori="konut",
            konum="İzmir / Karşıyaka",
            metrekare_veya_km=122,
            yil=2019,
            db_path=self.db_path,
        )
        self.assertEqual(len(emsaller), 2)
        istatistik = db.emsal_istatistikleri_hesapla(emsaller, kategori="konut")
        self.assertEqual(istatistik["ortalama_fiyat"], 5500000.0)
        self.assertIsNotNone(istatistik["ortalama_m2_birim_fiyat"])

        db.analiz_kaydet(
            ilan_no="HE-3",
            emsal_ortalama_fiyat=istatistik["ortalama_fiyat"],
            fark_yuzdesi=-18.18,
            firsat_skoru=9,
            durum="FIRSAT",
            ai_yorumu="Bölge emsal ortalamasının %18.2 altında ve bina yaşı uyumlu.",
            db_path=self.db_path,
        )

        bekleyenler = db.bildirim_bekleyen_firsatlari_getir(min_skor=7, db_path=self.db_path)
        self.assertEqual(len(bekleyenler), 1)
        self.assertEqual(bekleyenler[0]["ilan_no"], "HE-3")

        self.assertTrue(db.bildirim_durumu_guncelle("HE-3", True, db_path=self.db_path))
        self.assertEqual(
            len(db.bildirim_bekleyen_firsatlari_getir(min_skor=7, db_path=self.db_path)),
            0,
        )

    def test_gecersiz_degerler_reddedilir(self) -> None:
        with self.assertRaises(ValueError):
            db.kriter_ekle(
                kategori="tekne",
                site_adi="sahibinden",
                arama_url="https://www.sahibinden.com",
                konum="İstanbul",
                maks_fiyat=1000000,
                db_path=self.db_path,
            )

        with self.assertRaises(sqlite3.IntegrityError):
            # Var olmayan ilan_no için yabancı anahtar hatası beklenir
            db.analiz_kaydet(
                ilan_no="YOK-999",
                emsal_ortalama_fiyat=1000000,
                fark_yuzdesi=-10.0,
                firsat_skoru=80,
                durum="FIRSAT",
                ai_yorumu="Geçersiz FK testi",
                db_path=self.db_path,
            )


if __name__ == "__main__":
    unittest.main()
