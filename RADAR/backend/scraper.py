"""7/24 Bulut Uyumlu Gmail IMAP E-posta Köprüsü İlan Toplayıcısı.

Sahibinden, Hepsiemlak, Emlakjet ve Arabam.com sitelerinden Gmail hesabınıza
gelen "Yeni İlan Bildirimi" e-postalarını `imaplib` üzerinden okur ve HTML
gövdelerinden ilan numarası, başlık, fiyat, konum, temel özellikler ve ilan
bağlantısını ayrıştırır.

Not:
    Bulut sunucularında (Render.com / Railway) Cloudflare ve agresif bot
    korumasına takılmamak için tarayıcı otomasyonu (Playwright/CDP) veya
    doğrudan `requests` kullanılmaz; tüm veri toplama Gmail IMAP köprüsüyle
    7/24 kesintisiz çalışır.
"""

from __future__ import annotations

import email
import imaplib
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.header import decode_header
from email.message import Message
from html.parser import HTMLParser
from typing import Any, Optional
from urllib.parse import parse_qs, unquote, urljoin, urlparse

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover - kurulum öncesi standart kütüphane yedeği
    BeautifulSoup = None  # type: ignore[assignment]

logger = logging.getLogger("ilan_radar.scraper")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )

SITE_BASE_URLS: dict[str, str] = {
    "sahibinden": "https://www.sahibinden.com",
    "hepsiemlak": "https://www.hepsiemlak.com",
    "emlakjet": "https://www.emlakjet.com",
    "arabam": "https://www.arabam.com",
}

SITE_EMAIL_DOMAINS: dict[str, tuple[str, ...]] = {
    "sahibinden": ("sahibinden.com",),
    "hepsiemlak": ("hepsiemlak.com", "hurriyetemlak.com"),
    "emlakjet": ("emlakjet.com",),
    "arabam": ("arabam.com",),
}

TURKIYE_ILLERI: tuple[str, ...] = (
    "Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Aksaray", "Amasya", "Ankara",
    "Antalya", "Ardahan", "Artvin", "Aydın", "Balıkesir", "Bartın", "Batman",
    "Bayburt", "Bilecik", "Bingöl", "Bitlis", "Bolu", "Burdur", "Bursa",
    "Çanakkale", "Çankırı", "Çorum", "Denizli", "Diyarbakır", "Düzce", "Edirne",
    "Elazığ", "Erzincan", "Erzurum", "Eskişehir", "Gaziantep", "Giresun",
    "Gümüşhane", "Hakkari", "Hatay", "Iğdır", "Isparta", "İstanbul", "İzmir",
    "Kahramanmaraş", "Karabük", "Karaman", "Kars", "Kastamonu", "Kayseri",
    "Kilis", "Kırıkkale", "Kırklareli", "Kırşehir", "Kocaeli", "Konya",
    "Kütahya", "Malatya", "Manisa", "Mardin", "Mersin", "Muğla", "Muş",
    "Nevşehir", "Niğde", "Ordu", "Osmaniye", "Rize", "Sakarya", "Samsun",
    "Şanlıurfa", "Siirt", "Sinop", "Şırnak", "Sivas", "Tekirdağ", "Tokat",
    "Trabzon", "Tunceli", "Uşak", "Van", "Yalova", "Yozgat", "Zonguldak",
)

_IL_DESENI = re.compile(
    r"\b(" + "|".join(re.escape(il) for il in TURKIYE_ILLERI) + r")\b"
    r"(?:\s*[/,\-–]\s*([A-ZÇĞİÖŞÜa-zçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜa-zçğıöşü]+)?))?",
    flags=re.IGNORECASE,
)

_JENERIK_LINK_METINLERI = frozenset(
    {
        "ilana git",
        "ilanı gör",
        "ilani gor",
        "ilanı incele",
        "ilani incele",
        "detay",
        "detayları gör",
        "incele",
        "hemen incele",
        "tümünü gör",
    }
)


