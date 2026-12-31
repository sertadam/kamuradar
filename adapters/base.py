from __future__ import annotations

import io
import logging
import os
import random
import re
import time
import zipfile
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

import config
from models import Ilan
from parser_detay import detaylandir
from parser_tr import ayristir, metin_coz, tr_normalize
from pdf_okuyucu import pdf_metni

log = logging.getLogger(__name__)
ALIM = r"alim|alacak|alinacak|istihdam|personel|zabita|itfaiye"
KURUM = re.compile(
    r"^(.{3,90}?(?:Bakanlığı|Başkanlığı|Üniversitesi|Rektörlüğü|Müdürlüğü|Belediyesi|Kurumu|Valiliği|Hastanesi))"
)


class Engel(Exception):
    def __init__(self, durum: str, mesaj: str, http_kodu: int | None = None):
        super().__init__(mesaj)
        self.durum, self.http_kodu = durum, http_kodu


@dataclass
class Rapor:
    kod: str
    manuel_url: str
    durum: str = "OK"
    http_kodu: int | None = None
    hata: str = ""
    ilanlar: list[Ilan] = field(default_factory=list)
    eksik_idler: set[str] = field(default_factory=set)


class BaseAdapter:
    kod = ""
    ad = ""
    url = ""
    desen = ALIM
    js_gerekli = False
    azami = 30

    def __init__(self) -> None:
        self.istemci = self._istemci(True)

    @staticmethod
    def _istemci(dogrula: bool) -> httpx.Client:
        return httpx.Client(
            headers={"User-Agent": config.USER_AGENT, "Accept-Language": "tr-TR,tr"},
            timeout=config.ZAMAN_ASIMI,
            follow_redirects=True,
            verify=dogrula,
        )

    def indir(self, url: str) -> tuple[bytes, str, str, int]:
        """(gövde, içerik türü, son adres, HTTP kodu)"""
        istemci, hata, kod = self.istemci, "", None
        for deneme in range(config.DENEME_SAYISI):
            time.sleep(config.ISTEK_ARASI if not deneme else config.BEKLEME_TABANI ** deneme + random.random())
            try:
                with istemci.stream("GET", url) as yanit:
                    kod = yanit.status_code
                    if kod in (401, 403):
                        raise Engel("ERISIM_ENGELI", f"HTTP {kod}", kod)
                    if kod == 429 or kod >= 500:
                        hata = f"HTTP {kod}"
                        continue
                    if kod >= 400:
                        raise Engel("BAGLANTI_HATASI", f"HTTP {kod}", kod)
                    govde = bytearray()
                    for parca in yanit.iter_bytes():
                        govde += parca
                        if len(govde) > 5 * 1024 * 1024:
                            raise Engel("KISMI", "Dosya 5 MB sınırını aşıyor", kod)
                    return bytes(govde), yanit.headers.get("content-type", ""), str(yanit.url), kod
            except httpx.HTTPError as exc:
                hata = f"{type(exc).__name__}: {exc}"
                gov = (urlsplit(url).hostname or "").endswith(".gov.tr")
                # Sertifika doğrulaması yalnızca açıkça izin verilirse kapatılır.
                if "CERTIFICATE_VERIFY_FAILED" in hata and gov and os.getenv("SSL_GEVSEK") == "true":
                    log.warning("SSL doğrulaması kapatılarak deneniyor: %s", url)
                    istemci = self._istemci(False)
        raise Engel("ERISIM_ENGELI" if kod == 429 else "BAGLANTI_HATASI", hata, kod)

    def tarayiciyla(self, url: str) -> str:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            tarayici = p.chromium.launch()
            try:
                sayfa = tarayici.new_page(user_agent=config.USER_AGENT, locale="tr-TR")
                yanit = sayfa.goto(url, wait_until="networkidle", timeout=45000)
                if yanit and yanit.status in (401, 403, 429):
                    raise Engel("ERISIM_ENGELI", f"HTTP {yanit.status}", yanit.status)
                return sayfa.content()
            finally:
                tarayici.close()

    def linkler(self, html: str, taban: str, desen: str, en_az: int = 12) -> list[tuple[str, str]]:
        sonuc: dict[str, str] = {}
        for a in BeautifulSoup(html, "html.parser").select("a[href]"):
            yazi = " ".join(a.get_text(" ").split()) or a.get("title", "")
            adres = urljoin(taban, a["href"])
            if adres.startswith("http") and len(yazi) >= en_az and re.search(desen, tr_normalize(yazi)):
                sonuc.setdefault(adres, yazi)
        return list(sonuc.items())

    def baglantilar(self, html: str, taban: str) -> list[tuple[str, str]]:
        return self.linkler(html, taban, self.desen)

    def belge_metni(self, url: str) -> tuple[str, list[str]]:
        govde, tur, son, _ = self.indir(url)
        if govde[:4] == b"%PDF":
            metin, _hata = pdf_metni(govde)
            return re.sub(r"(?<![.;:])\n(?=[a-zçğıöşü(])", " ", metin), [son]
        if son.lower().endswith(".docx"):
            with zipfile.ZipFile(io.BytesIO(govde)) as z:
                xml = z.read("word/document.xml").decode("utf-8")
            return re.sub(r"<[^>]+>", "", xml.replace("</w:p>", "\n")), []
        if "html" not in tur:
            return "", []
        corba = BeautifulSoup(metin_coz(govde), "html.parser")
        for etiket in corba(["script", "style", "nav", "header", "footer"]):
            etiket.decompose()
        pdfler = [
            urljoin(son, a["href"])
            for a in corba.select("a[href]")
            if urlsplit(a["href"]).path.lower().endswith(".pdf")
        ][:3]
        for etiket in corba.select("br,p,li,tr,div,h1,h2,h3,h4"):
            etiket.append("\n")
        return corba.get_text(" "), pdfler

    def ilan_uret(self, url: str, baslik: str, ozet: str = "") -> tuple[Ilan, bool]:
        metin, pdfler, tamam = ozet, [], True
        try:
            govde_metni, pdfler = self.belge_metni(url)
            metin = f"{ozet}\n{govde_metni}"
            for pdf in [p for p in pdfler if p != url]:
                metin += "\n" + self.belge_metni(pdf)[0]
        except Exception as exc:  # tek ilan hatası kaynağı durdurmasın
            log.warning("%s detay okunamadı: %s", url, exc)
            tamam = False
        eslesme = KURUM.match(baslik)
        ilan = ayristir(self.kod, eslesme[1] if eslesme else self.ad, baslik, url, metin)
        ilan.kaynak_site, ilan.ek_pdf_urlleri = self.ad, pdfler
        return detaylandir(ilan, metin), tamam

    def liste(self, zorla: bool) -> tuple[list[tuple], int]:
        """(url, başlık[, özet]) listesi ve HTTP kodu döndürür."""
        tarayici = zorla or (self.js_gerekli and config.playwright_acik())
        if tarayici:
            html, son, kod = self.tarayiciyla(self.url), self.url, 200
        else:
            govde, _, son, kod = self.indir(self.url)
            html = metin_coz(govde)
        bulunan = self.baglantilar(html, son)
        if not bulunan and not tarayici and config.playwright_acik():
            html, tarayici = self.tarayiciyla(self.url), True
            bulunan = self.baglantilar(html, self.url)
        if not bulunan:
            if "captcha" in html.lower():
                raise Engel("ERISIM_ENGELI", "CAPTCHA olabilir; elle kontrol edin", kod)
            if self.js_gerekli and not tarayici:
                raise Engel("JS_GEREKLI", "Liste JavaScript/form gerektiriyor", kod)
        return bulunan, kod

    def tara(self, zorla_playwright: bool = False) -> Rapor:
        rapor = Rapor(self.kod, self.url)
        try:
            bulunan, rapor.http_kodu = self.liste(zorla_playwright)
            if not bulunan:
                rapor.durum, rapor.hata = "KISMI", "İlan bağlantısı bulunamadı; elle kontrol edin"
            for url, baslik, *ozet in bulunan[: self.azami]:
                ilan, tamam = self.ilan_uret(url, baslik, *ozet)
                rapor.ilanlar.append(ilan)
                if not tamam:
                    rapor.eksik_idler.add(ilan.id)
                    rapor.durum, rapor.hata = "KISMI", "Bazı ilan detayları okunamadı"
        except Engel as exc:
            rapor.durum, rapor.http_kodu, rapor.hata = exc.durum, exc.http_kodu, str(exc)
        except Exception as exc:
            log.exception("%s taranamadı", self.kod)
            rapor.durum, rapor.hata = "BAGLANTI_HATASI", f"{type(exc).__name__}: {exc}"
        return rapor
