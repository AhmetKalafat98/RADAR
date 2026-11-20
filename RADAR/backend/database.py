"""SQLite veritabanı yönetimi, şema kurulumu ve emsal sorgu katmanı.

Tablolar:
    - arama_kriterleri: Kullanıcının takip ettiği konut/araç arama URL ve filtreleri
    - ilanlar: Sitelerden yakalanan tekil ilan kayıtları (ilan_no UNIQUE)
    - analizler: Emsal kıyaslama ve Gemini AI fırsat skorlama sonuçları
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from typing import Any, Iterator, Optional

logger = logging.getLogger("ilan_radar.database")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )

GECERLI_KATEGORILER = frozenset({"konut", "arac"})
GECERLI_SITELER = frozenset({"sahibinden", "hepsiemlak", "emlakjet", "arabam"})
GECERLI_DURUMLAR = frozenset({"FIRSAT", "NORMAL", "PAHALI"})

def _sqlite_yolu_cozumle(ham_deger: str) -> Path:
    """DATABASE_URL (sqlite:///...) veya düz dosya yolunu yerel SQLite Path nesnesine çevirir."""
    temiz = ham_deger.strip()
    if temiz == ":memory:" or temiz in {"sqlite:///:memory:", "sqlite://"}:
        return Path(":memory:")

    kucuk = temiz.lower()
    if kucuk.startswith("sqlite:///"):
        # sqlite:////var/data/ilan_takip.db -> /var/data/ilan_takip.db
        # sqlite:///data/ilan_takip.db      -> data/ilan_takip.db
        yol_parcasi = temiz[len("sqlite:///") :]
        return Path(yol_parcasi)
    if "://" in temiz:
        raise ValueError(
            f"Desteklenmeyen DATABASE_URL şeması: '{temiz.split('://', 1)[0]}'. "
            "SQLite için 'sqlite:////var/data/ilan_takip.db' veya 'DB_PATH=/var/data/ilan_takip.db' kullanın."
        )
    return Path(temiz)


def aktif_db_yolunu_getir() -> Path:
    """Ortam değişkenlerinden (DATABASE_URL > DB_PATH > varsayılan) aktif SQLite yolunu döndürür."""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        return _sqlite_yolu_cozumle(database_url)

    env_db_path = os.getenv("DB_PATH", "").strip()
    if env_db_path:
        return _sqlite_yolu_cozumle(env_db_path)

    return Path(__file__).resolve().parent / "data" / "ilan_takip.db"


DEFAULT_DB_PATH = aktif_db_yolunu_getir()

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS arama_kriterleri (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kategori TEXT NOT NULL CHECK(kategori IN ('konut', 'arac')),
    site_adi TEXT NOT NULL CHECK(site_adi IN ('sahibinden', 'hepsiemlak', 'emlakjet', 'arabam')),
    arama_url TEXT NOT NULL,
    konum TEXT NOT NULL,
    maks_fiyat REAL NOT NULL CHECK(maks_fiyat > 0),
    ozellikler_json TEXT NOT NULL DEFAULT '{}',
    aktif_mi INTEGER NOT NULL DEFAULT 1 CHECK(aktif_mi IN (0, 1))
);

CREATE TABLE IF NOT EXISTS ilanlar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ilan_no TEXT NOT NULL UNIQUE,
    kriter_id INTEGER NOT NULL,
    site_adi TEXT NOT NULL CHECK(site_adi IN ('sahibinden', 'hepsiemlak', 'emlakjet', 'arabam')),
    baslik TEXT NOT NULL,
    fiyat REAL NOT NULL CHECK(fiyat >= 0),
    konum TEXT NOT NULL,
    metrekare_veya_km REAL,
    yil INTEGER,
    ozellikler_json TEXT NOT NULL DEFAULT '{}',
    url TEXT NOT NULL,
    eklenme_tarihi TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (kriter_id) REFERENCES arama_kriterleri(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS analizler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ilan_no TEXT NOT NULL UNIQUE,
    emsal_ortalama_fiyat REAL NOT NULL,
    fark_yuzdesi REAL NOT NULL,
    firsat_skoru INTEGER NOT NULL CHECK(firsat_skoru >= 0 AND firsat_skoru <= 100),
    durum TEXT NOT NULL CHECK(durum IN ('FIRSAT', 'NORMAL', 'PAHALI')),
    ai_yorumu TEXT NOT NULL,
    bildirim_gonderildi_mi INTEGER NOT NULL DEFAULT 0 CHECK(bildirim_gonderildi_mi IN (0, 1)),
    FOREIGN KEY (ilan_no) REFERENCES ilanlar(ilan_no) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_kriter_aktif_kategori
    ON arama_kriterleri (aktif_mi, kategori);

CREATE INDEX IF NOT EXISTS idx_ilanlar_kriter_site
    ON ilanlar (kriter_id, site_adi);

CREATE INDEX IF NOT EXISTS idx_ilanlar_konum_fiyat
    ON ilanlar (konum, fiyat);

CREATE INDEX IF NOT EXISTS idx_ilanlar_eklenme_tarihi
    ON ilanlar (eklenme_tarihi DESC);

CREATE INDEX IF NOT EXISTS idx_analizler_durum_bildirim
    ON analizler (durum, bildirim_gonderildi_mi);
"""


def _coz_db_yolu(db_path: Optional[str | Path] = None) -> Path:
    """Veritabanı yolunu çözer (DATABASE_URL / DB_PATH / argüman) ve üst klasörünü oluşturur."""
    hedef = _sqlite_yolu_cozumle(str(db_path)) if db_path is not None else aktif_db_yolunu_getir()
    if str(hedef) != ":memory:":
        hedef.parent.mkdir(parents=True, exist_ok=True)
    return hedef


def _json_serilestir(veri: Optional[dict[str, Any] | str]) -> str:
    """Sözlük veya JSON metnini doğrulanmış JSON dizgesine dönüştürür."""
    if veri is None:
        return "{}"
    if isinstance(veri, str):
        metin = veri.strip() or "{}"
        parsed = json.loads(metin)
        if not isinstance(parsed, dict):
            raise ValueError("ozellikler_json geçerli bir JSON nesnesi olmalıdır.")
        return json.dumps(parsed, ensure_ascii=False)
    if isinstance(veri, dict):
        return json.dumps(veri, ensure_ascii=False)
    raise ValueError("ozellikler_json sözlük veya JSON metni olmalıdır.")


def _json_cozumle(metin: Optional[str]) -> dict[str, Any]:
    """Veritabanındaki JSON metnini güvenli şekilde sözlüğe çevirir."""
    if not metin:
        return {}
    try:
        veri = json.loads(metin)
        return veri if isinstance(veri, dict) else {}
    except json.JSONDecodeError:
        logger.warning("Bozuk JSON verisi çözümlenemedi, boş sözlük dönülüyor.")
        return {}


@contextmanager
def get_connection(db_path: Optional[str | Path] = None) -> Iterator[sqlite3.Connection]:
    """Yabancı anahtar ve busy_timeout desteği etkin SQLite bağlantısı sağlar."""
    hedef = _coz_db_yolu(db_path)
    conn: Optional[sqlite3.Connection] = None
    try:
        conn = sqlite3.connect(str(hedef), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.execute("PRAGMA foreign_keys = ON;")
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        if conn is not None:
            conn.rollback()
        logger.error("SQLite işlem hatası (%s): %s", hedef, exc)
        raise
    finally:
        if conn is not None:
            conn.close()


def init_db(db_path: Optional[str | Path] = None) -> Path:
    """Tüm tabloları ve indeksleri oluşturur (idempotent, eşzamanlı çağrılara dayanıklı)."""
    hedef = _coz_db_yolu(db_path)
    try:
        with get_connection(hedef) as conn:
            if str(hedef) != ":memory:":
                mevcut_mod = str(conn.execute("PRAGMA journal_mode;").fetchone()[0]).lower()
                if mevcut_mod != "wal":
                    conn.execute("PRAGMA journal_mode = WAL;")
            conn.executescript(SCHEMA_SQL)
        logger.info("SQLite veritabanı hazır: %s", hedef)
        return hedef
    except sqlite3.Error as exc:
        logger.exception("Veritabanı şeması oluşturulurken hata oluştu: %s", exc)
        raise


def _kriter_satirini_donustur(satir: sqlite3.Row) -> dict[str, Any]:
    veri = dict(satir)
    veri["aktif_mi"] = bool(veri["aktif_mi"])
    veri["ozellikler"] = _json_cozumle(veri.get("ozellikler_json"))
    return veri


def _ilan_satirini_donustur(satir: sqlite3.Row) -> dict[str, Any]:
    veri = dict(satir)
    veri["ozellikler"] = _json_cozumle(veri.get("ozellikler_json"))
    if "bildirim_gonderildi_mi" in veri and veri["bildirim_gonderildi_mi"] is not None:
        veri["bildirim_gonderildi_mi"] = bool(veri["bildirim_gonderildi_mi"])
    return veri


# ---------------------------------------------------------------------------
# ARAMA KRİTERLERİ İŞLEMLERİ
# ---------------------------------------------------------------------------


def kriter_ekle(
    kategori: str,
    site_adi: str,
    arama_url: str,
    konum: str,
    maks_fiyat: float,
    ozellikler: Optional[dict[str, Any] | str] = None,
    aktif_mi: bool = True,
    db_path: Optional[str | Path] = None,
) -> int:
    """Yeni bir arama kriteri ekler ve oluşan kayıt kimliğini döndürür."""
    kategori_norm = kategori.strip().lower()
    site_norm = site_adi.strip().lower()

    if kategori_norm not in GECERLI_KATEGORILER:
        raise ValueError(f"Geçersiz kategori: '{kategori}'. İzin verilenler: konut, arac.")
    if site_norm not in GECERLI_SITELER:
        raise ValueError(
            f"Geçersiz site_adi: '{site_adi}'. İzin verilenler: {', '.join(sorted(GECERLI_SITELER))}."
        )
    if not arama_url.strip().startswith(("http://", "https://")):
        raise ValueError("arama_url geçerli bir http/https bağlantısı olmalıdır.")
    if maks_fiyat <= 0:
        raise ValueError("maks_fiyat 0'dan büyük olmalıdır.")

    ozellikler_json = _json_serilestir(ozellikler)

    try:
        with get_connection(db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO arama_kriterleri (
                    kategori, site_adi, arama_url, konum, maks_fiyat, ozellikler_json, aktif_mi
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    kategori_norm,
                    site_norm,
                    arama_url.strip(),
                    konum.strip(),
                    float(maks_fiyat),
                    ozellikler_json,
                    1 if aktif_mi else 0,
                ),
            )
            kriter_id = int(cursor.lastrowid)
            logger.info("Arama kriteri eklendi (id=%d, site=%s, konum=%s)", kriter_id, site_norm, konum)
            return kriter_id
    except sqlite3.Error as exc:
        logger.error("Arama kriteri eklenemedi: %s", exc)
        raise


def kriterleri_listele(
    sadece_aktif: bool = False,
    kategori: Optional[str] = None,
    db_path: Optional[str | Path] = None,
) -> list[dict[str, Any]]:
    """Kayıtlı arama kriterlerini listeler."""
    kosullar: list[str] = []
    parametreler: list[Any] = []

    if sadece_aktif:
        kosullar.append("aktif_mi = 1")
    if kategori:
        kosullar.append("kategori = ?")
        parametreler.append(kategori.strip().lower())

    where_sql = f"WHERE {' AND '.join(kosullar)}" if kosullar else ""
    sorgu = f"SELECT * FROM arama_kriterleri {where_sql} ORDER BY id DESC"

    with get_connection(db_path) as conn:
        satirlar = conn.execute(sorgu, parametreler).fetchall()
        return [_kriter_satirini_donustur(satir) for satir in satirlar]


def kriter_getir(
    kriter_id: int,
    db_path: Optional[str | Path] = None,
) -> Optional[dict[str, Any]]:
    """Tek bir arama kriterini kimliğine göre getirir."""
    with get_connection(db_path) as conn:
        satir = conn.execute(
            "SELECT * FROM arama_kriterleri WHERE id = ?",
            (kriter_id,),
        ).fetchone()
        return _kriter_satirini_donustur(satir) if satir else None


def kriter_durum_guncelle(
    kriter_id: int,
    aktif_mi: bool,
    db_path: Optional[str | Path] = None,
) -> bool:
    """Arama kriterinin aktif/pasif durumunu günceller."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "UPDATE arama_kriterleri SET aktif_mi = ? WHERE id = ?",
            (1 if aktif_mi else 0, kriter_id),
        )
        guncellendi = cursor.rowcount > 0
        if guncellendi:
            logger.info("Kriter durumu güncellendi (id=%d, aktif_mi=%s)", kriter_id, aktif_mi)
        return guncellendi


def kriter_guncelle(
    kriter_id: int,
    kategori: str,
    site_adi: str,
    arama_url: str,
    konum: str,
    maks_fiyat: float,
    ozellikler: Optional[dict[str, Any] | str] = None,
    aktif_mi: bool = True,
    db_path: Optional[str | Path] = None,
) -> bool:
    """Mevcut bir arama kriterinin tüm alanlarını doğrulayarak günceller."""
    kategori_norm = kategori.strip().lower()
    site_norm = site_adi.strip().lower()

    if kategori_norm not in GECERLI_KATEGORILER:
        raise ValueError(f"Geçersiz kategori: '{kategori}'. İzin verilenler: konut, arac.")
    if site_norm not in GECERLI_SITELER:
        raise ValueError(
            f"Geçersiz site_adi: '{site_adi}'. İzin verilenler: {', '.join(sorted(GECERLI_SITELER))}."
        )
    if not arama_url.strip().startswith(("http://", "https://")):
        raise ValueError("arama_url geçerli bir http/https bağlantısı olmalıdır.")
    if not konum.strip():
        raise ValueError("konum boş olamaz.")
    if float(maks_fiyat) <= 0:
        raise ValueError("maks_fiyat 0'dan büyük olmalıdır.")

    ozellikler_json = _json_serilestir(ozellikler)

    try:
        with get_connection(db_path) as conn:
            cursor = conn.execute(
                """
                UPDATE arama_kriterleri
                SET kategori = ?,
                    site_adi = ?,
                    arama_url = ?,
                    konum = ?,
                    maks_fiyat = ?,
                    ozellikler_json = ?,
                    aktif_mi = ?
                WHERE id = ?
                """,
                (
                    kategori_norm,
                    site_norm,
                    arama_url.strip(),
                    konum.strip(),
                    float(maks_fiyat),
                    ozellikler_json,
                    1 if aktif_mi else 0,
                    int(kriter_id),
                ),
            )
            guncellendi = cursor.rowcount > 0
            if guncellendi:
                logger.info(
                    "Arama kriteri güncellendi (id=%d, site=%s, konum=%s, maks_fiyat=%.0f)",
                    kriter_id,
                    site_norm,
                    konum.strip(),
                    float(maks_fiyat),
                )
            return guncellendi
    except sqlite3.Error as exc:
        logger.error("Arama kriteri güncellenemedi (id=%d): %s", kriter_id, exc)
        raise


def kriter_sil(
    kriter_id: int,
    db_path: Optional[str | Path] = None,
) -> bool:
    """Arama kriterini ve ilişkili ilan/analiz kayıtlarını siler."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM arama_kriterleri WHERE id = ?",
            (kriter_id,),
        )
        silindi = cursor.rowcount > 0
        if silindi:
            logger.info("Arama kriteri silindi (id=%d)", kriter_id)
        return silindi


# ---------------------------------------------------------------------------
# İLANLAR VE EMSAL KARŞILAŞTIRMA SORGULARI
# ---------------------------------------------------------------------------


def ilan_var_mi(
    ilan_no: str,
    db_path: Optional[str | Path] = None,
) -> bool:
    """Verilen ilan numarasının veritabanında olup olmadığını kontrol eder."""
    with get_connection(db_path) as conn:
        satir = conn.execute(
            "SELECT 1 FROM ilanlar WHERE ilan_no = ? LIMIT 1",
            (str(ilan_no).strip(),),
        ).fetchone()
        return satir is not None


def ilan_ekle(
    ilan_no: str,
    kriter_id: int,
    site_adi: str,
    baslik: str,
    fiyat: float,
    konum: str,
    url: str,
    metrekare_veya_km: Optional[float] = None,
    yil: Optional[int] = None,
    ozellikler: Optional[dict[str, Any] | str] = None,
    eklenme_tarihi: Optional[str] = None,
    db_path: Optional[str | Path] = None,
) -> bool:
    """Yeni ilanı tekil olarak kaydeder.

    Returns:
        True: İlan yeni kaydedildi.
        False: Aynı ilan_no zaten kayıtlı (mükerrer kayıt atlandı).
    """
    ilan_no_norm = str(ilan_no).strip()
    site_norm = site_adi.strip().lower()

    if not ilan_no_norm:
        raise ValueError("ilan_no boş olamaz.")
    if site_norm not in GECERLI_SITELER:
        raise ValueError(f"Geçersiz site_adi: '{site_adi}'.")
    if fiyat < 0:
        raise ValueError("fiyat negatif olamaz.")

    ozellikler_json = _json_serilestir(ozellikler)

    try:
        with get_connection(db_path) as conn:
            if eklenme_tarihi:
                cursor = conn.execute(
                    """
                    INSERT OR IGNORE INTO ilanlar (
                        ilan_no, kriter_id, site_adi, baslik, fiyat, konum,
                        metrekare_veya_km, yil, ozellikler_json, url, eklenme_tarihi
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ilan_no_norm,
                        kriter_id,
                        site_norm,
                        baslik.strip(),
                        float(fiyat),
                        konum.strip(),
                        float(metrekare_veya_km) if metrekare_veya_km is not None else None,
                        int(yil) if yil is not None else None,
                        ozellikler_json,
                        url.strip(),
                        eklenme_tarihi.strip(),
                    ),
                )
            else:
                cursor = conn.execute(
                    """
                    INSERT OR IGNORE INTO ilanlar (
                        ilan_no, kriter_id, site_adi, baslik, fiyat, konum,
                        metrekare_veya_km, yil, ozellikler_json, url
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ilan_no_norm,
                        kriter_id,
                        site_norm,
                        baslik.strip(),
                        float(fiyat),
                        konum.strip(),
                        float(metrekare_veya_km) if metrekare_veya_km is not None else None,
                        int(yil) if yil is not None else None,
                        ozellikler_json,
                        url.strip(),
                    ),
                )
            yeni_mi = cursor.rowcount > 0
            if yeni_mi:
                logger.info("Yeni ilan kaydedildi (ilan_no=%s, fiyat=%.0f)", ilan_no_norm, fiyat)
            else:
                logger.debug("Mükerrer ilan atlandı (ilan_no=%s)", ilan_no_norm)
            return yeni_mi
    except sqlite3.Error as exc:
        logger.error("İlan kaydedilirken hata oluştu (ilan_no=%s): %s", ilan_no_norm, exc)
        raise


def ilan_getir(
    ilan_no: str,
    db_path: Optional[str | Path] = None,
) -> Optional[dict[str, Any]]:
    """İlanı, ilişkili kriter kategorisi ve analiz sonucuyla birlikte getirir."""
    with get_connection(db_path) as conn:
        satir = conn.execute(
            """
            SELECT
                i.*,
                k.kategori,
                k.maks_fiyat,
                a.emsal_ortalama_fiyat,
                a.fark_yuzdesi,
                a.firsat_skoru,
                a.durum,
                a.ai_yorumu,
                a.bildirim_gonderildi_mi
            FROM ilanlar i
            INNER JOIN arama_kriterleri k ON k.id = i.kriter_id
            LEFT JOIN analizler a ON a.ilan_no = i.ilan_no
            WHERE i.ilan_no = ?
            """,
            (str(ilan_no).strip(),),
        ).fetchone()
        return _ilan_satirini_donustur(satir) if satir else None


def ilanlari_listele(
    kriter_id: Optional[int] = None,
    site_adi: Optional[str] = None,
    kategori: Optional[str] = None,
    durum: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db_path: Optional[str | Path] = None,
) -> list[dict[str, Any]]:
    """İlanları analiz bilgileriyle birleştirerek filtrelenmiş şekilde listeler."""
    kosullar: list[str] = []
    parametreler: list[Any] = []

    if kriter_id is not None:
        kosullar.append("i.kriter_id = ?")
        parametreler.append(kriter_id)
    if site_adi:
        kosullar.append("i.site_adi = ?")
        parametreler.append(site_adi.strip().lower())
    if kategori:
        kosullar.append("k.kategori = ?")
        parametreler.append(kategori.strip().lower())
    if durum:
        kosullar.append("a.durum = ?")
        parametreler.append(durum.strip().upper())

    where_sql = f"WHERE {' AND '.join(kosullar)}" if kosullar else ""
    sorgu = f"""
        SELECT
            i.*,
            k.kategori,
            k.maks_fiyat,
            a.emsal_ortalama_fiyat,
            a.fark_yuzdesi,
            a.firsat_skoru,
            a.durum,
            a.ai_yorumu,
            a.bildirim_gonderildi_mi
        FROM ilanlar i
        INNER JOIN arama_kriterleri k ON k.id = i.kriter_id
        LEFT JOIN analizler a ON a.ilan_no = i.ilan_no
        {where_sql}
        ORDER BY i.eklenme_tarihi DESC, i.id DESC
        LIMIT ? OFFSET ?
    """
    parametreler.extend([limit, offset])

    with get_connection(db_path) as conn:
        satirlar = conn.execute(sorgu, parametreler).fetchall()
        return [_ilan_satirini_donustur(satir) for satir in satirlar]


def emsal_ilanlari_getir(
    ilan_no: str,
    kategori: str,
    konum: str,
    metrekare_veya_km: Optional[float] = None,
    yil: Optional[int] = None,
    limit: int = 20,
    db_path: Optional[str | Path] = None,
) -> list[dict[str, Any]]:
    """Yeni ilanla kıyaslanmak üzere aynı kategori ve bölgedeki geçmiş emsalleri getirir.

    Konut için benzer m² ve bina yaşı, araç için benzer km ve model yılına göre
    yakınlık sıralaması uygular.
    """
    kategori_norm = kategori.strip().lower()
    konum_parcalari = [parca.strip() for parca in konum.split("/") if parca.strip()]
    konum_deseni = f"%{konum_parcalari[0]}%" if konum_parcalari else f"%{konum.strip()}%"

    sorgu = """
        SELECT
            i.ilan_no,
            i.site_adi,
            i.baslik,
            i.fiyat,
            i.konum,
            i.metrekare_veya_km,
            i.yil,
            i.ozellikler_json,
            i.url,
            i.eklenme_tarihi,
            k.kategori
        FROM ilanlar i
        INNER JOIN arama_kriterleri k ON k.id = i.kriter_id
        WHERE i.ilan_no != ?
          AND k.kategori = ?
          AND (LOWER(i.konum) = LOWER(?) OR LOWER(i.konum) LIKE LOWER(?))
        ORDER BY
            CASE WHEN LOWER(i.konum) = LOWER(?) THEN 0 ELSE 1 END ASC,
            CASE
                WHEN ? IS NOT NULL AND i.metrekare_veya_km IS NOT NULL
                THEN ABS(i.metrekare_veya_km - ?)
                ELSE 999999999
            END ASC,
            CASE
                WHEN ? IS NOT NULL AND i.yil IS NOT NULL
                THEN ABS(i.yil - ?)
                ELSE 9999
            END ASC,
            i.eklenme_tarihi DESC
        LIMIT ?
    """

    with get_connection(db_path) as conn:
        satirlar = conn.execute(
            sorgu,
            (
                str(ilan_no).strip(),
                kategori_norm,
                konum.strip(),
                konum_deseni,
                konum.strip(),
                metrekare_veya_km,
                metrekare_veya_km,
                yil,
                yil,
                limit,
            ),
        ).fetchall()
        return [_ilan_satirini_donustur(satir) for satir in satirlar]


def emsal_istatistikleri_hesapla(
    emsaller: list[dict[str, Any]],
    kategori: str,
) -> dict[str, Any]:
    """Emsal kayıtlarından ortalama/medyan fiyat ve kategoriye özel birim metrikleri hesaplar."""
    if not emsaller:
        return {
            "emsal_sayisi": 0,
            "ortalama_fiyat": 0.0,
            "medyan_fiyat": 0.0,
            "min_fiyat": 0.0,
            "maks_fiyat": 0.0,
            "ortalama_m2_birim_fiyat": None,
            "ortalama_km": None,
        }

    fiyatlar = [float(item["fiyat"]) for item in emsaller if item.get("fiyat") is not None]
    if not fiyatlar:
        return {
            "emsal_sayisi": 0,
            "ortalama_fiyat": 0.0,
            "medyan_fiyat": 0.0,
            "min_fiyat": 0.0,
            "maks_fiyat": 0.0,
            "ortalama_m2_birim_fiyat": None,
            "ortalama_km": None,
        }

    ortalama_m2_birim: Optional[float] = None
    ortalama_km: Optional[float] = None
    kategori_norm = kategori.strip().lower()

    if kategori_norm == "konut":
        birim_fiyatlar = [
            float(item["fiyat"]) / float(item["metrekare_veya_km"])
            for item in emsaller
            if item.get("metrekare_veya_km") and float(item["metrekare_veya_km"]) > 0
        ]
        if birim_fiyatlar:
            ortalama_m2_birim = round(sum(birim_fiyatlar) / len(birim_fiyatlar), 2)
    elif kategori_norm == "arac":
        km_degerleri = [
            float(item["metrekare_veya_km"])
            for item in emsaller
            if item.get("metrekare_veya_km") is not None and float(item["metrekare_veya_km"]) >= 0
        ]
        if km_degerleri:
            ortalama_km = round(sum(km_degerleri) / len(km_degerleri), 1)

    return {
        "emsal_sayisi": len(fiyatlar),
        "ortalama_fiyat": round(sum(fiyatlar) / len(fiyatlar), 2),
        "medyan_fiyat": round(float(median(fiyatlar)), 2),
        "min_fiyat": round(min(fiyatlar), 2),
        "maks_fiyat": round(max(fiyatlar), 2),
        "ortalama_m2_birim_fiyat": ortalama_m2_birim,
        "ortalama_km": ortalama_km,
    }


def analizsiz_ilanlari_getir(
    limit: int = 50,
    db_path: Optional[str | Path] = None,
) -> list[dict[str, Any]]:
    """Henüz AI emsal analizi yapılmamış ilanları döndürür."""
    with get_connection(db_path) as conn:
        satirlar = conn.execute(
            """
            SELECT i.*, k.kategori, k.maks_fiyat
            FROM ilanlar i
            INNER JOIN arama_kriterleri k ON k.id = i.kriter_id
            LEFT JOIN analizler a ON a.ilan_no = i.ilan_no
            WHERE a.ilan_no IS NULL
            ORDER BY i.eklenme_tarihi ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [_ilan_satirini_donustur(satir) for satir in satirlar]


# ---------------------------------------------------------------------------
# ANALİZLER VE BİLDİRİM TAKİBİ
# ---------------------------------------------------------------------------


def analiz_kaydet(
    ilan_no: str,
    emsal_ortalama_fiyat: float,
    fark_yuzdesi: float,
    firsat_skoru: int,
    durum: str,
    ai_yorumu: str,
    bildirim_gonderildi_mi: bool = False,
    db_path: Optional[str | Path] = None,
) -> int:
    """Emsal ve Gemini AI analiz sonucunu kaydeder (varsa günceller)."""
    durum_norm = durum.strip().upper()
    if durum_norm not in GECERLI_DURUMLAR:
        raise ValueError(f"Geçersiz durum: '{durum}'. İzin verilenler: FIRSAT, NORMAL, PAHALI.")
    if not (0 <= int(firsat_skoru) <= 100):
        raise ValueError("firsat_skoru 0 ile 100 arasında olmalıdır.")

    try:
        with get_connection(db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO analizler (
                    ilan_no, emsal_ortalama_fiyat, fark_yuzdesi,
                    firsat_skoru, durum, ai_yorumu, bildirim_gonderildi_mi
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ilan_no) DO UPDATE SET
                    emsal_ortalama_fiyat = excluded.emsal_ortalama_fiyat,
                    fark_yuzdesi = excluded.fark_yuzdesi,
                    firsat_skoru = excluded.firsat_skoru,
                    durum = excluded.durum,
                    ai_yorumu = excluded.ai_yorumu,
                    bildirim_gonderildi_mi = excluded.bildirim_gonderildi_mi
                """,
                (
                    str(ilan_no).strip(),
                    round(float(emsal_ortalama_fiyat), 2),
                    round(float(fark_yuzdesi), 2),
                    int(firsat_skoru),
                    durum_norm,
                    ai_yorumu.strip(),
                    1 if bildirim_gonderildi_mi else 0,
                ),
            )
            logger.info(
                "Analiz kaydedildi (ilan_no=%s, durum=%s, skor=%d)",
                ilan_no,
                durum_norm,
                firsat_skoru,
            )
            return int(cursor.lastrowid)
    except sqlite3.Error as exc:
        logger.error("Analiz kaydedilirken hata oluştu (ilan_no=%s): %s", ilan_no, exc)
        raise


def bildirim_durumu_guncelle(
    ilan_no: str,
    gonderildi: bool = True,
    db_path: Optional[str | Path] = None,
) -> bool:
    """İlanın Telegram bildirim gönderim durumunu günceller."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "UPDATE analizler SET bildirim_gonderildi_mi = ? WHERE ilan_no = ?",
            (1 if gonderildi else 0, str(ilan_no).strip()),
        )
        return cursor.rowcount > 0


def bildirim_bekleyen_firsatlari_getir(
    min_skor: int = 7,
    db_path: Optional[str | Path] = None,
) -> list[dict[str, Any]]:
    """Henüz Telegram bildirimi gönderilmemiş, fiyat limiti altındaki fırsat ilanlarını döndürür."""
    with get_connection(db_path) as conn:
        satirlar = conn.execute(
            """
            SELECT
                i.*,
                k.kategori,
                k.maks_fiyat,
                a.emsal_ortalama_fiyat,
                a.fark_yuzdesi,
                a.firsat_skoru,
                a.durum,
                a.ai_yorumu,
                a.bildirim_gonderildi_mi
            FROM analizler a
            INNER JOIN ilanlar i ON i.ilan_no = a.ilan_no
            INNER JOIN arama_kriterleri k ON k.id = i.kriter_id
            WHERE (a.durum = 'FIRSAT' OR a.firsat_skoru >= ?)
              AND i.fiyat > 0
              AND i.fiyat <= k.maks_fiyat
              AND a.bildirim_gonderildi_mi = 0
            ORDER BY a.firsat_skoru DESC, i.eklenme_tarihi DESC
            """,
            (int(min_skor),),
        ).fetchall()
        return [_ilan_satirini_donustur(satir) for satir in satirlar]


def ozet_istatistikleri_getir(
    db_path: Optional[str | Path] = None,
) -> dict[str, int]:
    """Kontrol paneli için temel veritabanı sayaçlarını döndürür."""
    with get_connection(db_path) as conn:
        aktif_kriter = conn.execute(
            "SELECT COUNT(*) FROM arama_kriterleri WHERE aktif_mi = 1"
        ).fetchone()[0]
        toplam_ilan = conn.execute("SELECT COUNT(*) FROM ilanlar").fetchone()[0]
        firsat_sayisi = conn.execute(
            "SELECT COUNT(*) FROM analizler WHERE durum = 'FIRSAT'"
        ).fetchone()[0]
        bildirim_gonderilen = conn.execute(
            "SELECT COUNT(*) FROM analizler WHERE bildirim_gonderildi_mi = 1"
        ).fetchone()[0]

    return {
        "aktif_kriter_sayisi": int(aktif_kriter),
        "toplam_ilan_sayisi": int(toplam_ilan),
        "firsat_sayisi": int(firsat_sayisi),
        "bildirim_gonderilen_sayisi": int(bildirim_gonderilen),
    }


if __name__ == "__main__":
    olusturulan_yol = init_db()
    ozet = ozet_istatistikleri_getir(olusturulan_yol)
    logger.info("Veritabanı doğrulama özeti: %s", ozet)
