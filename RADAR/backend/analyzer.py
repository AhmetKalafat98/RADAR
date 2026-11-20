"""Google GenAI SDK (`google-genai`) ve `gemini-2.5-flash` ile emsal analiz motoru.

Görev Akışı:
    1. Yeni ilanı SQLite `ilanlar` havuzunda tekil olarak garanti altına alır.
    2. Aynı kategori ve konumdaki/modeldeki en yakın son 20 emsali SQLite'tan çeker.
    3. Konut için m² birim fiyat, kat, bina yaşı ve konum; araç için km, model yılı,
       hasar/tramer ve paket donanımı metriklerini hazırlayıp Gemini'ye gönderir.
    4. `response_mime_type="application/json"` ile kesin JSON çıktı alır:
       `emsal_ortalama_fiyat`, `fark_yuzdesi`, `firsat_skoru` (1-10),
       `durum` (FIRSAT/NORMAL/PAHALI), `ai_yorumu` (en fazla 3 cümle).
    5. Yeterli emsal yoksa bunu analizde açıkça belirtir ve ilanı gelecekteki
       kıyaslamalar için veritabanı havuzunda tutar.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:  # pragma: no cover - python-dotenv opsiyonel
    pass

from backend import database as db

logger = logging.getLogger("ilan_radar.analyzer")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )

DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
YETERLI_EMSAL_ESIGI = 3
MAKS_EMSAL_SAYISI = 20
GECERLI_DURUMLAR = frozenset({"FIRSAT", "NORMAL", "PAHALI"})


class AnalizHatasi(RuntimeError):
    """Gemini API çağrısı veya JSON doğrulama başarısız olduğunda fırlatılır."""


@dataclass(slots=True)
class AnalizSonucu:
    """Gemini API'den doğrulanan kesin emsal analiz çıktısı."""

    ilan_no: str
    emsal_ortalama_fiyat: float
    fark_yuzdesi: float
    firsat_skoru: int
    durum: str
    ai_yorumu: str
    emsal_sayisi: int
    yeterli_emsal_var_mi: bool

    def sozluge_cevir(self) -> dict[str, Any]:
        return {
            "ilan_no": self.ilan_no,
            "emsal_ortalama_fiyat": self.emsal_ortalama_fiyat,
            "fark_yuzdesi": self.fark_yuzdesi,
            "firsat_skoru": self.firsat_skoru,
            "durum": self.durum,
            "ai_yorumu": self.ai_yorumu,
            "emsal_sayisi": self.emsal_sayisi,
            "yeterli_emsal_var_mi": self.yeterli_emsal_var_mi,
        }


# ---------------------------------------------------------------------------
# EMSAL HAZIRLAMA VE METRİK HESAPLAMA
# ---------------------------------------------------------------------------


def _cumleleri_sinirla(metin: str, maks_cumle: int = 3) -> str:
    """AI yorumunun en fazla 3 cümle olmasını garanti eder."""
    temiz = " ".join(metin.strip().split())
    if not temiz:
        return "Emsal verileri incelendi."
    cumleler = re.split(r"(?<=[.!?])\s+", temiz)
    secilen = [c.strip() for c in cumleler if c.strip()][:maks_cumle]
    sonuc = " ".join(secilen)
    if sonuc and sonuc[-1] not in ".!?":
        sonuc += "."
    return sonuc


def _arac_model_anahtar_kelimeleri(ilan: dict[str, Any]) -> set[str]:
    """Araç başlığı veya özelliklerinden marka/model kıyas anahtar kelimelerini çıkarır."""
    ham = f"{ilan.get('baslik', '')} {ilan.get('ozellikler', {}).get('marka', '')} {ilan.get('ozellikler', {}).get('model', '')}"
    kelimeler = re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]+", ham.lower())
    gereksiz = {
        "satilik",
        "satılık",
        "sahibinden",
        "galeriden",
        "acil",
        "temiz",
        "hatasiz",
        "hatasız",
        "boyasiz",
        "boyasız",
        "otomatik",
        "manuel",
        "benzin",
        "dizel",
        "model",
        "tl",
        "km",
    }
    return {k for k in kelimeler if len(k) >= 3 and not k.isdigit() and k not in gereksiz}


