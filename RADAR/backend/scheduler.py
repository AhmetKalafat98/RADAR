"""7/24 Bulut Uyumlu Saatlik ve Manuel Tarama Zamanlayıcısı (APScheduler + Gmail IMAP).

Görev Akışı:
    1. SQLite veritabanından aktif `arama_kriterleri` kayıtlarını alır.
    2. Her kriter için `scraper.kriter_icin_ilanlari_cek` (Gmail IMAP E-posta Köprüsü) çağırır.
    3. Daha önce veritabanında kayıtlı olan (`ilan_no` eşleşen) ilanları atlar.
    4. Yeni ilanları SQLite `ilanlar` tablosuna tekil olarak kaydeder.
    5. Yalnızca yeni olan ve `fiyat <= maks_fiyat` koşulunu sağlayan ilanları,
       en yakın 20 emsaliyle birlikte Gemini 2.5 Flash AI analizine ve Telegram
       bildirim hattına aktarır.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:  # pragma: no cover - python-dotenv opsiyonel
    pass

from backend import database as db
from backend.scraper import (
    HamIlan,
    ImapEpostaKopruScraper,
    kriter_icin_ilanlari_cek,
)

logger = logging.getLogger("ilan_radar.scheduler")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )

# AI Analiz aşamasına bağlanacak işleyici fonksiyon tipi:
# (yeni_ilan_dict, kriter_dict, emsal_ilanlar_listesi) -> Any
AIAnalizIsleyici = Callable[[dict[str, Any], dict[str, Any], list[dict[str, Any]]], Any]


@dataclass(slots=True)
class AIAnalizAdayi:
    """Fiyat filtresinden geçmiş ve AI analiz aşamasına aktarılmaya hazır yeni ilan."""

    ilan: dict[str, Any]
    kriter: dict[str, Any]
    emsaller: list[dict[str, Any]]
    emsal_istatistik: dict[str, Any]


@dataclass(slots=True)
class TaramaRaporu:
    """Bir tarama döngüsünün (saatlik veya manuel) özet çalışma raporu."""

    baslangic_zamani: str
    bitis_zamani: str = ""
    tetikleme_tipi: str = "saatlik"
    taranan_kriter_sayisi: int = 0
    bulunan_ham_ilan_sayisi: int = 0
    mukerrer_atlanan_sayisi: int = 0
    yeni_kaydedilen_sayisi: int = 0
    fiyat_limiti_ustunde_sayisi: int = 0
    ai_asamasina_aktarilan_sayisi: int = 0
    hatalar: list[str] = field(default_factory=list)
    ai_adaylari: list[AIAnalizAdayi] = field(default_factory=list)

    def ozet_sozluk(self) -> dict[str, Any]:
        return {
            "baslangic_zamani": self.baslangic_zamani,
            "bitis_zamani": self.bitis_zamani,
            "tetikleme_tipi": self.tetikleme_tipi,
            "taranan_kriter_sayisi": self.taranan_kriter_sayisi,
            "bulunan_ham_ilan_sayisi": self.bulunan_ham_ilan_sayisi,
            "mukerrer_atlanan_sayisi": self.mukerrer_atlanan_sayisi,
            "yeni_kaydedilen_sayisi": self.yeni_kaydedilen_sayisi,
            "fiyat_limiti_ustunde_sayisi": self.fiyat_limiti_ustunde_sayisi,
            "ai_asamasina_aktarilan_sayisi": self.ai_asamasina_aktarilan_sayisi,
            "hata_sayisi": len(self.hatalar),
            "hatalar": self.hatalar,
            "ai_aday_ilan_nolari": [aday.ilan["ilan_no"] for aday in self.ai_adaylari],
        }


_tarama_kilidi = threading.Lock()


def _varsayilan_ai_kuyruk_bildirimi(
    ilan: dict[str, Any],
    kriter: dict[str, Any],
    emsaller: list[dict[str, Any]],
    db_path: Optional[str | Path] = None,
) -> None:
    """Yeni uygun ilanı Gemini 2.5 Flash ile analiz eder ve koşul sağlanırsa Telegram'a bildirir."""
    from backend.analyzer import AnalizHatasi, EmsalAnalizci
    from backend.notifier import TelegramBildirimci

    analizci = EmsalAnalizci(db_path=db_path)
    bildirimci = TelegramBildirimci(db_path=db_path)

    try:
        sonuc = analizci.ilan_analiz_et(ilan=ilan, kriter=kriter, emsaller=emsaller)
        bildirimci.firsat_bildir(
            ilan=ilan,
            analiz=sonuc.sozluge_cevir(),
            maks_fiyat=float(kriter["maks_fiyat"]),
        )
    except AnalizHatasi as exc:
        logger.warning(
            "AI analizi tamamlanamadı (ilan_no=%s): %s",
            ilan.get("ilan_no"),
            exc,
        )


