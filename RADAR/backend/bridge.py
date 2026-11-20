"""Standart kütüphane tabanlı Python-SQLite köprüsü.

FastAPI sunucusunun henüz başlatılmadığı geliştirme/önizleme ortamlarında
Node/Express katmanının doğrudan gerçek `backend.database`, `backend.scheduler`,
`backend.main` (.env yardımcıları) ve `backend.notifier` modüllerini çağırmasını sağlar.
Hiçbir sahte (mock) veri üretmez; tüm işlemler gerçek SQLite veritabanı üzerinde çalışır.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from backend import database as db
from backend.main import (
    env_ayarlarini_guncelle,
    env_durumu_oku,
    gemini_baglantisini_test_et,
    ilanlari_filtrele_ve_sirala,
    imap_baglantisini_test_et,
    sonraki_saat_basi_hesapla,
)
from backend.notifier import TelegramBildirimci
from backend.scheduler import manuel_tarama_calistir


def istek_isle(
    komut: str,
    veri: Optional[dict[str, Any]] = None,
    db_path: Optional[str | Path] = None,
    env_path: Optional[Path] = None,
) -> tuple[int, dict[str, Any]]:
    """Tek bir API komutunu çalıştırır ve (http_status, json_payload) döndürür."""
    payload = veri or {}
    if komut not in {"ayarlar_getir", "ayarlar_guncelle", "imap_test", "gemini_test", "telegram_test"}:
        db.init_db(db_path)

    if komut == "durum":
        ozet = db.ozet_istatistikleri_getir(db_path=db_path)
        return 200, {
            **ozet,
            "veri_kaynagi_modu": "imap",
            "zamanlayici_aktif": True,
            "tarama_calisiyor": False,
            "sonraki_tarama_zamani": sonraki_saat_basi_hesapla(),
            "sunucu_zamani": datetime.now().isoformat(timespec="seconds"),
            "son_rapor": None,
        }

    if komut == "kriterler_listele":
        kriterler = db.kriterleri_listele(
            sadece_aktif=bool(payload.get("sadece_aktif", False)),
            kategori=payload.get("kategori") or None,
            db_path=db_path,
        )
        return 200, {"kriterler": kriterler, "toplam": len(kriterler)}

    if komut == "kriter_ekle":
        try:
            kriter_id = db.kriter_ekle(
                kategori=str(payload.get("kategori", "")),
                site_adi=str(payload.get("site_adi", "")),
                arama_url=str(payload.get("arama_url", "")),
                konum=str(payload.get("konum", "")),
                maks_fiyat=float(payload.get("maks_fiyat", 0)),
                ozellikler=payload.get("ozellikler") or {},
                aktif_mi=bool(payload.get("aktif_mi", True)),
                db_path=db_path,
            )
            kayit = db.kriter_getir(kriter_id, db_path=db_path)
            return 201, {"mesaj": "Arama kriteri başarıyla eklendi.", "kriter": kayit}
        except (ValueError, TypeError) as exc:
            return 422, {"detail": str(exc)}

    if komut == "kriter_guncelle":
        try:
            kriter_id = int(payload["kriter_id"])
            guncellendi = db.kriter_guncelle(
                kriter_id=kriter_id,
                kategori=str(payload.get("kategori", "")),
                site_adi=str(payload.get("site_adi", "")),
                arama_url=str(payload.get("arama_url", "")),
                konum=str(payload.get("konum", "")),
                maks_fiyat=float(payload.get("maks_fiyat", 0)),
                ozellikler=payload.get("ozellikler") or {},
                aktif_mi=bool(payload.get("aktif_mi", True)),
                db_path=db_path,
            )
        except (KeyError, ValueError, TypeError) as exc:
            return 422, {"detail": str(exc)}

        if not guncellendi:
            return 404, {"detail": f"Kriter #{kriter_id} bulunamadı."}
        kayit = db.kriter_getir(kriter_id, db_path=db_path)
        return 200, {"mesaj": "Arama kriteri güncellendi.", "kriter": kayit}

    if komut == "kriter_durum":
        try:
            kriter_id = int(payload["kriter_id"])
            aktif_mi = bool(payload["aktif_mi"])
        except (KeyError, ValueError, TypeError) as exc:
            return 422, {"detail": str(exc)}

        guncellendi = db.kriter_durum_guncelle(
            kriter_id=kriter_id,
            aktif_mi=aktif_mi,
            db_path=db_path,
        )
        if not guncellendi:
            return 404, {"detail": f"Kriter #{kriter_id} bulunamadı."}
        kayit = db.kriter_getir(kriter_id, db_path=db_path)
        return 200, {"mesaj": "Kriter durumu güncellendi.", "kriter": kayit}

    if komut == "kriter_sil":
        try:
            kriter_id = int(payload["kriter_id"])
        except (KeyError, ValueError, TypeError) as exc:
            return 422, {"detail": str(exc)}

        silindi = db.kriter_sil(kriter_id, db_path=db_path)
        if not silindi:
            return 404, {"detail": f"Kriter #{kriter_id} bulunamadı."}
        return 200, {"mesaj": f"Kriter #{kriter_id} silindi.", "silinen_id": kriter_id}

    if komut == "ilanlar_listele":
        kriter_id_val = payload.get("kriter_id")
        min_skor_val = payload.get("min_skor")
        ham_liste = db.ilanlari_listele(
            kriter_id=int(kriter_id_val) if kriter_id_val not in (None, "") else None,
            site_adi=payload.get("site_adi") or None,
            kategori=payload.get("kategori") or None,
            durum=payload.get("durum") or None,
            limit=int(payload.get("limit", 100)),
            offset=int(payload.get("offset", 0)),
            db_path=db_path,
        )
        filtreli = ilanlari_filtrele_ve_sirala(
            ham_liste,
            min_skor=int(min_skor_val) if min_skor_val not in (None, "") else None,
            arama=payload.get("arama") or None,
            siralama=str(payload.get("siralama") or "yeni"),
        )
        return 200, {"ilanlar": filtreli, "toplam": len(filtreli)}

    if komut == "tara_simdi":
        kriter_id_val = payload.get("kriter_id")
        rapor = manuel_tarama_calistir(
            kriter_id=int(kriter_id_val) if kriter_id_val not in (None, "") else None,
            db_path=db_path,
        )
        return 200, {
            "mesaj": "Gmail IMAP manuel tarama döngüsü tamamlandı.",
            "rapor": rapor.ozet_sozluk(),
        }

    if komut == "ayarlar_getir":
        return 200, env_durumu_oku(env_path=env_path)

    if komut == "ayarlar_guncelle":
        try:
            guncel = env_ayarlarini_guncelle(
                {
                    "IMAP_HOST": payload.get("imap_host"),
                    "IMAP_PORT": payload.get("imap_port"),
                    "IMAP_FOLDER": payload.get("imap_folder"),
                    "IMAP_EMAIL": payload.get("imap_email"),
                    "IMAP_MARK_SEEN": payload.get("imap_mark_seen"),
                    "IMAP_LOOKBACK_DAYS": payload.get("imap_lookback_days"),
                    "TZ": payload.get("tz"),
                },
                env_path=env_path,
            )
            return 200, {
                "mesaj": "Gmail IMAP çalışma ayarları kaydedildi.",
                "ayarlar": guncel,
            }
        except (ValueError, TypeError) as exc:
            return 422, {"detail": str(exc)}

    if komut == "imap_test":
        basarili, mesaj = imap_baglantisini_test_et(
            env_path=env_path,
            imap_host=payload.get("imap_host"),
            imap_port=int(payload["imap_port"]) if payload.get("imap_port") else None,
            imap_folder=payload.get("imap_folder"),
            imap_email=payload.get("imap_email"),
        )
        return 200, {"mesaj": mesaj, "basarili": basarili}

    if komut == "gemini_test":
        basarili, mesaj = gemini_baglantisini_test_et(env_path=env_path)
        return 200, {"mesaj": mesaj, "basarili": basarili}

    if komut == "telegram_test":
        bildirimci = TelegramBildirimci(db_path=db_path)
        basarili = bildirimci.test_mesaji_gonder()
        if not basarili:
            return 200, {
                "mesaj": "Telegram test mesajı gönderilemedi. Ortam değişkenlerindeki TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID değerlerini kontrol edin.",
                "basarili": False,
            }
        return 200, {"mesaj": "Telegram test mesajı başarıyla gönderildi.", "basarili": True}

    return 400, {"detail": f"Bilinmeyen köprü komutu: {komut}"}


def _cli_main() -> None:
    if len(sys.argv) < 2:
        print(json.dumps({"status": 400, "body": {"detail": "Komut adı gerekli."}}))
        sys.exit(1)

    komut = sys.argv[1]
    ham_girdi = sys.stdin.read().strip()
    veri = json.loads(ham_girdi) if ham_girdi else {}

    status, body = istek_isle(komut, veri)
    print(json.dumps({"status": status, "body": body}, ensure_ascii=False))


if __name__ == "__main__":
    _cli_main()