def emsalleri_hazirla(
    ilan: dict[str, Any],
    kategori: str,
    limit: int = MAKS_EMSAL_SAYISI,
    db_path: Optional[str | Path] = None,
) -> list[dict[str, Any]]:
    """Aynı kategori ve konum/modeldeki en yakın son 20 emsali SQLite'tan getirir."""
    kategori_norm = kategori.strip().lower()
    havuz_limiti = limit * 2 if kategori_norm == "arac" else limit

    emsaller = db.emsal_ilanlari_getir(
        ilan_no=str(ilan["ilan_no"]),
        kategori=kategori_norm,
        konum=str(ilan.get("konum") or ""),
        metrekare_veya_km=ilan.get("metrekare_veya_km"),
        yil=ilan.get("yil"),
        limit=havuz_limiti,
        db_path=db_path,
    )

    # Araç kategorisinde aynı marka/model eşleşmesi yüksek emsalleri öne al
    if kategori_norm == "arac" and emsaller:
        hedef_kelimeler = _arac_model_anahtar_kelimeleri(ilan)
        if hedef_kelimeler:
            emsaller.sort(
                key=lambda item: (
                    -len(hedef_kelimeler & _arac_model_anahtar_kelimeleri(item)),
                    abs(float(item.get("metrekare_veya_km") or 0) - float(ilan.get("metrekare_veya_km") or 0)),
                )
            )

    return emsaller[:limit]


def _ilan_ozetini_hazirla(ilan: dict[str, Any], kategori: str) -> dict[str, Any]:
    """İlanı Gemini istemi için temiz, birim hesaplı yapıya dönüştürür."""
    fiyat = float(ilan["fiyat"])
    olcu = ilan.get("metrekare_veya_km")
    ozellikler = ilan.get("ozellikler") if isinstance(ilan.get("ozellikler"), dict) else {}

    ozet: dict[str, Any] = {
        "ilan_no": str(ilan["ilan_no"]),
        "site_adi": ilan.get("site_adi"),
        "baslik": ilan.get("baslik"),
        "fiyat_tl": round(fiyat, 2),
        "konum": ilan.get("konum"),
        "yil": ilan.get("yil"),
        "ozellikler": ozellikler,
    }

    if kategori == "konut":
        ozet["metrekare"] = float(olcu) if olcu is not None else None
        if olcu and float(olcu) > 0:
            ozet["m2_birim_fiyat_tl"] = round(fiyat / float(olcu), 2)
    else:
        ozet["kilometre"] = float(olcu) if olcu is not None else None

    return ozet


# ---------------------------------------------------------------------------
# GEMINI İSTEMİ VE KATI JSON DOĞRULAMA
# ---------------------------------------------------------------------------