def _kriteri_isle(
    kriter: dict[str, Any],
    rapor: TaramaRaporu,
    ai_isleyici: Optional[AIAnalizIsleyici],
    db_path: Optional[str | Path],
    imap_scraper: Optional[ImapEpostaKopruScraper],
) -> None:
    """Tek bir arama kriterini Gmail IMAP üzerinden tarar, mükerrer/fiyat filtresi uygular."""
    kriter_id = int(kriter["id"])
    maks_fiyat = float(kriter["maks_fiyat"])
    kategori = str(kriter["kategori"]).strip().lower()

    ham_ilanlar: list[HamIlan]
    ham_ilanlar, kullanilan_mod = kriter_icin_ilanlari_cek(
        kriter=kriter,
        imap_scraper=imap_scraper,
    )
    rapor.bulunan_ham_ilan_sayisi += len(ham_ilanlar)
    logger.info(
        "Kriter #%d (%s / %s) tarandı [mod=%s]: %d ilan bulundu.",
        kriter_id,
        kriter["site_adi"],
        kriter["konum"],
        kullanilan_mod,
        len(ham_ilanlar),
    )

    aktif_ai_isleyici: AIAnalizIsleyici = ai_isleyici or (
        lambda i, k, e: _varsayilan_ai_kuyruk_bildirimi(i, k, e, db_path=db_path)
    )

    for ham in ham_ilanlar:
        try:
            # 1. Daha önce veritabanında kayıtlı olan ilanları atla
            if db.ilan_var_mi(ham.ilan_no, db_path=db_path):
                rapor.mukerrer_atlanan_sayisi += 1
                continue

            # 2. Yeni ilanı SQLite emsal havuzuna tekil olarak kaydet
            kaydedildi = db.ilan_ekle(
                ilan_no=ham.ilan_no,
                kriter_id=kriter_id,
                site_adi=ham.site_adi,
                baslik=ham.baslik,
                fiyat=ham.fiyat,
                konum=ham.konum,
                url=ham.url,
                metrekare_veya_km=ham.metrekare_veya_km,
                yil=ham.yil,
                ozellikler={**ham.ozellikler, "kaynak_modu": kullanilan_mod},
                db_path=db_path,
            )
            if not kaydedildi:
                rapor.mukerrer_atlanan_sayisi += 1
                continue

            rapor.yeni_kaydedilen_sayisi += 1

            # 3. Yalnızca belirlenen maks_fiyat altındaki yeni ilanları AI analizine aktar
            if ham.fiyat <= 0 or ham.fiyat > maks_fiyat:
                rapor.fiyat_limiti_ustunde_sayisi += 1
                logger.debug(
                    "İlan maks_fiyat üstünde olduğu için AI analizine aktarılmadı "
                    "(ilan_no=%s, fiyat=%.0f, maks=%.0f)",
                    ham.ilan_no,
                    ham.fiyat,
                    maks_fiyat,
                )
                continue

            kayitli_ilan = db.ilan_getir(ham.ilan_no, db_path=db_path)
            if not kayitli_ilan:
                continue

            emsaller = db.emsal_ilanlari_getir(
                ilan_no=ham.ilan_no,
                kategori=kategori,
                konum=ham.konum,
                metrekare_veya_km=ham.metrekare_veya_km,
                yil=ham.yil,
                limit=20,
                db_path=db_path,
            )
            emsal_istatistik = db.emsal_istatistikleri_hesapla(emsaller, kategori=kategori)

            aday = AIAnalizAdayi(
                ilan=kayitli_ilan,
                kriter=kriter,
                emsaller=emsaller,
                emsal_istatistik=emsal_istatistik,
            )
            rapor.ai_adaylari.append(aday)
            rapor.ai_asamasina_aktarilan_sayisi += 1

            try:
                aktif_ai_isleyici(kayitli_ilan, kriter, emsaller)
            except Exception as ai_exc:
                hata_mesaji = f"AI analiz aktarım hatası (ilan_no={ham.ilan_no}): {ai_exc}"
                logger.error(hata_mesaji)
                rapor.hatalar.append(hata_mesaji)
        except Exception as exc:
            hata_mesaji = f"İlan işleme hatası (ilan_no={ham.ilan_no}): {exc}"
            logger.error(hata_mesaji)
            rapor.hatalar.append(hata_mesaji)


