"""Telegram Bot API bildirim servisi.

Gönderim Kuralı:
    Yalnızca aşağıdaki üç koşulu birlikte sağlayan yeni ilanlar bildirilir:
        1. İlan fiyatı kullanıcının belirlediği `maks_fiyat` altındadır (veya eşittir).
        2. Yapay zeka tarafından `durum == "FIRSAT"` veya `firsat_skoru >= 7` olarak işaretlenmiştir.
        3. Daha önce Telegram bildirimi gönderilmemiştir (`bildirim_gonderildi_mi == 0`).
"""

from __future__ import annotations

import html
import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

try:
    import httpx
except ImportError:  # pragma: no cover - kurulum öncesi standart kütüphane yedeği
    httpx = None  # type: ignore[assignment]

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:  # pragma: no cover - python-dotenv opsiyonel
    pass

from backend import database as db

logger = logging.getLogger("ilan_radar.notifier")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )

TELEGRAM_API_BASE = "https://api.telegram.org"
MIN_FIRSAT_SKORU = 7

# Test ve özel taşıma katmanı enjeksiyonu için HTTP POST fonksiyon tipi
HttpPostFn = Callable[[str, dict[str, Any], float], tuple[int, dict[str, Any]]]


def para_formatla(tutar: Optional[float]) -> str:
    """Tutarı Türkçe binlik ayraçla ('5.300.000 TL') biçimlendirir."""
    if tutar is None or float(tutar) <= 0:
        return "Yetersiz emsal"
    yuvarlanmis = int(round(float(tutar)))
    return f"{yuvarlanmis:,}".replace(",", ".") + " TL"


def fark_yuzdesi_formatla(fark: Optional[float]) -> str:
    """Yüzde farkını işaretli Türkçe biçime ('-%17,2' / '+%3,5') dönüştürür."""
    if fark is None:
        return "%0,0"
    deger = float(fark)
    isaret = "-" if deger < 0 else ("+" if deger > 0 else "")
    metin = f"{abs(deger):.1f}".replace(".", ",")
    return f"{isaret}%{metin}"


def bildirim_gonderilmeli_mi(
    ilan: dict[str, Any],
    analiz: dict[str, Any],
    maks_fiyat: Optional[float] = None,
    min_skor: int = MIN_FIRSAT_SKORU,
) -> bool:
    """İlanın Telegram bildirimi için tüm eşik kurallarını karşılayıp karşılamadığını kontrol eder."""
    if bool(analiz.get("bildirim_gonderildi_mi", False)):
        return False

    try:
        fiyat = float(ilan["fiyat"])
    except (KeyError, TypeError, ValueError):
        return False

    hedef_maks = maks_fiyat if maks_fiyat is not None else ilan.get("maks_fiyat")
    if hedef_maks is None:
        return False

    try:
        maks_limit = float(hedef_maks)
    except (TypeError, ValueError):
        return False

    if fiyat <= 0 or fiyat > maks_limit:
        return False

    durum = str(analiz.get("durum") or "").strip().upper()
    try:
        skor = int(analiz.get("firsat_skoru", 0))
    except (TypeError, ValueError):
        skor = 0

    return durum == "FIRSAT" or skor >= int(min_skor)


def telegram_mesaji_olustur(ilan: dict[str, Any], analiz: dict[str, Any]) -> str:
    """Başlık, Fiyat, Emsal Ortalaması, Fark %, AI Yorumu ve İlan Linkini içeren HTML mesajı oluşturur."""
    baslik = html.escape(str(ilan.get("baslik") or "Yeni Fırsat İlanı").strip())
    site = html.escape(str(ilan.get("site_adi") or "").strip().title())
    konum = html.escape(str(ilan.get("konum") or "Belirtilmemiş").strip())
    fiyat_str = para_formatla(ilan.get("fiyat"))
    emsal_str = para_formatla(analiz.get("emsal_ortalama_fiyat"))
    fark_str = fark_yuzdesi_formatla(analiz.get("fark_yuzdesi"))
    skor = int(analiz.get("firsat_skoru", 0))
    durum = html.escape(str(analiz.get("durum") or "FIRSAT").strip().upper())
    ai_yorumu = html.escape(str(analiz.get("ai_yorumu") or "").strip())
    url = html.escape(str(ilan.get("url") or "").strip(), quote=True)
    ilan_no = html.escape(str(ilan.get("ilan_no") or "").strip())

    satirlar = [
        f"<b>YENİ FIRSAT İLANI ({durum} · {skor}/10)</b>",
        "",
        f"<b>Başlık:</b> {baslik}",
        f"<b>Site / Konum:</b> {site} — {konum}",
        f"<b>İlan No:</b> <code>{ilan_no}</code>",
        f"<b>Fiyat:</b> <b>{fiyat_str}</b>",
        f"<b>Emsal Ortalaması:</b> {emsal_str}",
        f"<b>Fark %:</b> {fark_str}",
        "",
        f"<b>AI Yorumu:</b> {ai_yorumu}",
        "",
        f'<b>İlan Linki:</b> <a href="{url}">İlanı Görüntüle</a>',
    ]
    return "\n".join(satirlar)