def analiz_istemi_olustur(
    ilan: dict[str, Any],
    emsaller: list[dict[str, Any]],
    kategori: str,
    emsal_istatistik: dict[str, Any],
    yeterli_emsal_var_mi: bool,
) -> tuple[str, str]:
    """Kategoriye özgü sistem talimatı ve emsal kıyaslama kullanıcı istemi üretir."""
    kategori_norm = kategori.strip().lower()

    if kategori_norm == "konut":
        kriter_odagi = (
            "Konut değerlendirmesinde mutlaka m² birim fiyatı (TL/m²), kat bilgisi, "
            "bina yaşı/yapım yılı, oda sayısı ve konum (il/ilçe/mahalle) faktörlerini "
            "emsallerle kıyasla."
        )
    else:
        kriter_odagi = (
            "Araç değerlendirmesinde mutlaka kilometre (km), model yılı, hasar/tramer/"
            "boya-değişen durumu, vites/yakıt tipi ve donanım paketini emsallerle kıyasla."
        )

    sistem_talimati = (
        "Sen Türkiye emlak ve ikinci el araç piyasasında uzman kıdemli bir değerleme analistisin. "
        f"{kriter_odagi} "
        "Yalnızca verilen veritabanı emsallerine dayan; uydurma fiyat veya olmayan özellik ekleme. "
        "fark_yuzdesi hesabında ((ilan_fiyati - emsal_ortalama_fiyat) / emsal_ortalama_fiyat) * 100 "
        "formülünü kullan (negatif değer ilanın emsallerden ucuz olduğunu gösterir). "
        "firsat_skoru 1 (çok pahalı/riskli) ile 10 (kaçırılmayacak fırsat) arasında tam sayı olmalıdır. "
        "durum alanı yalnızca FIRSAT, NORMAL veya PAHALI değerlerinden biri olmalıdır. "
        "ai_yorumu en fazla 3 cümlelik net, ölçülü ve Türkçe bir değerlendirme olmalıdır. "
        "Yanıtı kesinlikle belirtilen JSON şemasında döndür."
    )

    emsal_uyarisi = (
        f"Veritabanında yalnızca {len(emsaller)} adet emsal bulunduğu için emsal havuzu "
        f"henüz yetersizdir (asgari {YETERLI_EMSAL_ESIGI} emsal önerilir). "
        "Bunu ai_yorumu içinde açıkça belirt ve ilanın gelecekteki kıyaslamalar için "
        "havuza eklendiğini vurgula."
        if not yeterli_emsal_var_mi
        else f"Veritabanında kıyaslama için {len(emsaller)} adet güncel emsal bulunmaktadır."
    )

    icerik_verisi = {
        "kategori": kategori_norm,
        "emsal_durumu_notu": emsal_uyarisi,
        "hedef_ilan": _ilan_ozetini_hazirla(ilan, kategori_norm),
        "emsal_ozet_istatistikleri": emsal_istatistik,
        "emsal_ilanlar": [_ilan_ozetini_hazirla(e, kategori_norm) for e in emsaller[:MAKS_EMSAL_SAYISI]],
        "istenen_json_alanlari": {
            "emsal_ortalama_fiyat": "float (TL cinsinden emsal ortalama fiyatı)",
            "fark_yuzdesi": "float (negatif değer ucuz, pozitif değer pahalı)",
            "firsat_skoru": "integer (1-10 arası)",
            "durum": "FIRSAT | NORMAL | PAHALI",
            "ai_yorumu": "string (en fazla 3 cümle net Türkçe değerlendirme)",
        },
    }

    kullanici_istemi = (
        "Aşağıdaki yeni ilanı verilen emsallerle kıyaslayıp istenen JSON çıktısını üret:\n"
        + json.dumps(icerik_verisi, ensure_ascii=False, indent=2)
    )
    return sistem_talimati, kullanici_istemi


