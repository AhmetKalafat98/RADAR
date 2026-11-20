"""İlan Radar 7/24 Bulut FastAPI Uygulaması (API + Derlenmiş React dist/ Tek Sunucu).

Uç Noktalar:
    - GET    /healthz                  : Render.com / Railway sağlık kontrolü
    - GET    /api/durum                : Özet sayaçlar, zamanlayıcı ve sonraki tarama zamanı
    - GET    /api/kriterler            : Kayıtlı arama kriterlerini listeler
    - POST   /api/kriterler            : Yeni arama kriteri ekler
    - PUT    /api/kriterler/{id}       : Mevcut arama kriterini günceller
    - PATCH  /api/kriterler/{id}/durum : Kriterin aktif/pasif durumunu değiştirir
    - DELETE /api/kriterler/{id}       : Kriteri ve ilişkili ilanları siler
    - GET    /api/ilanlar              : İlanları AI emsal analizleriyle birlikte listeler
    - POST   /api/tara-simdi           : Manuel Gmail IMAP tarama + AI analiz + Telegram döngüsü başlatır
    - GET    /api/ayarlar              : Ortam değişkenleri / .env durumunu (gizli değerleri maskeleyerek) döner
    - PUT    /api/ayarlar              : Gizli olmayan IMAP/zaman dilimi ayarlarını günceller
    - POST   /api/ayarlar/telegram-test: Mevcut Telegram bilgileriyle test mesajı gönderir
    - GET    / ve /*                   : Derlenmiş React frontend (`dist/`) dosyalarını StaticFiles + SPA olarak sunar
"""

from __future__ import annotations

import asyncio
import imaplib
import json
import logging
import os
import re
import socket
import urllib.error
import urllib.request
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - opsiyonel
    load_dotenv = None  # type: ignore[assignment]

from backend import database as db
from backend.notifier import TelegramBildirimci
from backend.scheduler import TaramaRaporu, ZamanlayiciYoneticisi, manuel_tarama_calistir

logger = logging.getLogger("ilan_radar.api")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_ENV_PATH = BACKEND_DIR / ".env"
DEFAULT_DIST_DIR = Path(os.getenv("FRONTEND_DIST_DIR", str(PROJECT_ROOT / "dist")))

if load_dotenv is not None and DEFAULT_ENV_PATH.exists():
    load_dotenv(DEFAULT_ENV_PATH)

GIZLI_ENV_ANAHTARLARI = frozenset(
    {
        "GEMINI_API_KEY",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "IMAP_APP_PASSWORD",
    }
)

GUNCELLENEBILIR_CALISMA_ANAHTARLARI = frozenset(
    {
        "IMAP_HOST",
        "IMAP_PORT",
        "IMAP_FOLDER",
        "IMAP_EMAIL",
        "IMAP_MARK_SEEN",
        "IMAP_LOOKBACK_DAYS",
        "TZ",
    }
)

_ENV_SATIR_DESENI = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$")


def _env_dosyasini_cozumle(env_path: Optional[Path] = None) -> dict[str, str]:
    """Verilen .env dosyasını anahtar-değer sözlüğü olarak okur."""
    hedef = env_path or DEFAULT_ENV_PATH
    sonuc: dict[str, str] = {}
    if not hedef.exists():
        return sonuc

    try:
        for satir in hedef.read_text(encoding="utf-8").splitlines():
            temiz = satir.strip()
            if not temiz or temiz.startswith("#"):
                continue
            eslesme = _ENV_SATIR_DESENI.match(temiz)
            if not eslesme:
                continue
            anahtar, deger = eslesme.group(1), eslesme.group(2).strip()
            if (
                len(deger) >= 2
                and deger[0] == deger[-1]
                and deger[0] in {"'", '"'}
            ):
                deger = deger[1:-1]
            sonuc[anahtar] = deger
    except OSError as exc:
        logger.warning(".env dosyası okunamadı (%s): %s", hedef, exc)

    return sonuc