def _varsayilan_http_post(
    url: str,
    payload: dict[str, Any],
    timeout_sn: float = 15.0,
) -> tuple[int, dict[str, Any]]:
    """Telegram Bot API'ye httpx (yoksa urllib) üzerinden JSON POST isteği gönderir."""
    if httpx is not None:
        with httpx.Client(timeout=timeout_sn) as client:
            resp = client.post(url, json=payload)
            try:
                govde = resp.json()
            except ValueError:
                govde = {"ok": False, "description": resp.text}
            return resp.status_code, govde

    veri = json.dumps(payload).encode("utf-8")
    istek = urllib.request.Request(
        url=url,
        data=veri,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(istek, timeout=timeout_sn) as resp:
            status = int(resp.getcode() or 200)
            govde = json.loads(resp.read().decode("utf-8", errors="replace"))
            return status, govde
    except urllib.error.HTTPError as exc:
        ham = exc.read().decode("utf-8", errors="replace")
        try:
            govde = json.loads(ham)
        except ValueError:
            govde = {"ok": False, "description": ham}
        return int(exc.code), govde


class TelegramBildirimci:
    """Telegram Bot API üzerinden fırsat bildirimleri gönderen servis."""

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
        min_skor: int = MIN_FIRSAT_SKORU,
        timeout_sn: float = 15.0,
        db_path: Optional[str | Path] = None,
        http_post_fn: Optional[HttpPostFn] = None,
    ) -> None:
        self.bot_token = (bot_token or os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
        self.chat_id = (chat_id or os.getenv("TELEGRAM_CHAT_ID", "")).strip()
        self.min_skor = int(min_skor)
        self.timeout_sn = float(timeout_sn)
        self.db_path = db_path
        self._http_post = http_post_fn or _varsayilan_http_post

    @property
    def yapilandirilmis_mi(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def _mesaj_gonder(self, html_mesaj: str) -> bool:
        """Telegram sendMessage uç noktasına formatlı HTML mesajı gönderir."""
        if not self.yapilandirilmis_mi:
            logger.warning(
                "Telegram kimlik bilgileri (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID) tanımlı değil; bildirim atlandı."
            )
            return False

        url = f"{TELEGRAM_API_BASE}/bot{self.bot_token}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": html_mesaj,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }

        try:
            status_code, yanit = self._http_post(url, payload, self.timeout_sn)
            if status_code == 200 and yanit.get("ok") is True:
                return True
            logger.error(
                "Telegram API hatası (HTTP %d): %s",
                status_code,
                yanit.get("description") or yanit,
            )
            return False
        except Exception as exc:
            logger.error("Telegram bildirimi gönderilirken ağ hatası oluştu: %s", exc)
            return False

    def firsat_bildir(
        self,
        ilan: dict[str, Any],
        analiz: dict[str, Any],
        maks_fiyat: Optional[float] = None,
        veritabanini_guncelle: bool = True,
    ) -> bool:
        """Koşulları sağlayan fırsat ilanı için Telegram mesajı gönderir ve DB'yi günceller."""
        if not bildirim_gonderilmeli_mi(
            ilan=ilan,
            analiz=analiz,
            maks_fiyat=maks_fiyat,
            min_skor=self.min_skor,
        ):
            logger.debug(
                "İlan bildirim kriterlerini karşılamıyor, atlandı (ilan_no=%s, durum=%s, skor=%s)",
                ilan.get("ilan_no"),
                analiz.get("durum"),
                analiz.get("firsat_skoru"),
            )
            return False

        mesaj = telegram_mesaji_olustur(ilan=ilan, analiz=analiz)
        gonderildi = self._mesaj_gonder(mesaj)
        if gonderildi and veritabanini_guncelle and ilan.get("ilan_no"):
            try:
                db.bildirim_durumu_guncelle(
                    str(ilan["ilan_no"]),
                    gonderildi=True,
                    db_path=self.db_path,
                )
            except Exception as exc:
                logger.error(
                    "Bildirim gönderildi ancak DB güncellenemedi (ilan_no=%s): %s",
                    ilan.get("ilan_no"),
                    exc,
                )
        if gonderildi:
            logger.info("Telegram fırsat bildirimi gönderildi (ilan_no=%s)", ilan.get("ilan_no"))
        return gonderildi

    def bekleyen_firsatlari_gonder(self) -> int:
        """Veritabanında bildirim bekleyen tüm uygun FIRSAT / skor >= 7 ilanlarını gönderir."""
        bekleyenler = db.bildirim_bekleyen_firsatlari_getir(
            min_skor=self.min_skor,
            db_path=self.db_path,
        )
        gonderilen_sayisi = 0
        for kayit in bekleyenler:
            if self.firsat_bildir(
                ilan=kayit,
                analiz=kayit,
                maks_fiyat=kayit.get("maks_fiyat"),
                veritabanini_guncelle=True,
            ):
                gonderilen_sayisi += 1
        logger.info("Bekleyen fırsat bildirim turu tamamlandı (gönderilen=%d)", gonderilen_sayisi)
        return gonderilen_sayisi

    def test_mesaji_gonder(self) -> bool:
        """Telegram bot bağlantısını doğrulamak için tek seferlik test mesajı gönderir."""
        return self._mesaj_gonder(
            "<b>İlan Radar Telegram Bağlantı Testi</b>\n"
            "Bildirim hattı aktif. Yeni fırsat ilanları yakalandığında burada paylaşılacak."
        )
