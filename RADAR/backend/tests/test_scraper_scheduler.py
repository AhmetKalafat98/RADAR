"""7/24 bulut uyumlu Gmail IMAP scraper ve APScheduler zamanlayıcı birim testleri."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from backend import database as db
from backend import scheduler as sched
from backend import scraper as scr


class _SahteImapScraper(scr.ImapEpostaKopruScraper):
    """Ağ/Gmail çağrısı yapmadan önceden tanımlı gerçekçi HamIlan kayıtlarını döndüren test adaptörü."""

    def __init__(
        self,
        yanitlar: list[scr.HamIlan],
        hata: Exception | None = None,
    ) -> None:
        super().__init__(imap_email="test@example.com", imap_app_password="app-password")
        self._yanitlar = yanitlar
        self._hata = hata
        self.cagrildi = False

    def bildirim_maillerini_tara(
        self,
        kriter: dict[str, Any],
        sadece_okunmamis: bool = False,
        maks_eposta: int = 40,
        okundu_isaretle: bool | None = None,
    ) -> list[scr.HamIlan]:
        self.cagrildi = True
        if self._hata is not None:
            raise self._hata
        return list(self._yanitlar)


class TestImapScraperParsing(unittest.TestCase):
    """Türkçe fiyat/sayı temizleme, yönlendirme çözme, konum ve 4 site HTML ayrıştırmasını doğrular."""

    def test_turkce_fiyat_sayi_ve_yil_temizleme(self) -> None:
        self.assertEqual(scr.fiyat_temizle("6.450.000 TL"), 6450000.0)
        self.assertEqual(scr.fiyat_temizle("1.285.500 ₺"), 1285500.0)
        self.assertEqual(scr.sayi_temizle("142.500 km"), 142500.0)
        self.assertEqual(scr.sayi_temizle("135 m²"), 135.0)
        self.assertEqual(scr.yil_cikar("2021 Model Hatasız Otomatik"), 2021)

    def test_yonlendirme_url_coz_ve_konum_ayikla(self) -> None:
        sarili_url = (
            "https://click.mail.sahibinden.com/track?"
            "url=https%3A%2F%2Fwww.sahibinden.com%2Filan%2Femlak-konut-satilik-1298765432%2Fdetay"
        )
        cozulen = scr.yonlendirme_url_coz(sarili_url)
        self.assertEqual(
            cozulen,
            "https://www.sahibinden.com/ilan/emlak-konut-satilik-1298765432/detay",
        )
        self.assertEqual(
            scr.konum_ayikla("İstanbul / Kadıköy - 3+1 125 m² Daire", "Ankara"),
            "İstanbul / Kadıköy",
        )
        self.assertEqual(
            scr.konum_ayikla("Genel ilan metni", "İzmir / Karşıyaka"),
            "İzmir / Karşıyaka",
        )

    def test_eposta_html_sahibinden_hepsiemlak_emlakjet_konut(self) -> None:
        sahibinden_html = """
        <html>
          <body>
            <table>
              <tr>
                <td>
                  <a href="https://www.sahibinden.com/ilan/emlak-konut-satilik-atasehir-1298765432/detay">
                    Ataşehir Merkez 2+1 105 m² 4 Yaşında Ara Kat Daire
                  </a>
                  <span>İstanbul / Ataşehir</span>
                  <span>5.250.000 TL</span>
                </td>
              </tr>
            </table>
          </body>
        </html>
        """
        ilanlar = scr.eposta_html_ilanlarini_ayikla(
            html_icerik=sahibinden_html,
            gonderici="bildirim@sahibinden.com",
            konu="Favori Aramanıza Uygun Yeni İlan",
            kategori="konut",
            varsayilan_konum="İstanbul / Ataşehir",
        )
        self.assertEqual(len(ilanlar), 1)
        self.assertEqual(ilanlar[0].ilan_no, "1298765432")
        self.assertEqual(ilanlar[0].site_adi, "sahibinden")
        self.assertEqual(ilanlar[0].fiyat, 5250000.0)
        self.assertEqual(ilanlar[0].metrekare_veya_km, 105.0)
        self.assertEqual(ilanlar[0].ozellikler.get("oda_sayisi"), "2+1")
        self.assertEqual(ilanlar[0].kaynak_modu, "imap")

        hepsiemlak_html = """
        <div>
          <a href="https://www.hepsiemlak.com/istanbul-kadikoy-satilik/daire/134567-8910">
            Kadıköy Koşuyolu 3+1 135 m² 5. Kat Satılık Daire
          </a>
          <p>İstanbul / Kadıköy · 7.150.000 TL</p>
        </div>
        """
        he_ilanlar = scr.eposta_html_ilanlarini_ayikla(
            html_icerik=hepsiemlak_html,
            gonderici="bildirim@hepsiemlak.com",
            konu="Hepsiemlak Yeni İlan",
            kategori="konut",
            varsayilan_konum="İstanbul / Kadıköy",
        )
        self.assertEqual(len(he_ilanlar), 1)
        self.assertEqual(he_ilanlar[0].site_adi, "hepsiemlak")
        self.assertEqual(he_ilanlar[0].fiyat, 7150000.0)
        self.assertEqual(he_ilanlar[0].metrekare_veya_km, 135.0)

        emlakjet_html = """
        <div>
          <a href="https://www.emlakjet.com/ilan/izmir-karsiyaka-3-1-daire-15892341/">
            Karşıyaka Bostanlı 3+1 120 m² Balkonlu Daire
          </a>
          <span>İzmir / Karşıyaka - 6.400.000 TL</span>
        </div>
        """
        ej_ilanlar = scr.eposta_html_ilanlarini_ayikla(
            html_icerik=emlakjet_html,
            gonderici="noreply@emlakjet.com",
            konu="Emlakjet Bildirim",
            kategori="konut",
            varsayilan_konum="İzmir / Karşıyaka",
        )
        self.assertEqual(len(ej_ilanlar), 1)
        self.assertEqual(ej_ilanlar[0].site_adi, "emlakjet")
        self.assertEqual(ej_ilanlar[0].ilan_no, "15892341")
        self.assertEqual(ej_ilanlar[0].fiyat, 6400000.0)

    def test_eposta_html_arabam_arac_ayiklama(self) -> None:
        arabam_html = """
        <table>
          <tr>
            <td>
              <a href="https://www.arabam.com/ilan/galeriden-satilik-volkswagen-golf-1-5-tsi-style/26451234">
                2021 Volkswagen Golf 1.5 TSI Style Otomatik Hatasız
              </a>
              <div>Ankara / Çankaya · 74.500 km · Benzin · Otomatik · 1.390.000 TL</div>
            </td>
          </tr>
        </table>
        """
        araclar = scr.eposta_html_ilanlarini_ayikla(
            html_icerik=arabam_html,
            gonderici="bildirim@arabam.com",
            konu="Arabam.com Yeni İlan Bildirimi",
            kategori="arac",
            varsayilan_konum="Ankara / Çankaya",
        )
        self.assertEqual(len(araclar), 1)
        self.assertEqual(araclar[0].ilan_no, "26451234")
        self.assertEqual(araclar[0].site_adi, "arabam")
        self.assertEqual(araclar[0].fiyat, 1390000.0)
        self.assertEqual(araclar[0].yil, 2021)
        self.assertEqual(araclar[0].metrekare_veya_km, 74500.0)
        self.assertEqual(araclar[0].ozellikler.get("vites"), "Otomatik")
        self.assertEqual(araclar[0].ozellikler.get("yakit"), "Benzin")


class TestSchedulerWorkflow(unittest.TestCase):
    """Mükerrer atlama, maks_fiyat filtresi, AI aktarımı ve IMAP hata toleransını doğrular."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "scheduler_test.db"
        db.init_db(self.db_path)

        self.kriter_id = db.kriter_ekle(
            kategori="konut",
            site_adi="sahibinden",
            arama_url="https://www.sahibinden.com/satilik-daire/istanbul-kadikoy",
            konum="İstanbul / Kadıköy",
            maks_fiyat=6_000_000,
            db_path=self.db_path,
        )

        # Veritabanında önceden kayıtlı bir emsal ilan bulunsun
        db.ilan_ekle(
            ilan_no="100000001",
            kriter_id=self.kriter_id,
            site_adi="sahibinden",
            baslik="Kadıköy Mevcut Emsal Daire 120 m²",
            fiyat=6_400_000,
            konum="İstanbul / Kadıköy",
            metrekare_veya_km=120,
            yil=2018,
            url="https://www.sahibinden.com/ilan/100000001/detay",
            db_path=self.db_path,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_yalnizca_yeni_ve_limit_alti_ilanlar_ai_asamasina_aktarilir(self) -> None:
        gelen_ilanlar = [
            # Zaten kayıtlı -> atlanmalı
            scr.HamIlan(
                ilan_no="100000001",
                site_adi="sahibinden",
                baslik="Mevcut İlan",
                fiyat=5_500_000,
                konum="İstanbul / Kadıköy",
                url="https://www.sahibinden.com/ilan/100000001/detay",
            ),
            # Yeni ama maks_fiyat (6.000.000) üstünde -> havuza kaydedilir ama AI'ya aktarılmaz
            scr.HamIlan(
                ilan_no="100000002",
                site_adi="sahibinden",
                baslik="Pahalı Yeni İlan 125 m²",
                fiyat=7_200_000,
                konum="İstanbul / Kadıköy",
                metrekare_veya_km=125,
                yil=2019,
                url="https://www.sahibinden.com/ilan/100000002/detay",
            ),
            # Yeni ve maks_fiyat altında -> AI'ya emsalleriyle aktarılmalı
            scr.HamIlan(
                ilan_no="100000003",
                site_adi="sahibinden",
                baslik="Fırsat Adayı 3+1 122 m²",
                fiyat=5_300_000,
                konum="İstanbul / Kadıköy",
                metrekare_veya_km=122,
                yil=2018,
                url="https://www.sahibinden.com/ilan/100000003/detay",
            ),
        ]

        ai_aktarilanlar: list[tuple[str, int]] = []

        def sahte_ai(ilan: dict[str, Any], _kriter: dict[str, Any], emsaller: list[dict[str, Any]]) -> None:
            ai_aktarilanlar.append((ilan["ilan_no"], len(emsaller)))

        sahte_imap = _SahteImapScraper(gelen_ilanlar)
        rapor = sched.tarama_dongusunu_calistir(
            tetikleme_tipi="manuel",
            ai_isleyici=sahte_ai,
            db_path=self.db_path,
            imap_scraper=sahte_imap,
        )

        self.assertTrue(sahte_imap.cagrildi)
        self.assertEqual(rapor.bulunan_ham_ilan_sayisi, 3)
        self.assertEqual(rapor.mukerrer_atlanan_sayisi, 1)
        self.assertEqual(rapor.yeni_kaydedilen_sayisi, 2)
        self.assertEqual(rapor.fiyat_limiti_ustunde_sayisi, 1)
        self.assertEqual(rapor.ai_asamasina_aktarilan_sayisi, 1)
        self.assertEqual(len(ai_aktarilanlar), 1)
        self.assertEqual(ai_aktarilanlar[0][0], "100000003")
        self.assertGreaterEqual(ai_aktarilanlar[0][1], 1)

    def test_imap_baglanti_hatasinda_dongu_cokmeden_raporlanir(self) -> None:
        hatali_imap = _SahteImapScraper(
            [],
            hata=scr.ImapBaglantiHatasi("Gmail IMAP kimlik doğrulaması başarısız (test)"),
        )
        rapor = sched.tarama_dongusunu_calistir(
            tetikleme_tipi="saatlik",
            db_path=self.db_path,
            imap_scraper=hatali_imap,
        )

        self.assertTrue(hatali_imap.cagrildi)
        self.assertEqual(len(rapor.hatalar), 1)
        self.assertIn("Gmail IMAP", rapor.hatalar[0])
        self.assertEqual(rapor.ai_asamasina_aktarilan_sayisi, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