def tarama_dongusunu_calistir(
    tetikleme_tipi: str = "saatlik",
    kriter_id: Optional[int] = None,
    ai_isleyici: Optional[AIAnalizIsleyici] = None,
    db_path: Optional[str | Path] = None,
    imap_scraper: Optional[ImapEpostaKopruScraper] = None,
) -> TaramaRaporu:
    """Aktif kriterleri Gmail IMAP üzerinden sırayla tarar, yeni uygun ilanları AI analizine aktarır."""
    rapor = TaramaRaporu(
        baslangic_zamani=datetime.now().isoformat(timespec="seconds"),
        tetikleme_tipi=tetikleme_tipi,
    )

    if not _tarama_kilidi.acquire(blocking=False):
        uyari = "Devam eden bir tarama görevi olduğu için yeni tetikleme atlandı."
        logger.warning(uyari)
        rapor.hatalar.append(uyari)
        rapor.bitis_zamani = datetime.now().isoformat(timespec="seconds")
        return rapor

    try:
        db.init_db(db_path)

        if kriter_id is not None:
            tek_kriter = db.kriter_getir(kriter_id, db_path=db_path)
            kriterler = [tek_kriter] if tek_kriter else []
        else:
            kriterler = db.kriterleri_listele(sadece_aktif=True, db_path=db_path)

        rapor.taranan_kriter_sayisi = len(kriterler)
        if not kriterler:
            logger.info("Taranacak aktif arama kriteri bulunamadı.")
            return rapor

        logger.info(
            "Gmail IMAP tarama döngüsü başlatıldı (tip=%s, aktif_kriter=%d)",
            tetikleme_tipi,
            len(kriterler),
        )

        for kriter in kriterler:
            try:
                _kriteri_isle(
                    kriter=kriter,
                    rapor=rapor,
                    ai_isleyici=ai_isleyici,
                    db_path=db_path,
                    imap_scraper=imap_scraper,
                )
            except Exception as exc:
                hata_mesaji = f"Kriter #{kriter.get('id')} ({kriter.get('site_adi')}) taranırken hata: {exc}"
                logger.error(hata_mesaji)
                rapor.hatalar.append(hata_mesaji)

        return rapor
    finally:
        rapor.bitis_zamani = datetime.now().isoformat(timespec="seconds")
        _tarama_kilidi.release()
        logger.info("Tarama döngüsü tamamlandı: %s", rapor.ozet_sozluk())


def manuel_tarama_calistir(
    kriter_id: Optional[int] = None,
    ai_isleyici: Optional[AIAnalizIsleyici] = None,
    db_path: Optional[str | Path] = None,
    imap_scraper: Optional[ImapEpostaKopruScraper] = None,
) -> TaramaRaporu:
    """FastAPI veya CLI üzerinden isteğe bağlı anlık manuel tarama başlatır."""
    return tarama_dongusunu_calistir(
        tetikleme_tipi="manuel",
        kriter_id=kriter_id,
        ai_isleyici=ai_isleyici,
        db_path=db_path,
        imap_scraper=imap_scraper,
    )


