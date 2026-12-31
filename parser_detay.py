from __future__ import annotations

import re

from models import Ilan
from parser_tr import _CUMLE, ILLER, kpss_puanlari, tr_normalize

UNVANLAR = [
    "Koruma ve Güvenlik Görevlisi", "Güvenlik Görevlisi", "Destek Personeli", "Büro Personeli",
    "Temizlik Görevlisi", "Zabıta Memuru", "İtfaiye Eri", "Teknisyen", "Tekniker", "Hizmetli",
    "Hemşire", "Mühendis", "Şoför", "Memur",
]
_ADLAR = {tr_normalize(u): u for u in UNVANLAR}
_KADRO = re.compile(
    r"\b(\d{1,4})\s*(?:\([^)]*\)\s*)?(?:adet\s+|kisi\s+)?("
    + "|".join(sorted(_ADLAR, key=len, reverse=True))
    + ")"
)
OGRENIM = {
    "İlköğretim": r"ilkogretim|ilkokul",
    "Ortaöğretim": r"\blise(?:si)?\b|ortaogretim",
    "Ön Lisans": r"\bon\s?lisans",
    "Lisans": r"(?<!on )\blisans\b",
}
BELGELER = {
    "Diploma": r"diploma|mezuniyet belgesi",
    "Adli Sicil": r"adli sicil",
    "Sağlık Raporu": r"saglik (?:kurulu )?raporu",
    "KPSS Sonuç Belgesi": r"kpss sonuc belgesi",
    "SGK Hizmet Dökümü": r"(?:sgk|sosyal guvenlik)[^.;\n]{0,30}(?:dokum|hizmet)|hizmet dokumu",
    "Vesikalık": r"vesikalik|fotograf",
}


def _cumleler(metin: str, desen: str) -> str | None:
    bulunan = [c.strip() for c in _CUMLE.split(metin) if re.search(desen, tr_normalize(c))]
    return " / ".join(bulunan)[:300] or None


def _ogrenim(duz: str) -> list[str]:
    return [ad for ad, desen in OGRENIM.items() if re.search(desen, duz)]


def _kadrolar(ilan: Ilan, metin: str) -> list[dict]:
    kadrolar = []
    for cumle in _CUMLE.split(metin):
        puanlar = kpss_puanlari(cumle) or ilan.kpss_puan_eslesmeleri
        tur, taban = next(iter(puanlar.items())) if len(puanlar) == 1 else (None, None)
        duz = tr_normalize(cumle)
        for adet, unvan in _KADRO.findall(duz):
            if 2000 <= int(adet) <= 2099 or int(adet) == 0:
                continue
            kadrolar.append({
                "unvan": _ADLAR[unvan],
                "kontenjan": int(adet),
                "ogrenim": ", ".join(_ogrenim(duz)) or None,
                "kpss_turu": tur,
                "taban_puan": taban,
                "notlar": cumle.strip()[:200],
            })
    return kadrolar


def _askerlik(duz: str) -> str:
    if re.search(r"askerlik[^.;\n]{0,60}tecil|tecilli", duz):
        return "Tecilli"
    if re.search(r"askerlik[^.;\n]{0,60}(?:muaf|yapmis|tamamla|ilisigi)", duz):
        return "Tamamlanmış / Muaf"
    return "Belirtilmemiş"


def _kanal(metin: str) -> str:
    duz = tr_normalize(_cumleler(metin, r"basvur") or "")
    for ad, desen in (
        ("e-Devlet / Kariyer Kapısı", r"kariyer kapisi|e-devlet|turkiye\.gov"),
        ("İŞKUR", r"iskur"),
        ("Şahsen / Posta", r"sahsen|posta|elden"),
        ("Kurum Sitesi", r"internet (?:adresi|sitesi)|web sitesi"),
    ):
        if re.search(desen, duz):
            return ad
    return "Belirtilmemiş"


def detaylandir(ilan: Ilan, metin: str) -> Ilan:
    duz = tr_normalize(metin)
    il_adlari = {tr_normalize(i) for i in ILLER} | {"buyuksehir"}
    adaylar = re.findall(
        r"\b([A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü]+)\s+(?:[iİ]lçesi|İLÇESİ|Belediye|BELEDİYE)",
        f"{ilan.kurum}\n{ilan.baslik}\n{metin}",
    )
    ilan.ilceler = sorted({a for a in adaylar if tr_normalize(a) not in il_adlari})
    duzeyler = _ogrenim(duz)
    ilan.ogrenim_duzeyleri = duzeyler + (["Karma"] if len(duzeyler) > 1 else []) or ["Belirtilmemiş"]
    ilan.kadro_listesi = _kadrolar(ilan, metin)
    toplam = sum(k["kontenjan"] for k in ilan.kadro_listesi)
    if not toplam:
        m = re.search(r"\b(\d{1,4})\s*(?:adet )?(?:surekli )?(?:isci|personel|memur) al", duz)
        toplam = int(m[1]) if m and not 2000 <= int(m[1]) <= 2099 else 0
    ilan.kontenjan_toplam = toplam or None
    ilan.basvuru_kanali = _kanal(metin)
    ilan.ozel_sartlar = {
        "ehliyet": [b for b in ilan.gerekli_belgeler_ozel if "Ehliyet" in b or b in ("SRC", "Psikoteknik")],
        "sertifikalar": [
            b for b in ilan.gerekli_belgeler_ozel if "Ehliyet" not in b and b not in ("SRC", "Psikoteknik")
        ],
        "yabanci_dil": _cumleler(metin, r"\byds\b|yokdil|yabanci dil|ingilizce|almanca"),
        "yas_siniri": _cumleler(metin, r"\b\d{2} yas"),
        "askerlik": _askerlik(duz),
        "tecrube": _cumleler(metin, r"tecrube|deneyim"),
        "ikamet_sarti": ilan.ikamet_sarti,
        "boy_kilo_sarti": _cumleler(metin, r"\bboy(?:u|da| uzunlugu)?\b|\bkilo(?:su)?\b"),
        "cinsiyet_sarti": _cumleler(metin, r"\b(?:erkek|kadin|bayan) (?:aday|olmak|personel)"),
        "ozel_kontenjan_turu": ilan.ozel_kontenjan_turu,
        "gerekli_belgeler": [ad for ad, desen in BELGELER.items() if re.search(desen, duz)],
    }
    ilan.ozet_metin = " ".join(metin.split())[:350]
    taban_var = any(v is not None for v in ilan.kpss_puan_eslesmeleri.values())
    kpss_net = ilan.kpss_yil_kurali == "KPSS_SARTSIZ" or taban_var
    if ilan.son_basvuru_tarihi and ilan.iller and kpss_net:
        ilan.ayristirma_guveni = "YUKSEK"
    elif ilan.son_basvuru_tarihi or taban_var:
        ilan.ayristirma_guveni = "ORTA"
    else:
        ilan.ayristirma_guveni = "KONTROL_ET"
    return ilan