def analiz_json_dogrula(
    ham_json_metni: str,
    ilan_no: str,
    emsal_sayisi: int,
    yeterli_emsal_var_mi: bool,
) -> AnalizSonucu:
    """Gemini'den dönen katı JSON yanıtını ayrıştırır ve iş kurallarına göre doğrular."""
    if not ham_json_metni or not ham_json_metni.strip():
        raise AnalizHatasi("Gemini API boş yanıt döndürdü.")

    temiz_metin = ham_json_metni.strip()
    if temiz_metin.startswith("```"):
        temiz_metin = re.sub(r"^```(?:json)?\s*|\s*```$", "", temiz_metin, flags=re.IGNORECASE)

    try:
        veri = json.loads(temiz_metin)
    except json.JSONDecodeError as exc:
        raise AnalizHatasi(f"Gemini yanıtı geçerli JSON değil: {exc}") from exc

    if not isinstance(veri, dict):
        raise AnalizHatasi("Gemini JSON çıktısı bir nesne olmalıdır.")

    zorunlu_alanlar = (
        "emsal_ortalama_fiyat",
        "fark_yuzdesi",
        "firsat_skoru",
        "durum",
        "ai_yorumu",
    )
    eksikler = [alan for alan in zorunlu_alanlar if alan not in veri]
    if eksikler:
        raise AnalizHatasi(f"Gemini JSON çıktısında eksik alanlar var: {', '.join(eksikler)}")

    try:
        emsal_ortalama = round(float(veri["emsal_ortalama_fiyat"]), 2)
        fark_yuzdesi = round(float(veri["fark_yuzdesi"]), 2)
        firsat_skoru = int(round(float(veri["firsat_skoru"])))
    except (TypeError, ValueError) as exc:
        raise AnalizHatasi(f"Gemini sayısal alanları geçersiz: {exc}") from exc

    if not (1 <= firsat_skoru <= 10):
        raise AnalizHatasi(f"firsat_skoru 1 ile 10 arasında olmalıdır (gelen: {firsat_skoru}).")

    durum = str(veri["durum"]).strip().upper()
    if durum not in GECERLI_DURUMLAR:
        raise AnalizHatasi(f"Geçersiz durum değeri: '{durum}'. İzin verilenler: FIRSAT, NORMAL, PAHALI.")

    ai_yorumu = _cumleleri_sinirla(str(veri["ai_yorumu"]), maks_cumle=3)
    if not yeterli_emsal_var_mi and "emsal" not in ai_yorumu.lower():
        ai_yorumu = _cumleleri_sinirla(
            f"Veritabanında yeterli emsal ({emsal_sayisi}) bulunmamaktadır. {ai_yorumu}",
            maks_cumle=3,
        )

    return AnalizSonucu(
        ilan_no=str(ilan_no).strip(),
        emsal_ortalama_fiyat=emsal_ortalama,
        fark_yuzdesi=fark_yuzdesi,
        firsat_skoru=firsat_skoru,
        durum=durum,
        ai_yorumu=ai_yorumu,
        emsal_sayisi=emsal_sayisi,
        yeterli_emsal_var_mi=yeterli_emsal_var_mi,
    )


# ---------------------------------------------------------------------------
# GEMINI İSTEMCİSİ VE ANALİZ SERVİSİ
# ---------------------------------------------------------------------------


def _gemini_json_cagir(
    sistem_talimati: str,
    kullanici_istemi: str,
    model: str = DEFAULT_GEMINI_MODEL,
    api_key: Optional[str] = None,
    maks_deneme: int = 3,
) -> str:
    """`google-genai` SDK üzerinden `gemini-2.5-flash` ile katı JSON yanıt üretir."""
    anahtar = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    if not anahtar:
        raise AnalizHatasi(
            "GEMINI_API_KEY ortam değişkeni tanımlı değil. Lütfen backend/.env dosyasını kontrol edin."
        )

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise AnalizHatasi(
            "google-genai paketi kurulu değil. Lütfen 'pip install -r backend/requirements.txt' çalıştırın."
        ) from exc

    client = genai.Client(api_key=anahtar)

    yanit_semasi = types.Schema(
        type=types.Type.OBJECT,
        required=[
            "emsal_ortalama_fiyat",
            "fark_yuzdesi",
            "firsat_skoru",
            "durum",
            "ai_yorumu",
        ],
        properties={
            "emsal_ortalama_fiyat": types.Schema(type=types.Type.NUMBER),
            "fark_yuzdesi": types.Schema(type=types.Type.NUMBER),
            "firsat_skoru": types.Schema(type=types.Type.INTEGER),
            "durum": types.Schema(
                type=types.Type.STRING,
                enum=["FIRSAT", "NORMAL", "PAHALI"],
            ),
            "ai_yorumu": types.Schema(type=types.Type.STRING),
        },
    )

    son_hata: Optional[Exception] = None
    for deneme in range(1, maks_deneme + 1):
        try:
            response = client.models.generate_content(
                model=model,
                contents=kullanici_istemi,
                config=types.GenerateContentConfig(
                    system_instruction=sistem_talimati,
                    response_mime_type="application/json",
                    response_schema=yanit_semasi,
                    temperature=0.2,
                ),
            )
            metin = getattr(response, "text", None)
            if metin and metin.strip():
                return metin.strip()
            raise AnalizHatasi("Gemini API metin içeriği döndürmedi.")
        except Exception as exc:
            son_hata = exc
            logger.warning(
                "Gemini API çağrısı başarısız (deneme %d/%d, model=%s): %s",
                deneme,
                maks_deneme,
                model,
                exc,
            )
            if deneme < maks_deneme:
                time.sleep(1.5 * deneme)

    raise AnalizHatasi(f"Gemini API çağrısı {maks_deneme} denemede başarısız oldu: {son_hata}")