class ZamanlayiciYoneticisi:
    """APScheduler tabanlı 7/24 saat başı otomatik Gmail IMAP tarama yöneticisi."""

    JOB_ID = "saatlik_ilan_taramasi"

    def __init__(
        self,
        ai_isleyici: Optional[AIAnalizIsleyici] = None,
        db_path: Optional[str | Path] = None,
        imap_scraper: Optional[ImapEpostaKopruScraper] = None,
    ) -> None:
        self.ai_isleyici = ai_isleyici
        self.db_path = db_path
        self.imap_scraper = imap_scraper
        self._scheduler: Any = None
        self.son_rapor: Optional[TaramaRaporu] = None

    def _saatlik_gorev(self) -> None:
        self.son_rapor = tarama_dongusunu_calistir(
            tetikleme_tipi="saatlik",
            ai_isleyici=self.ai_isleyici,
            db_path=self.db_path,
            imap_scraper=self.imap_scraper,
        )

    def baslat(self, acilista_calistir: bool = False) -> None:
        """Her saat başı (dakika=00) çalışacak APScheduler görevini başlatır."""
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            from apscheduler.triggers.cron import CronTrigger
        except ImportError as exc:
            raise RuntimeError(
                "APScheduler kurulu değil. Lütfen 'pip install -r backend/requirements.txt' çalıştırın."
            ) from exc

        if self._scheduler is not None and self._scheduler.running:
            logger.info("Zamanlayıcı zaten çalışıyor.")
            return

        db.init_db(self.db_path)
        self._scheduler = BackgroundScheduler(timezone=os.getenv("TZ", "Europe/Istanbul"))
        self._scheduler.add_job(
            func=self._saatlik_gorev,
            trigger=CronTrigger(minute=0),
            id=self.JOB_ID,
            name="Saat Başı Gmail IMAP İlan Tarama ve Emsal Aktarımı",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=300,
        )
        self._scheduler.start()
        sonraki = self.sonraki_calisma_zamani()
        logger.info("APScheduler saatlik tarama başlatıldı. Sonraki çalışma: %s", sonraki)

        if acilista_calistir:
            logger.info("Başlangıç manuel taraması tetikleniyor...")
            self.manuel_tetikle()

    def manuel_tetikle(self, kriter_id: Optional[int] = None) -> TaramaRaporu:
        """Zamanlayıcı aktifken veya pasifken anlık tarama çalıştırır."""
        self.son_rapor = manuel_tarama_calistir(
            kriter_id=kriter_id,
            ai_isleyici=self.ai_isleyici,
            db_path=self.db_path,
            imap_scraper=self.imap_scraper,
        )
        return self.son_rapor

    def sonraki_calisma_zamani(self) -> Optional[str]:
        if self._scheduler is None:
            return None
        gorev = self._scheduler.get_job(self.JOB_ID)
        if gorev and gorev.next_run_time:
            return gorev.next_run_time.isoformat(timespec="seconds")
        return None

    def durdur(self) -> None:
        if self._scheduler is not None and self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("APScheduler zamanlayıcı güvenli şekilde durduruldu.")


def _cli_main() -> None:
    parser = argparse.ArgumentParser(
        description="İlan Radar 7/24 Gmail IMAP saatlik ve manuel tarama zamanlayıcısı"
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Zamanlayıcıyı beklemeden tek seferlik manuel tarama çalıştırır.",
    )
    parser.add_argument(
        "--kriter-id",
        type=int,
        default=None,
        help="Sadece belirtilen kriter ID'si için tarama yapar.",
    )
    parser.add_argument(
        "--acilista-tara",
        action="store_true",
        help="Saatlik zamanlayıcı başlarken ilk taramayı hemen çalıştırır.",
    )
    args = parser.parse_args()

    if args.once:
        rapor = manuel_tarama_calistir(kriter_id=args.kriter_id)
        logger.info("Tek seferlik tarama özeti: %s", rapor.ozet_sozluk())
        return

    yonetici = ZamanlayiciYoneticisi()
    yonetici.baslat(acilista_calistir=args.acilista_tara)

    durma_olayi = threading.Event()

    def _sinyal_yakala(_signum: int, _frame: Any) -> None:
        durma_olayi.set()

    signal.signal(signal.SIGINT, _sinyal_yakala)
    signal.signal(signal.SIGTERM, _sinyal_yakala)

    try:
        while not durma_olayi.is_set():
            time.sleep(1.0)
    finally:
        yonetici.durdur()
        sys.exit(0)


if __name__ == "__main__":
    _cli_main()