class ImapBaglantiHatasi(RuntimeError):
    """Gmail IMAP bağlantısı veya kimlik doğrulaması başarısız olduğunda fırlatılır."""


@dataclass(slots=True)
class HamIlan:
    """Gmail IMAP bildirim e-postasından ayrıştırılan ham ilan kaydı."""

    ilan_no: str
    site_adi: str
    baslik: str
    fiyat: float
    konum: str
    url: str
    metrekare_veya_km: Optional[float] = None
    yil: Optional[int] = None
    ozellikler: dict[str, Any] = field(default_factory=dict)
    ilan_tarihi: Optional[str] = None
    kaynak_modu: str = "imap"

    def sozluge_cevir(self) -> dict[str, Any]:
        return {
            "ilan_no": self.ilan_no,
            "site_adi": self.site_adi,
            "baslik": self.baslik,
            "fiyat": self.fiyat,
            "konum": self.konum,
            "url": self.url,
            "metrekare_veya_km": self.metrekare_veya_km,
            "yil": self.yil,
            "ozellikler": self.ozellikler,
            "ilan_tarihi": self.ilan_tarihi,
            "kaynak_modu": self.kaynak_modu,
        }


# ---------------------------------------------------------------------------
# METİN, FİYAT, KONUM VE ÖZELLİK AYRIŞTIRMA YARDIMCILARI
# ---------------------------------------------------------------------------


def fiyat_temizle(metin: Optional[str]) -> Optional[float]:
    """Türkçe fiyat metnini ('6.450.000 TL', '1.285.000 ₺') sayısal değere çevirir."""
    if not metin:
        return None
    temiz = metin.replace("\xa0", " ").strip()

    # 1. Öncelik: Para birimi ile birlikte geçen tutarlar ('5.250.000 TL', '1.285.500 ₺')
    para_eslesme = re.search(
        r"(\d{1,3}(?:\.\d{3})+|\d{4,})(?:,(\d{1,2}))?\s*(?:(?:TL|TRY|USD|EUR)\b|₺|\$|€)",
        temiz,
        flags=re.IGNORECASE,
    )
    # 2. Yedek: Binlik ayraçlı fiyat ('6.450.000') veya salt sayısal tutar
    eslesme = (
        para_eslesme
        or re.search(r"(\d{1,3}(?:\.\d{3})+)(?:,(\d{1,2}))?", temiz)
        or re.fullmatch(r"(\d+)(?:,(\d{1,2}))?", temiz)
    )
    if not eslesme:
        return None
    tam_kisim = eslesme.group(1).replace(".", "")
    ondalik = eslesme.group(2)
    try:
        return float(f"{tam_kisim}.{ondalik}" if ondalik else tam_kisim)
    except ValueError:
        return None