class EmsalAnalizci:
    """Yeni ilanları SQLite emsalleri ve Gemini 2.5 Flash ile değerlendiren servis."""

    def __init__(
        self,
        model: str = DEFAULT_GEMINI_MODEL,
        api_key: Optional[str] = None,
        min_emsal_sayisi: int = YETERLI_EMSAL_ESIGI,
        emsal_limiti: int = MAKS_EMSAL_SAYISI,
        db_path: Optional[str | Path] = None,
        gemini_cagri_fn: Optional[Callable[[str, str], str]] = None,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.min_emsal_sayisi = max(1, int(min_emsal_sayisi))
        self.emsal_limiti = max(1, int(emsal_limiti))
        self.db_path = db_path
        self._gemini_cagri_fn = gemini_cagri_fn

    def _ilan_havuzda_garantile(self, ilan: dict[str, Any], kriter: dict[str, Any]) -> None:
        """İlan henüz SQLite havuzunda değilse gelecekteki emsal kıyaslamaları için kaydeder."""
        ilan_no = str(ilan["ilan_no"]).strip()
        if db.ilan_var_mi(ilan_no, db_path=self.db_path):
            return
        db.ilan_ekle(
            ilan_no=ilan_no,
            kriter_id=int(kriter["id"]),
            site_adi=str(ilan["site_adi"]),
            baslik=str(ilan["baslik"]),
            fiyat=float(ilan["fiyat"]),
            konum=str(ilan["konum"]),
            url=str(ilan["url"]),
            metrekare_veya_km=ilan.get("metrekare_veya_km"),
            yil=ilan.get("yil"),
            ozellikler=ilan.get("ozellikler") or {},
            db_path=self.db_path,
        )

    def ilan_analiz_et(
        self,
        ilan: dict[str, Any],
        kriter: dict[str, Any],
        emsaller: Optional[list[dict[str, Any]]] = None,
        veritabanina_kaydet: bool = True,
    ) -> AnalizSonucu:
        """Verilen ilanı son 20 emsalle kıyaslar, sonucu SQLite `analizler` tablosuna yazar."""
        ilan_no = str(ilan["ilan_no"]).strip()
        kategori = str(kriter.get("kategori") or ilan.get("kategori") or "konut").strip().lower()

        self._ilan_havuzda_garantile(ilan, kriter)

        secili_emsaller = (
            emsaller[: self.emsal_limiti]
            if emsaller is not None
            else emsalleri_hazirla(
                ilan=ilan,
                kategori=kategori,
                limit=self.emsal_limiti,
                db_path=self.db_path,
            )
        )
        emsal_sayisi = len(secili_emsaller)
        yeterli_emsal = emsal_sayisi >= self.min_emsal_sayisi
        emsal_istatistik = db.emsal_istatistikleri_hesapla(secili_emsaller, kategori=kategori)

        # Veritabanında hiç emsal yoksa uydurma piyasa ortalaması üretmek yerine
        # bunu analizde açıkça belirtip ilanı gelecek kıyaslamalar için havuzda tut.
        if emsal_sayisi == 0:
            sonuc = AnalizSonucu(
                ilan_no=ilan_no,
                emsal_ortalama_fiyat=0.0,
                fark_yuzdesi=0.0,
                firsat_skoru=5,
                durum="NORMAL",
                ai_yorumu=(
                    "Veritabanında bu kategori ve konum/model için henüz yeterli emsal ilan "
                    "bulunmadığından fiyat kıyaslaması yapılamadı. İlan gelecekteki emsal "
                    "analizleri için veritabanı havuzuna kaydedildi."
                ),
                emsal_sayisi=0,
                yeterli_emsal_var_mi=False,
            )
            if veritabanina_kaydet:
                db.analiz_kaydet(
                    ilan_no=sonuc.ilan_no,
                    emsal_ortalama_fiyat=sonuc.emsal_ortalama_fiyat,
                    fark_yuzdesi=sonuc.fark_yuzdesi,
                    firsat_skoru=sonuc.firsat_skoru,
                    durum=sonuc.durum,
                    ai_yorumu=sonuc.ai_yorumu,
                    bildirim_gonderildi_mi=False,
                    db_path=self.db_path,
                )
            logger.info("Yetersiz emsal (0) nedeniyle havuza kaydedildi: ilan_no=%s", ilan_no)
            return sonuc

        sistem_talimati, kullanici_istemi = analiz_istemi_olustur(
            ilan=ilan,
            emsaller=secili_emsaller,
            kategori=kategori,
            emsal_istatistik=emsal_istatistik,
            yeterli_emsal_var_mi=yeterli_emsal,
        )

        try:
            if self._gemini_cagri_fn is not None:
                ham_json = self._gemini_cagri_fn(sistem_talimati, kullanici_istemi)
            else:
                ham_json = _gemini_json_cagir(
                    sistem_talimati=sistem_talimati,
                    kullanici_istemi=kullanici_istemi,
                    model=self.model,
                    api_key=self.api_key,
                )

            sonuc = analiz_json_dogrula(
                ham_json_metni=ham_json,
                ilan_no=ilan_no,
                emsal_sayisi=emsal_sayisi,
                yeterli_emsal_var_mi=yeterli_emsal,
            )
        except AnalizHatasi:
            raise
        except Exception as exc:
            logger.exception("İlan analizi sırasında beklenmeyen hata (ilan_no=%s): %s", ilan_no, exc)
            raise AnalizHatasi(f"İlan analizi tamamlanamadı: {exc}") from exc

        if veritabanina_kaydet:
            db.analiz_kaydet(
                ilan_no=sonuc.ilan_no,
                emsal_ortalama_fiyat=sonuc.emsal_ortalama_fiyat,
                fark_yuzdesi=sonuc.fark_yuzdesi,
                firsat_skoru=sonuc.firsat_skoru,
                durum=sonuc.durum,
                ai_yorumu=sonuc.ai_yorumu,
                bildirim_gonderildi_mi=False,
                db_path=self.db_path,
            )

        logger.info(
            "AI emsal analizi tamamlandı (ilan_no=%s, emsal=%d, skor=%d/10, durum=%s, fark=%.2f%%)",
            sonuc.ilan_no,
            sonuc.emsal_sayisi,
            sonuc.firsat_skoru,
            sonuc.durum,
            sonuc.fark_yuzdesi,
        )
        return sonuc

    def bekleyen_ilanlari_analiz_et(self, limit: int = 50) -> list[AnalizSonucu]:
        """Henüz analizi yapılmamış tüm yeni ilanları toplu olarak analiz eder."""
        analizsizler = db.analizsiz_ilanlari_getir(limit=limit, db_path=self.db_path)
        sonuclar: list[AnalizSonucu] = []

        for ilan in analizsizler:
            kriter = db.kriter_getir(int(ilan["kriter_id"]), db_path=self.db_path)
            if not kriter:
                continue
            try:
                sonuc = self.ilan_analiz_et(ilan=ilan, kriter=kriter)
                sonuclar.append(sonuc)
            except AnalizHatasi as exc:
                logger.error("Toplu analizde ilan atlandı (ilan_no=%s): %s", ilan["ilan_no"], exc)

        return sonuclar