def _deger_getir(anahtar: str, dosya_degerleri: dict[str, str], varsayilan: str = "") -> str:
    """Önce .env dosyasından, yoksa bulut/süreç ortam değişkenlerinden değer okur."""
    if anahtar in dosya_degerleri and dosya_degerleri[anahtar] != "":
        return dosya_degerleri[anahtar]
    return os.getenv(anahtar, varsayilan).strip()


def _eposta_maskele(eposta: str) -> str:
    """E-posta adresini güvenli görüntüleme için kısmen maskeler."""
    temiz = eposta.strip()
    if not temiz or "@" not in temiz:
        return ""
    kullanici, alan = temiz.split("@", 1)
    if len(kullanici) <= 2:
        maskeli = kullanici[0] + "*"
    else:
        maskeli = f"{kullanici[:2]}{'*' * max(2, len(kullanici) - 3)}{kullanici[-1]}"
    return f"{maskeli}@{alan}"


def _gizli_deger_tanimli_mi(deger: str) -> bool:
    """Boş veya yer tutucu olmayan gerçek bir anahtarın varlığını denetler."""
    temiz = deger.strip()
    if not temiz:
        return False
    yer_tutucular = {"MY_GEMINI_API_KEY", "YOUR_API_KEY", "CHANGEME", "BURAYA_YAZIN"}
    return temiz.upper() not in yer_tutucular


def _bool_cevir(deger: str, varsayilan: bool = False) -> bool:
    temiz = deger.strip().lower()
    if not temiz:
        return varsayilan
    return temiz in {"1", "true", "evet", "yes"}


def env_durumu_oku(env_path: Optional[Path] = None) -> dict[str, Any]:
    """Gizli anahtarları dışarı sızdırmadan .env ve bulut ortam yapılandırma özetini döner."""
    hedef = env_path or DEFAULT_ENV_PATH
    dosya = _env_dosyasini_cozumle(hedef)

    gemini_key = _deger_getir("GEMINI_API_KEY", dosya)
    telegram_token = _deger_getir("TELEGRAM_BOT_TOKEN", dosya)
    telegram_chat_id = _deger_getir("TELEGRAM_CHAT_ID", dosya)
    imap_email = _deger_getir("IMAP_EMAIL", dosya)
    imap_pass = _deger_getir("IMAP_APP_PASSWORD", dosya)

    imap_port_str = _deger_getir("IMAP_PORT", dosya, "993")
    try:
        imap_port = int(imap_port_str)
    except ValueError:
        imap_port = 993

    lookback_str = _deger_getir("IMAP_LOOKBACK_DAYS", dosya, "3")
    try:
        lookback_days = max(1, min(30, int(lookback_str)))
    except ValueError:
        lookback_days = 3

    return {
        "env_dosyasi_mevcut": hedef.exists(),
        "env_dosya_yolu": "backend/.env",
        "veri_kaynagi_modu": "imap",
        "db_path_aktif": str(db.aktif_db_yolunu_getir()),
        "database_url_tanimli": bool(os.getenv("DATABASE_URL", "").strip()),
        "gemini_api_key_tanimli": _gizli_deger_tanimli_mi(gemini_key),
        "telegram_bot_token_tanimli": _gizli_deger_tanimli_mi(telegram_token),
        "telegram_chat_id_tanimli": _gizli_deger_tanimli_mi(telegram_chat_id),
        "imap_app_password_tanimli": _gizli_deger_tanimli_mi(imap_pass),
        "gmail_yapilandirildi": bool(imap_email and _gizli_deger_tanimli_mi(imap_pass)),
        "imap_email_maskeli": _eposta_maskele(imap_email),
        "imap_email": imap_email,
        "imap_host": _deger_getir("IMAP_HOST", dosya, "imap.gmail.com"),
        "imap_port": imap_port,
        "imap_folder": _deger_getir("IMAP_FOLDER", dosya, "INBOX"),
        "imap_mark_seen": _bool_cevir(_deger_getir("IMAP_MARK_SEEN", dosya, "false"), False),
        "imap_lookback_days": lookback_days,
        "tz": _deger_getir("TZ", dosya, "Europe/Istanbul"),
    }