def sayi_temizle(metin: Optional[str]) -> Optional[float]:
    """m² veya km gibi metinlerden ('135 m²', '142.500 km') sayısal değer çıkarır."""
    if not metin:
        return None
    temiz = metin.replace("\xa0", " ").strip()
    eslesme = re.search(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?", temiz)
    if not eslesme:
        return None
    tam_kisim = eslesme.group(1).replace(".", "")
    ondalik = eslesme.group(2)
    try:
        return float(f"{tam_kisim}.{ondalik}" if ondalik else tam_kisim)
    except ValueError:
        return None


def yil_cikar(metin: Optional[str]) -> Optional[int]:
    """Metin içinden geçerli bir model veya bina yapım yılı (1950–2030) çıkarır."""
    if not metin:
        return None
    eslesme = re.search(r"\b(19[5-9]\d|20[0-3]\d)\b", metin)
    if not eslesme:
        return None
    return int(eslesme.group(1))


def site_adi_tespit_et(url_veya_alan: str) -> Optional[str]:
    """Verilen URL, gönderici adresi veya metinden desteklenen site adını belirler."""
    kucuk = url_veya_alan.lower()
    for site_adi, alanlar in SITE_EMAIL_DOMAINS.items():
        if any(alan in kucuk for alan in alanlar):
            return site_adi
    return None


def yonlendirme_url_coz(ham_href: str) -> str:
    """E-posta tıklama takip (tracking) linklerinin içindeki gerçek ilan URL'sini çıkarır."""
    temiz = ham_href.strip()
    if not temiz:
        return ""
    parsed = urlparse(temiz)
    sorgu = parse_qs(parsed.query)
    for anahtar in ("url", "u", "redirect", "target", "link", "to", "dest"):
        degerler = sorgu.get(anahtar)
        if degerler:
            aday = unquote(degerler[0]).strip()
            if aday.startswith(("http://", "https://")) and site_adi_tespit_et(aday):
                return aday
    return temiz


def ilan_no_cikar(url: str, site_adi: str, yedek_metin: str = "") -> Optional[str]:
    """İlan URL'sinden veya e-posta kart metninden tekil ilan numarasını çıkarır."""
    desenler = (
        r"-(\d{7,12})/detay",
        r"/ilan/[^/]*?-(\d{6,12})(?:/|$|\?)",
        r"/ilan/(\d{6,12})(?:/|$|\?)",
        r"/([0-9]+-[0-9]{4,})(?:/|$|\?)",
        r"/(\d{6,12})(?:/detay|/?$|\?)",
        r"(?:ilan\s*no[:#\s]*)(\d{6,12})",
    )
    for kaynak in (url, yedek_metin):
        if not kaynak:
            continue
        for desen in desenler:
            eslesme = re.search(desen, kaynak, flags=re.IGNORECASE)
            if eslesme:
                return eslesme.group(1)

    yol = urlparse(url).path
    sayilar = re.findall(r"\d{6,12}", yol)
    if sayilar:
        return sayilar[-1]

    if site_adi == "hepsiemlak":
        he_eslesme = re.search(r"/([0-9]+-[0-9]+)(?:/|$|\?)", yol)
        if he_eslesme:
            return he_eslesme.group(1)
    return None


def tam_url_olustur(ham_href: str, site_adi: str) -> str:
    """Göreli veya yönlendirmeli ilan bağlantılarını temiz https URL haline getirir."""
    temiz = yonlendirme_url_coz(ham_href)
    if temiz.startswith(("http://", "https://")):
        return temiz
    taban = SITE_BASE_URLS.get(site_adi, "")
    return urljoin(taban, temiz)


def konum_ayikla(metin: str, varsayilan_konum: str) -> str:
    """E-posta kart metninden 'İl / İlçe' formatında konum çıkarır, bulamazsa varsayılanı döner."""
    if not metin:
        return varsayilan_konum

    eslesme = _IL_DESENI.search(metin)
    if not eslesme:
        return varsayilan_konum

    il = eslesme.group(1).strip()
    ilce = (eslesme.group(2) or "").strip()

    # Fiyat/özellik kelimelerini yanlışlıkla ilçe olarak alma
    yasak_kelimeler = {"tl", "try", "satılık", "kiralık", "daire", "konut", "araç", "km", "m2"}
    if ilce and ilce.lower().split()[0] not in yasak_kelimeler:
        return f"{il} / {ilce}"
    return varsayilan_konum if varsayilan_konum and il.lower() in varsayilan_konum.lower() else il


def _ozelliklerden_metrik_ayikla(
    kategori: str,
    baslik: str,
    ozellik_metinleri: list[str],
) -> tuple[Optional[float], Optional[int], dict[str, Any]]:
    """E-posta kart metinlerinden m²/km, yıl ve kategoriye özel özellikleri ayıklar."""
    birlesik = " | ".join([baslik, *ozellik_metinleri])
    metrekare_veya_km: Optional[float] = None
    yil: Optional[int] = None
    ozellikler: dict[str, Any] = {}

    if ozellik_metinleri:
        ozellikler["ham_ozellikler"] = [m[:240] for m in ozellik_metinleri if m]

    if kategori == "konut":
        m2_eslesme = re.search(r"(\d{2,4})\s*(?:m²|m2)", birlesik, flags=re.IGNORECASE)
        if m2_eslesme:
            metrekare_veya_km = float(m2_eslesme.group(1))

        oda_eslesme = re.search(r"\b(\d\+\d|stüdyo|1\+0)\b", birlesik, flags=re.IGNORECASE)
        if oda_eslesme:
            ozellikler["oda_sayisi"] = oda_eslesme.group(1)

        kat_eslesme = re.search(
            r"\b(\d+\.\s*kat|giriş kat|bahçe katı|çatı katı|ara kat|yüksek giriş)\b",
            birlesik,
            flags=re.IGNORECASE,
        )
        if kat_eslesme:
            ozellikler["kat"] = kat_eslesme.group(1)

        bina_yasi = re.search(r"(\d{1,2})\s*yaş", birlesik, flags=re.IGNORECASE)
        if bina_yasi:
            yas = int(bina_yasi.group(1))
            ozellikler["bina_yasi"] = yas
            yil = datetime.now().year - yas
        elif re.search(r"\bsıfır\s*(?:bina|daire)?\b", birlesik, flags=re.IGNORECASE):
            ozellikler["bina_yasi"] = 0
            yil = datetime.now().year
        else:
            yil = yil_cikar(birlesik)
    else:
        km_eslesme = re.search(
            r"(\d{1,3}(?:\.\d{3})+|\d{4,6})\s*km\b",
            birlesik,
            flags=re.IGNORECASE,
        )
        if km_eslesme:
            metrekare_veya_km = sayi_temizle(km_eslesme.group(1))

        yil = yil_cikar(birlesik)

        for anahtar, desen in (
            ("vites", r"\b(otomatik|yarı otomatik|manuel|dsg|cvt|dct|eat8|edc)\b"),
            ("yakit", r"\b(benzin|dizel|hibrit|hybrid|elektrik|lpg)\b"),
            ("hasar_notu", r"\b(hatasız|boyasız|tramer\s*yok|değişensiz|tramersiz)\b"),
            ("paket", r"\b(dream|flame|passion|style|impression|life|elegance|highline|comfortline|touch|icon|joy|titanium|prestige|gt-?line|amg|m\s*sport)\b"),
        ):
            eslesme = re.search(desen, birlesik, flags=re.IGNORECASE)
            if eslesme:
                ozellikler[anahtar] = eslesme.group(1)

    return metrekare_veya_km, yil, ozellikler


# ---------------------------------------------------------------------------
# GMAIL IMAP E-POSTA HTML AYRIŞTIRICI VE KÖPRÜ MOTORU
# ---------------------------------------------------------------------------


class _StdlibAnchorExtractor(HTMLParser):
    """BeautifulSoup kurulu değilse standart kütüphane ile bağlantı ve metin ayıklar."""

    def __init__(self) -> None:
        super().__init__()
        self.anchors: list[tuple[str, str]] = []
        self._current_href: Optional[str] = None
        self._current_text: list[str] = []
        self.all_text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if tag.lower() == "a":
            attr_map = dict(attrs)
            self._current_href = attr_map.get("href")
            self._current_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._current_href:
            self.anchors.append((self._current_href, " ".join(self._current_text).strip()))
            self._current_href = None
            self._current_text = []

    def handle_data(self, data: str) -> None:
        temiz = data.strip()
        if not temiz:
            return
        self.all_text_parts.append(temiz)
        if self._current_href is not None:
            self._current_text.append(temiz)


def _mime_baslik_coz(ham_baslik: Optional[str]) -> str:
    """MIME kodlanmış (UTF-8 / ISO-8859-9) e-posta başlığını okunabilir metne çevirir."""
    if not ham_baslik:
        return ""
    parcalar: list[str] = []
    for deger, karakter_seti in decode_header(ham_baslik):
        if isinstance(deger, bytes):
            encoding = karakter_seti or "utf-8"
            try:
                parcalar.append(deger.decode(encoding, errors="replace"))
            except LookupError:
                parcalar.append(deger.decode("utf-8", errors="replace"))
        else:
            parcalar.append(str(deger))
    return "".join(parcalar).strip()


def _eposta_html_govdesini_al(mesaj: Message) -> str:
    """MIME e-posta nesnesinden HTML (yoksa düz metin) gövdesini güvenli şekilde çıkarır."""
    html_parcalar: list[str] = []
    metin_parcalar: list[str] = []

    if mesaj.is_multipart():
        for part in mesaj.walk():
            icerik_tipi = part.get_content_type()
            disposition = str(part.get("Content-Disposition") or "").lower()
            if "attachment" in disposition:
                continue
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                cozulmus = payload.decode(charset, errors="replace")
            except LookupError:
                cozulmus = payload.decode("utf-8", errors="replace")
            if icerik_tipi == "text/html":
                html_parcalar.append(cozulmus)
            elif icerik_tipi == "text/plain":
                metin_parcalar.append(cozulmus)
    else:
        payload = mesaj.get_payload(decode=True)
        if payload:
            charset = mesaj.get_content_charset() or "utf-8"
            try:
                cozulmus = payload.decode(charset, errors="replace")
            except LookupError:
                cozulmus = payload.decode("utf-8", errors="replace")
            if mesaj.get_content_type() == "text/html":
                html_parcalar.append(cozulmus)
            else:
                metin_parcalar.append(cozulmus)

    return "\n".join(html_parcalar) if html_parcalar else "\n".join(metin_parcalar)


def _ilan_baglantisi_mi(url: str) -> bool:
    """Verilen URL'nin gerçek bir ilan detay sayfasına gidip gitmediğini denetler."""
    kucuk = url.lower()
    if any(engelli in kucuk for engelli in ("unsubscribe", "abonelik", "ayarlar", "hesabim", "gizlilik", "yardim")):
        return False
    return any(
        anahtar in kucuk
        for anahtar in ("/ilan/", "/detay", "classified", "listing", "satilik", "kiralik", "otomobil", "arazi-suv")
    )


def _baslik_sec(link_metni: str, kapsayici_metin: str, konu: str, site_adi: str, ilan_no: str) -> str:
    """Jenerik 'İlana Git' gibi buton metinleri yerine anlamlı ilan başlığını seçer."""
    temiz_link = " ".join(link_metni.split()).strip()
    if len(temiz_link) >= 8 and temiz_link.lower() not in _JENERIK_LINK_METINLERI:
        return temiz_link[:180]

    # Kapsayıcı metinden fiyat öncesindeki anlamlı başlık parçasını dene
    fiyatsiz = re.split(r"\d{1,3}(?:\.\d{3})+\s*(?:TL|TRY|₺)", kapsayici_metin, maxsplit=1, flags=re.IGNORECASE)[0]
    fiyatsiz = " ".join(fiyatsiz.split()).strip(" -|·:")
    if len(fiyatsiz) >= 10:
        return fiyatsiz[:180]

    if konu and len(konu.strip()) >= 8:
        return konu.strip()[:180]
    return f"{site_adi.title()} İlan #{ilan_no}"


def eposta_html_ilanlarini_ayikla(
    html_icerik: str,
    gonderici: str,
    konu: str,
    kategori: str = "konut",
    varsayilan_konum: str = "Belirtilmemiş",
    eposta_tarihi: Optional[str] = None,
) -> list[HamIlan]:
    """Bildirim e-postasının HTML içeriğinden ilan başlık, fiyat, konum, özellik ve linkini ayıklar."""
    if not html_icerik or not html_icerik.strip():
        return []

    site_genel = (
        site_adi_tespit_et(gonderici)
        or site_adi_tespit_et(konu)
        or site_adi_tespit_et(html_icerik)
    )
    ilanlar: list[HamIlan] = []
    gorulen_nolar: set[str] = set()

    if BeautifulSoup is not None:
        soup = BeautifulSoup(html_icerik, "html.parser")
        for baglanti in soup.find_all("a", href=True):
            href = yonlendirme_url_coz(str(baglanti.get("href") or ""))
            site_adi = site_adi_tespit_et(href) or site_genel
            if not site_adi or not _ilan_baglantisi_mi(href):
                continue

            tam_url = tam_url_olustur(href, site_adi)
            kapsayici = baglanti.find_parent(["tr", "td", "div", "article", "li"]) or baglanti
            kapsayici_metin = " ".join(kapsayici.get_text(" ", strip=True).split())
            if fiyat_temizle(kapsayici_metin) is None and kapsayici.parent is not None:
                ust_metin = " ".join(kapsayici.parent.get_text(" ", strip=True).split())
                if len(ust_metin) <= 900:
                    kapsayici_metin = ust_metin

            ilan_no = ilan_no_cikar(tam_url, site_adi, kapsayici_metin)
            if not ilan_no or ilan_no in gorulen_nolar:
                continue

            fiyat = fiyat_temizle(kapsayici_metin)
            if fiyat is None or fiyat <= 0:
                continue

            link_metin = " ".join(baglanti.get_text(" ", strip=True).split())
            baslik = _baslik_sec(link_metin, kapsayici_metin, konu, site_adi, ilan_no)
            konum = konum_ayikla(f"{kapsayici_metin} {konu}", varsayilan_konum)

            gorulen_nolar.add(ilan_no)
            m2_veya_km, yil, ozellikler = _ozelliklerden_metrik_ayikla(
                kategori=kategori,
                baslik=baslik,
                ozellik_metinleri=[kapsayici_metin],
            )
            ozellikler["eposta_konusu"] = konu
            if eposta_tarihi:
                ozellikler["eposta_tarihi"] = eposta_tarihi

            ilanlar.append(
                HamIlan(
                    ilan_no=ilan_no,
                    site_adi=site_adi,
                    baslik=baslik,
                    fiyat=fiyat,
                    konum=konum,
                    url=tam_url,
                    metrekare_veya_km=m2_veya_km,
                    yil=yil,
                    ozellikler=ozellikler,
                    ilan_tarihi=eposta_tarihi,
                    kaynak_modu="imap",
                )
            )
    else:
        ayristirici = _StdlibAnchorExtractor()
        ayristirici.feed(html_icerik)
        tum_metin = " ".join(ayristirici.all_text_parts)

        for ham_href, link_metin in ayristirici.anchors:
            href = yonlendirme_url_coz(ham_href)
            site_adi = site_adi_tespit_et(href) or site_genel
            if not site_adi or not _ilan_baglantisi_mi(href):
                continue

            tam_url = tam_url_olustur(href, site_adi)
            ilan_no = ilan_no_cikar(tam_url, site_adi, f"{link_metin} {tum_metin}")
            if not ilan_no or ilan_no in gorulen_nolar:
                continue

            konum_idx = tum_metin.find(link_metin) if link_metin else -1
            pencere = (
                tum_metin[max(0, konum_idx - 140) : konum_idx + 280]
                if konum_idx != -1
                else tum_metin
            )
            fiyat = fiyat_temizle(pencere) or fiyat_temizle(tum_metin)
            if fiyat is None or fiyat <= 0:
                continue

            baslik = _baslik_sec(link_metin, pencere, konu, site_adi, ilan_no)
            konum = konum_ayikla(f"{pencere} {konu}", varsayilan_konum)

            gorulen_nolar.add(ilan_no)
            m2_veya_km, yil, ozellikler = _ozelliklerden_metrik_ayikla(
                kategori=kategori,
                baslik=baslik,
                ozellik_metinleri=[pencere],
            )
            ozellikler["eposta_konusu"] = konu
            if eposta_tarihi:
                ozellikler["eposta_tarihi"] = eposta_tarihi

            ilanlar.append(
                HamIlan(
                    ilan_no=ilan_no,
                    site_adi=site_adi,
                    baslik=baslik,
                    fiyat=fiyat,
                    konum=konum,
                    url=tam_url,
                    metrekare_veya_km=m2_veya_km,
                    yil=yil,
                    ozellikler=ozellikler,
                    ilan_tarihi=eposta_tarihi,
                    kaynak_modu="imap",
                )
            )

    return ilanlar


def _imap_tarih_filtresi(gun_sayisi: int) -> str:
    """IMAP SINCE kriteri için İngilizce ay kısaltmalı tarih üretir (örn: '17-Nov-2026')."""
    aylar = (
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    )
    hedef = datetime.now() - timedelta(days=max(1, int(gun_sayisi)))
    return f"{hedef.day:02d}-{aylar[hedef.month - 1]}-{hedef.year}"


class ImapEpostaKopruScraper:
    """7/24 Bulut Sunucusu için ana Gmail IMAP 'Yeni İlan Bildirimi' tarayıcısı."""

    def __init__(
        self,
        imap_host: Optional[str] = None,
        imap_port: Optional[int] = None,
        imap_email: Optional[str] = None,
        imap_app_password: Optional[str] = None,
        klasor: Optional[str] = None,
        okundu_isaretle: Optional[bool] = None,
        geriye_donuk_gun: Optional[int] = None,
    ) -> None:
        self.imap_host = (imap_host or os.getenv("IMAP_HOST", "imap.gmail.com")).strip()
        self.imap_port = int(imap_port or os.getenv("IMAP_PORT", "993"))
        self.imap_email = (imap_email or os.getenv("IMAP_EMAIL", "")).strip()
        self.imap_app_password = (imap_app_password or os.getenv("IMAP_APP_PASSWORD", "")).strip()
        self.klasor = (klasor or os.getenv("IMAP_FOLDER", "INBOX")).strip() or "INBOX"
        if okundu_isaretle is None:
            self.okundu_isaretle = os.getenv("IMAP_MARK_SEEN", "false").strip().lower() in {
                "1",
                "true",
                "evet",
                "yes",
            }
        else:
            self.okundu_isaretle = bool(okundu_isaretle)
        self.geriye_donuk_gun = int(
            geriye_donuk_gun if geriye_donuk_gun is not None else os.getenv("IMAP_LOOKBACK_DAYS", "3")
        )

    def bildirim_maillerini_tara(
        self,
        kriter: dict[str, Any],
        sadece_okunmamis: bool = False,
        maks_eposta: int = 40,
        okundu_isaretle: Optional[bool] = None,
    ) -> list[HamIlan]:
        """Hedef siteye ait yeni ilan bildirim e-postalarını Gmail IMAP'ten okuyup ayıklar."""
        if not self.imap_email or not self.imap_app_password:
            raise ImapBaglantiHatasi(
                "Gmail IMAP bilgileri (IMAP_EMAIL / IMAP_APP_PASSWORD) tanımlı değil. "
                "Render/Railway Environment Variables veya backend/.env üzerinden tanımlayın."
            )

        hedef_site = str(kriter["site_adi"]).strip().lower()
        kategori = str(kriter["kategori"]).strip().lower()
        varsayilan_konum = str(kriter.get("konum") or "").strip()
        alanlar = SITE_EMAIL_DOMAINS.get(hedef_site, (hedef_site,))
        isaretle = self.okundu_isaretle if okundu_isaretle is None else okundu_isaretle

        bulunan_ilanlar: list[HamIlan] = []
        gorulen_nolar: set[str] = set()
        baglanti: Optional[imaplib.IMAP4_SSL] = None

        try:
            baglanti = imaplib.IMAP4_SSL(self.imap_host, self.imap_port, timeout=25)
            baglanti.login(self.imap_email, self.imap_app_password)
            durum_secim, _ = baglanti.select(self.klasor, readonly=not isaretle)
            if durum_secim != "OK":
                raise ImapBaglantiHatasi(f"IMAP klasörü açılamadı: {self.klasor}")

            tarih_esigi = _imap_tarih_filtresi(self.geriye_donuk_gun)
            eposta_idleri: list[bytes] = []

            for alan in alanlar:
                if sadece_okunmamis:
                    durum, veri = baglanti.search(None, "UNSEEN", "FROM", f'"{alan}"')
                else:
                    durum, veri = baglanti.search(
                        None, "SINCE", tarih_esigi, "FROM", f'"{alan}"'
                    )
                if durum == "OK" and veri and veri[0]:
                    eposta_idleri.extend(veri[0].split())

            tekil_idler = list(dict.fromkeys(eposta_idleri))[-maks_eposta:]
            logger.info(
                "Gmail IMAP taraması: site=%s için %d bildirim e-postası inceleniyor (son %d gün).",
                hedef_site,
                len(tekil_idler),
                self.geriye_donuk_gun,
            )

            for mail_id in reversed(tekil_idler):
                try:
                    durum, icerik = baglanti.fetch(mail_id, "(RFC822)")
                    if durum != "OK" or not icerik or not icerik[0]:
                        continue
                    ham_bayt = icerik[0][1]
                    if not isinstance(ham_bayt, bytes):
                        continue

                    mesaj = email.message_from_bytes(ham_bayt)
                    gonderici = _mime_baslik_coz(mesaj.get("From"))
                    konu = _mime_baslik_coz(mesaj.get("Subject"))
                    eposta_tarihi = str(mesaj.get("Date") or "").strip() or None
                    html_govde = _eposta_html_govdesini_al(mesaj)

                    ayiklananlar = eposta_html_ilanlarini_ayikla(
                        html_icerik=html_govde,
                        gonderici=gonderici,
                        konu=konu,
                        kategori=kategori,
                        varsayilan_konum=varsayilan_konum,
                        eposta_tarihi=eposta_tarihi,
                    )
                    for ilan in ayiklananlar:
                        if ilan.site_adi == hedef_site and ilan.ilan_no not in gorulen_nolar:
                            gorulen_nolar.add(ilan.ilan_no)
                            bulunan_ilanlar.append(ilan)

                    if isaretle and ayiklananlar:
                        baglanti.store(mail_id, "+FLAGS", "\\Seen")
                except Exception as exc:
                    logger.error("E-posta ayrıştırılırken hata (id=%s): %s", mail_id, exc)

            logger.info(
                "Gmail IMAP taraması tamamlandı (site=%s, bulunan_ilan=%d)",
                hedef_site,
                len(bulunan_ilanlar),
            )
            return bulunan_ilanlar
        except ImapBaglantiHatasi:
            raise
        except imaplib.IMAP4.error as exc:
            logger.error("Gmail IMAP oturum/sorgu hatası: %s", exc)
            raise ImapBaglantiHatasi(
                f"Gmail IMAP doğrulama veya sorgu hatası: {exc}. Uygulama Şifresini kontrol edin."
            ) from exc
        except OSError as exc:
            logger.error("IMAP ağ bağlantı hatası (%s:%d): %s", self.imap_host, self.imap_port, exc)
            raise ImapBaglantiHatasi(
                f"IMAP sunucusuna ({self.imap_host}:{self.imap_port}) bağlanılamadı: {exc}"
            ) from exc
        finally:
            if baglanti is not None:
                try:
                    baglanti.logout()
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# BİRLEŞİK TARAMA GİRİŞ NOKTASI (TEK MOTOR: GMAIL IMAP)
# ---------------------------------------------------------------------------


def kriter_icin_ilanlari_cek(
    kriter: dict[str, Any],
    imap_scraper: Optional[ImapEpostaKopruScraper] = None,
) -> tuple[list[HamIlan], str]:
    """Aktif kriter için Gmail IMAP üzerinden yeni ilan bildirimlerini çeker.

    Returns:
        (bulunan_ilanlar, "imap")
    """
    imap = imap_scraper or ImapEpostaKopruScraper()
    ilanlar = imap.bildirim_maillerini_tara(kriter)
    return ilanlar, "imap"