def env_ayarlarini_guncelle(
    guncellemeler: dict[str, Any],
    env_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Gizli olmayan IMAP ve çalışma ayarlarını .env dosyasında günceller, gizli satırları korur."""
    hedef = env_path or DEFAULT_ENV_PATH

    dogrulanmis: dict[str, str] = {}
    for ham_anahtar, ham_deger in guncellemeler.items():
        if ham_deger is None:
            continue
        anahtar = ham_anahtar.strip().upper()
        if anahtar in GIZLI_ENV_ANAHTARLARI:
            raise ValueError(
                f"{anahtar} güvenlik nedeniyle yalnızca bulut ortam değişkenleri veya backend/.env üzerinden tanımlanabilir."
            )
        if anahtar not in GUNCELLENEBILIR_CALISMA_ANAHTARLARI:
            continue

        if anahtar == "IMAP_PORT":
            port = int(ham_deger)
            if not (1 <= port <= 65535):
                raise ValueError("IMAP_PORT 1 ile 65535 arasında olmalıdır.")
            dogrulanmis[anahtar] = str(port)
        elif anahtar == "IMAP_LOOKBACK_DAYS":
            gun = int(ham_deger)
            if not (1 <= gun <= 30):
                raise ValueError("IMAP_LOOKBACK_DAYS 1 ile 30 gün arasında olmalıdır.")
            dogrulanmis[anahtar] = str(gun)
        elif anahtar == "IMAP_MARK_SEEN":
            dogrulanmis[anahtar] = "true" if bool(ham_deger) else "false"
        else:
            dogrulanmis[anahtar] = str(ham_deger).strip()

    if hedef.exists():
        mevcut_satirlar = hedef.read_text(encoding="utf-8").splitlines()
    else:
        ornek_yol = BACKEND_DIR / ".env.example"
        mevcut_satirlar = (
            ornek_yol.read_text(encoding="utf-8").splitlines()
            if ornek_yol.exists()
            else []
        )

    yeni_satirlar: list[str] = []
    islenen_anahtarlar: set[str] = set()

    for satir in mevcut_satirlar:
        eslesme = _ENV_SATIR_DESENI.match(satir.strip())
        if eslesme and eslesme.group(1) in dogrulanmis:
            anahtar = eslesme.group(1)
            yeni_satirlar.append(f"{anahtar}={dogrulanmis[anahtar]}")
            islenen_anahtarlar.add(anahtar)
        else:
            yeni_satirlar.append(satir)

    for anahtar, deger in dogrulanmis.items():
        if anahtar not in islenen_anahtarlar:
            yeni_satirlar.append(f"{anahtar}={deger}")

    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text("\n".join(yeni_satirlar).rstrip() + "\n", encoding="utf-8")

    for anahtar, deger in dogrulanmis.items():
        os.environ[anahtar] = deger

    logger.info("Çalışma ayarları güncellendi: %s", ", ".join(sorted(dogrulanmis.keys())))
    return env_durumu_oku(hedef)


def sonraki_saat_basi_hesapla(
    simdi: Optional[datetime] = None,
    tz_adi: Optional[str] = None,
) -> str:
    """Bir sonraki saat başı (dakika=00, saniye=00) ISO zaman damgasını döndürür."""
    hedef_tz_adi = tz_adi or os.getenv("TZ", "Europe/Istanbul")
    try:
        tz = ZoneInfo(hedef_tz_adi)
    except Exception:
        tz = ZoneInfo("UTC")

    an = simdi.astimezone(tz) if (simdi and simdi.tzinfo) else (simdi or datetime.now(tz))
    if an.tzinfo is None:
        an = an.replace(tzinfo=tz)

    sonraki = an.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return sonraki.isoformat(timespec="seconds")


def ilanlari_filtrele_ve_sirala(
    ilanlar: list[dict[str, Any]],
    min_skor: Optional[int] = None,
    arama: Optional[str] = None,
    siralama: str = "yeni",
) -> list[dict[str, Any]]:
    """Veritabanından çekilen ilanları ek arama/skor ölçütlerine göre süzer ve sıralar."""
    sonuc = list(ilanlar)

    if min_skor is not None:
        sonuc = [
            item
            for item in sonuc
            if item.get("firsat_skoru") is not None and int(item["firsat_skoru"]) >= int(min_skor)
        ]

    if arama and arama.strip():
        sorgu = arama.strip().lower()
        sonuc = [
            item
            for item in sonuc
            if sorgu in str(item.get("baslik", "")).lower()
            or sorgu in str(item.get("konum", "")).lower()
            or sorgu in str(item.get("ilan_no", "")).lower()
            or sorgu in str(item.get("ai_yorumu", "")).lower()
        ]

    sira_norm = (siralama or "yeni").strip().lower()
    if sira_norm == "skor":
        sonuc.sort(
            key=lambda x: (
                x.get("firsat_skoru") is None,
                -(int(x["firsat_skoru"]) if x.get("firsat_skoru") is not None else -1),
                float(x.get("fiyat") or 0),
            )
        )
    elif sira_norm == "indirim":
        sonuc.sort(
            key=lambda x: (
                x.get("fark_yuzdesi") is None,
                float(x["fark_yuzdesi"]) if x.get("fark_yuzdesi") is not None else 9999.0,
            )
        )
    elif sira_norm == "fiyat_artan":
        sonuc.sort(key=lambda x: float(x.get("fiyat") or 0))
    elif sira_norm == "fiyat_azalan":
        sonuc.sort(key=lambda x: -float(x.get("fiyat") or 0))

    return sonuc


def frontend_dosya_yolu_coz(yol_parcasi: str, dist_dir: Optional[Path] = None) -> Optional[Path]:
    """SPA yönlendirmesi için `dist/` içinde güvenli dosya veya `index.html` yolunu çözer."""
    kok = (dist_dir or DEFAULT_DIST_DIR).resolve()
    if not kok.is_dir():
        return None

    temiz = yol_parcasi.lstrip("/")
    if temiz:
        aday = (kok / temiz).resolve()
        try:
            aday.relative_to(kok)
            if aday.is_file():
                return aday
        except ValueError:
            return None

    index_yolu = kok / "index.html"
    return index_yolu if index_yolu.is_file() else None


def imap_baglantisini_test_et(
    env_path: Optional[Path] = None,
    imap_host: Optional[str] = None,
    imap_port: Optional[int] = None,
    imap_folder: Optional[str] = None,
    imap_email: Optional[str] = None,
) -> tuple[bool, str]:
    """Sunucudaki IMAP_APP_PASSWORD ile gerçek Gmail IMAP SSL oturumunu ve klasörü doğrular."""
    hedef = env_path or DEFAULT_ENV_PATH
    dosya = _env_dosyasini_cozumle(hedef)

    host = (imap_host or _deger_getir("IMAP_HOST", dosya, "imap.gmail.com")).strip()
    port_str = str(imap_port) if imap_port else _deger_getir("IMAP_PORT", dosya, "993")
    try:
        port = int(port_str)
    except ValueError:
        port = 993
    klasor = (imap_folder or _deger_getir("IMAP_FOLDER", dosya, "INBOX")).strip() or "INBOX"
    eposta = (imap_email or _deger_getir("IMAP_EMAIL", dosya)).strip()
    sifre = _deger_getir("IMAP_APP_PASSWORD", dosya)

    if not eposta:
        return False, "IMAP_EMAIL tanımlı değil. Önce Gmail adresinizi kaydedin veya sunucu ortamına ekleyin."
    if not _gizli_deger_tanimli_mi(sifre):
        return False, "IMAP_APP_PASSWORD sunucu ortamında tanımlı değil. 16 haneli Google Uygulama Şifresini Render/Railway Variables veya backend/.env içine ekleyin."

    baglanti: Optional[imaplib.IMAP4_SSL] = None
    try:
        baglanti = imaplib.IMAP4_SSL(host, port, timeout=10)
        baglanti.login(eposta, sifre)
        durum_kodu, veri = baglanti.select(klasor, readonly=True)
        if durum_kodu != "OK":
            return False, f"Gmail oturumu açıldı ancak '{klasor}' klasörü seçilemedi."
        mesaj_sayisi = veri[0].decode("utf-8", errors="ignore") if veri and veri[0] else "0"
        return True, f"Gmail IMAP bağlantısı başarılı ({_eposta_maskele(eposta)} · {klasor}: {mesaj_sayisi} mesaj)."
    except imaplib.IMAP4.error as exc:
        logger.warning("IMAP kimlik doğrulama hatası: %s", exc)
        return False, "Gmail IMAP oturumu reddedildi. E-posta adresini ve 16 haneli Uygulama Şifresini kontrol edin."
    except (OSError, socket.timeout) as exc:
        logger.warning("IMAP ağ bağlantı hatası (%s:%s): %s", host, port, exc)
        return False, f"IMAP sunucusuna ({host}:{port}) ulaşılamadı. Sunucu adresini ve bağlantıyı kontrol edin."
    finally:
        if baglanti is not None:
            try:
                baglanti.logout()
            except Exception:
                pass


def gemini_baglantisini_test_et(env_path: Optional[Path] = None) -> tuple[bool, str]:
    """Sunucudaki GEMINI_API_KEY ile gemini-2.5-flash model erişimini doğrular."""
    hedef = env_path or DEFAULT_ENV_PATH
    dosya = _env_dosyasini_cozumle(hedef)
    api_key = _deger_getir("GEMINI_API_KEY", dosya)
    model_adi = _deger_getir("GEMINI_MODEL", dosya, "gemini-2.5-flash")

    if not _gizli_deger_tanimli_mi(api_key):
        return False, "GEMINI_API_KEY sunucu ortamında tanımlı değil. Render/Railway Environment Variables veya backend/.env içine ekleyin."

    istek = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model_adi}",
        headers={
            "x-goog-api-key": api_key,
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(istek, timeout=10) as yanit:
            govde = json.loads(yanit.read().decode("utf-8", errors="replace"))
            gorunen = govde.get("displayName") or model_adi
            return True, f"Gemini API bağlantısı doğrulandı ({gorunen} erişilebilir)."
    except urllib.error.HTTPError as exc:
        if exc.code in {400, 401, 403}:
            return False, f"Gemini API anahtarı geçersiz veya yetkisiz (HTTP {exc.code}). Anahtarı kontrol edin."
        return False, f"Gemini API doğrulaması başarısız oldu (HTTP {exc.code})."
    except (OSError, urllib.error.URLError) as exc:
        logger.warning("Gemini API ağ hatası: %s", exc)
        return False, "Gemini API sunucusuna ulaşılamadı. İnternet bağlantısını kontrol edin."


# ---------------------------------------------------------------------------
# FASTAPI UYGULAMASI, API UÇ NOKTALARI VE REACT DIST STATİK SUNUMU
# ---------------------------------------------------------------------------

try:
    from fastapi import FastAPI, HTTPException, Query
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel, Field, field_validator

    FASTAPI_MEVCUT = True
except ImportError:  # pragma: no cover - FastAPI kurulu olmayan test ortamı
    FASTAPI_MEVCUT = False


if FASTAPI_MEVCUT:

    class KriterOlusturIstegi(BaseModel):
        kategori: str = Field(..., description="konut veya arac")
        site_adi: str = Field(..., description="sahibinden, hepsiemlak, emlakjet, arabam")
        arama_url: str = Field(..., min_length=10)
        konum: str = Field(..., min_length=2, max_length=140)
        maks_fiyat: float = Field(..., gt=0)
        ozellikler: dict[str, Any] = Field(default_factory=dict)
        aktif_mi: bool = True

        @field_validator("kategori")
        @classmethod
        def _kategori_dogrula(cls, deger: str) -> str:
            norm = deger.strip().lower()
            if norm not in db.GECERLI_KATEGORILER:
                raise ValueError("Kategori 'konut' veya 'arac' olmalıdır.")
            return norm

        @field_validator("site_adi")
        @classmethod
        def _site_dogrula(cls, deger: str) -> str:
            norm = deger.strip().lower()
            if norm not in db.GECERLI_SITELER:
                raise ValueError("Geçersiz site adı.")
            return norm

        @field_validator("arama_url")
        @classmethod
        def _url_dogrula(cls, deger: str) -> str:
            temiz = deger.strip()
            if not temiz.startswith(("http://", "https://")):
                raise ValueError("Arama URL'si http:// veya https:// ile başlamalıdır.")
            return temiz

    class KriterDurumIstegi(BaseModel):
        aktif_mi: bool

    class ManuelTaramaIstegi(BaseModel):
        kriter_id: Optional[int] = None

    class AyarGuncelleIstegi(BaseModel):
        imap_host: Optional[str] = None
        imap_port: Optional[int] = Field(default=None, ge=1, le=65535)
        imap_folder: Optional[str] = None
        imap_email: Optional[str] = None
        imap_mark_seen: Optional[bool] = None
        imap_lookback_days: Optional[int] = Field(default=None, ge=1, le=30)
        tz: Optional[str] = None

    class UygulamaDurumu:
        def __init__(self) -> None:
            self.zamanlayici = ZamanlayiciYoneticisi()
            self.zamanlayici_aktif: bool = False
            self.son_rapor: Optional[dict[str, Any]] = None
            self.tarama_calisiyor: bool = False

    durum = UygulamaDurumu()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        db.init_db()
        if os.getenv("DISABLE_SCHEDULER", "0") != "1":
            try:
                durum.zamanlayici.baslat(acilista_calistir=False)
                durum.zamanlayici_aktif = True
            except Exception as exc:
                logger.warning("Zamanlayıcı başlatılamadı (manuel mod aktif): %s", exc)
                durum.zamanlayici_aktif = False
        try:
            yield
        finally:
            durum.zamanlayici.durdur()
            durum.zamanlayici_aktif = False

    app = FastAPI(
        title="İlan Radar 7/24 Bulut API",
        description="Gmail IMAP e-posta köprüsü, Gemini 2.5 Flash emsal analizi ve Telegram bildirimli 7/24 ilan takip sunucusu",
        version="2.0.0",
        lifespan=lifespan,
    )

    izinli_kaynaklar = [
        kaynak.strip()
        for kaynak in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if kaynak.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=izinli_kaynaklar,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/healthz")
    def saglik_kontrolu() -> dict[str, Any]:
        """Render.com ve Railway sağlık kontrolleri için hafif durum yanıtı."""
        return {
            "durum": "ok",
            "mod": "imap_cloud",
            "zamanlayici_aktif": durum.zamanlayici_aktif,
            "db_path": str(db.aktif_db_yolunu_getir()),
            "dist_hazir": (DEFAULT_DIST_DIR / "index.html").is_file(),
        }

    @app.get("/api/durum")
    def sistem_durumu() -> dict[str, Any]:
        ozet = db.ozet_istatistikleri_getir()
        sonraki = durum.zamanlayici.sonraki_calisma_zamani() or sonraki_saat_basi_hesapla()
        son_rapor = (
            durum.zamanlayici.son_rapor.ozet_sozluk()
            if durum.zamanlayici.son_rapor is not None
            else durum.son_rapor
        )
        return {
            **ozet,
            "veri_kaynagi_modu": "imap",
            "zamanlayici_aktif": durum.zamanlayici_aktif,
            "tarama_calisiyor": durum.tarama_calisiyor,
            "sonraki_tarama_zamani": sonraki,
            "sunucu_zamani": datetime.now().isoformat(timespec="seconds"),
            "son_rapor": son_rapor,
        }

    @app.get("/api/kriterler")
    def kriterleri_getir(
        sadece_aktif: bool = Query(default=False),
        kategori: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        kriterler = db.kriterleri_listele(sadece_aktif=sadece_aktif, kategori=kategori)
        return {"kriterler": kriterler, "toplam": len(kriterler)}

    @app.post("/api/kriterler", status_code=201)
    def yeni_kriter_ekle(istek: KriterOlusturIstegi) -> dict[str, Any]:
        try:
            kriter_id = db.kriter_ekle(
                kategori=istek.kategori,
                site_adi=istek.site_adi,
                arama_url=istek.arama_url,
                konum=istek.konum,
                maks_fiyat=istek.maks_fiyat,
                ozellikler=istek.ozellikler,
                aktif_mi=istek.aktif_mi,
            )
            kayit = db.kriter_getir(kriter_id)
            return {"mesaj": "Arama kriteri başarıyla eklendi.", "kriter": kayit}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Kriter ekleme hatası: %s", exc)
            raise HTTPException(status_code=500, detail="Kriter eklenirken sunucu hatası oluştu.") from exc

    @app.put("/api/kriterler/{kriter_id}")
    def kriter_duzenle(kriter_id: int, istek: KriterOlusturIstegi) -> dict[str, Any]:
        try:
            guncellendi = db.kriter_guncelle(
                kriter_id=kriter_id,
                kategori=istek.kategori,
                site_adi=istek.site_adi,
                arama_url=istek.arama_url,
                konum=istek.konum,
                maks_fiyat=istek.maks_fiyat,
                ozellikler=istek.ozellikler,
                aktif_mi=istek.aktif_mi,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        if not guncellendi:
            raise HTTPException(status_code=404, detail=f"Kriter #{kriter_id} bulunamadı.")

        kayit = db.kriter_getir(kriter_id)
        return {"mesaj": "Arama kriteri güncellendi.", "kriter": kayit}

    @app.patch("/api/kriterler/{kriter_id}/durum")
    def kriter_durumu_degistir(kriter_id: int, istek: KriterDurumIstegi) -> dict[str, Any]:
        guncellendi = db.kriter_durum_guncelle(kriter_id=kriter_id, aktif_mi=istek.aktif_mi)
        if not guncellendi:
            raise HTTPException(status_code=404, detail=f"Kriter #{kriter_id} bulunamadı.")
        kayit = db.kriter_getir(kriter_id)
        return {"mesaj": "Kriter durumu güncellendi.", "kriter": kayit}

    @app.delete("/api/kriterler/{kriter_id}")
    def kriter_kaldir(kriter_id: int) -> dict[str, Any]:
        silindi = db.kriter_sil(kriter_id)
        if not silindi:
            raise HTTPException(status_code=404, detail=f"Kriter #{kriter_id} bulunamadı.")
        return {"mesaj": f"Kriter #{kriter_id} silindi.", "silinen_id": kriter_id}

    @app.get("/api/ilanlar")
    def ilanlari_getir(
        kriter_id: Optional[int] = Query(default=None),
        site_adi: Optional[str] = Query(default=None),
        kategori: Optional[str] = Query(default=None),
        durum_filtre: Optional[str] = Query(default=None, alias="durum"),
        min_skor: Optional[int] = Query(default=None, ge=1, le=10),
        arama: Optional[str] = Query(default=None),
        siralama: str = Query(default="yeni"),
        limit: int = Query(default=100, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        ham_liste = db.ilanlari_listele(
            kriter_id=kriter_id,
            site_adi=site_adi,
            kategori=kategori,
            durum=durum_filtre,
            limit=limit,
            offset=offset,
        )
        filtreli = ilanlari_filtrele_ve_sirala(
            ham_liste,
            min_skor=min_skor,
            arama=arama,
            siralama=siralama,
        )
        return {"ilanlar": filtreli, "toplam": len(filtreli)}

    @app.post("/api/tara-simdi")
    async def simdi_tara(istek: Optional[ManuelTaramaIstegi] = None) -> dict[str, Any]:
        if durum.tarama_calisiyor:
            raise HTTPException(
                status_code=409,
                detail="Şu anda devam eden bir tarama işlemi var. Lütfen tamamlanmasını bekleyin.",
            )

        durum.tarama_calisiyor = True
        try:
            kriter_id = istek.kriter_id if istek else None
            rapor: TaramaRaporu = await asyncio.to_thread(
                manuel_tarama_calistir,
                kriter_id=kriter_id,
            )
            ozet = rapor.ozet_sozluk()
            durum.son_rapor = ozet
            return {
                "mesaj": "Gmail IMAP manuel tarama döngüsü tamamlandı.",
                "rapor": ozet,
            }
        except Exception as exc:
            logger.exception("Manuel tarama sırasında beklenmeyen hata: %s", exc)
            raise HTTPException(
                status_code=500,
                detail=f"Manuel tarama çalıştırılamadı: {exc}",
            ) from exc
        finally:
            durum.tarama_calisiyor = False

    @app.get("/api/ayarlar")
    def ayarlari_getir() -> dict[str, Any]:
        return env_durumu_oku()

    @app.put("/api/ayarlar")
    def ayarlari_guncelle_endpoint(istek: AyarGuncelleIstegi) -> dict[str, Any]:
        try:
            guncel = env_ayarlarini_guncelle(
                {
                    "IMAP_HOST": istek.imap_host,
                    "IMAP_PORT": istek.imap_port,
                    "IMAP_FOLDER": istek.imap_folder,
                    "IMAP_EMAIL": istek.imap_email,
                    "IMAP_MARK_SEEN": istek.imap_mark_seen,
                    "IMAP_LOOKBACK_DAYS": istek.imap_lookback_days,
                    "TZ": istek.tz,
                }
            )
            return {
                "mesaj": "Gmail IMAP çalışma ayarları kaydedildi.",
                "ayarlar": guncel,
            }
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except OSError as exc:
            logger.exception(".env yazma hatası: %s", exc)
            raise HTTPException(status_code=500, detail="backend/.env dosyası güncellenemedi.") from exc

    @app.post("/api/ayarlar/imap-test")
    async def imap_baglanti_testi(istek: Optional[AyarGuncelleIstegi] = None) -> dict[str, Any]:
        basarili, mesaj = await asyncio.to_thread(
            imap_baglantisini_test_et,
            imap_host=istek.imap_host if istek else None,
            imap_port=istek.imap_port if istek else None,
            imap_folder=istek.imap_folder if istek else None,
            imap_email=istek.imap_email if istek else None,
        )
        return {"mesaj": mesaj, "basarili": basarili}

    @app.post("/api/ayarlar/gemini-test")
    async def gemini_baglanti_testi() -> dict[str, Any]:
        basarili, mesaj = await asyncio.to_thread(gemini_baglantisini_test_et)
        return {"mesaj": mesaj, "basarili": basarili}

    @app.post("/api/ayarlar/telegram-test")
    async def telegram_baglanti_testi() -> dict[str, Any]:
        bildirimci = TelegramBildirimci()
        basarili = await asyncio.to_thread(bildirimci.test_mesaji_gonder)
        if not basarili:
            return {
                "mesaj": "Telegram test mesajı gönderilemedi. Ortam değişkenlerindeki TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID değerlerini kontrol edin.",
                "basarili": False,
            }
        return {"mesaj": "Telegram test mesajı başarıyla gönderildi.", "basarili": True}

    # -----------------------------------------------------------------------
    # DERLENMİŞ REACT FRONTEND (`dist/`) TEK SUNUCU YAYINI (StaticFiles + SPA)
    # -----------------------------------------------------------------------
    _assets_dir = DEFAULT_DIST_DIR / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="frontend-assets")

    @app.get("/", include_in_schema=False)
    def frontend_anasayfa():
        dosya = frontend_dosya_yolu_coz("", DEFAULT_DIST_DIR)
        if dosya is None:
            return {
                "mesaj": "İlan Radar API çalışıyor. React arayüzünü yayınlamak için 'npm run build' çalıştırın.",
                "docs": "/docs",
                "healthz": "/healthz",
            }
        return FileResponse(dosya)

    @app.get("/{tam_yol:path}", include_in_schema=False)
    def frontend_spa_yakala(tam_yol: str):
        if tam_yol.startswith("api/") or tam_yol == "api":
            raise HTTPException(status_code=404, detail="API uç noktası bulunamadı.")
        dosya = frontend_dosya_yolu_coz(tam_yol, DEFAULT_DIST_DIR)
        if dosya is None:
            raise HTTPException(
                status_code=404,
                detail="Derlenmiş frontend (`dist/index.html`) bulunamadı. Önce 'npm run build' çalıştırın.",
            )
        return FileResponse(dosya)


if __name__ == "__main__":  # pragma: no cover
    if not FASTAPI_MEVCUT:
        raise SystemExit(
            "FastAPI kurulu değil. Lütfen önce 'pip install -r backend/requirements.txt' çalıştırın."
        )
    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", os.getenv("API_PORT", "8000"))),
        reload=os.getenv("API_RELOAD", "false").lower() == "true",
    )
