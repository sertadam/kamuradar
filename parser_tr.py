from __future__ import annotations

import re
import unicodedata
from datetime import date

from models import Ilan, ilan_id

_HARITA = str.maketrans("İIıŞşĞğÜüÖöÇçÂâÎîÛû", "iiissgguuooccaaiiuu")

ILLER = (
    "Adana,Adıyaman,Afyonkarahisar,Ağrı,Amasya,Ankara,Antalya,Artvin,Aydın,Balıkesir,Bilecik,"
    "Bingöl,Bitlis,Bolu,Burdur,Bursa,Çanakkale,Çankırı,Çorum,Denizli,Diyarbakır,Edirne,Elazığ,"
    "Erzincan,Erzurum,Eskişehir,Gaziantep,Giresun,Gümüşhane,Hakkari,Hatay,Isparta,Mersin,"
    "İstanbul,İzmir,Kars,Kastamonu,Kayseri,Kırklareli,Kırşehir,Kocaeli,Konya,Kütahya,Malatya,"
    "Manisa,Kahramanmaraş,Mardin,Muğla,Muş,Nevşehir,Niğde,Ordu,Rize,Sakarya,Samsun,Siirt,"
    "Sinop,Sivas,Tekirdağ,Tokat,Trabzon,Tunceli,Şanlıurfa,Uşak,Van,Yozgat,Zonguldak,Aksaray,"
    "Bayburt,Karaman,Kırıkkale,Batman,Şırnak,Bartın,Ardahan,Iğdır,Yalova,Karabük,Kilis,"
    "Osmaniye,Düzce"
).split(",")

AYLAR = "ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik".split()

BELGE_DESENLERI = {
    **{
        f"{s} Sınıfı Ehliyet": rf"\b{s.lower()}\s*(?:(?:sinifi|grubu)\b|surucu belgesi|ehliyet)"
        for s in "BCDE"
    },
    "SRC": r"\bsrc\b",
    "Psikoteknik": r"psikoteknik",
    "İSG": r"(?:is sagligi ve guvenligi|\bisg\b)[^.;\n]{0,30}(?:sertifika|belge|uzman)",
    "Özel Güvenlik Kartı": r"ozel guvenlik[^.;\n]{0,20}(?:kimlik|sertifika|kart)",
    "Forklift": r"forklift",
    "Hijyen": r"hijyen (?:egitimi )?(?:belge|sertifika)",
    "İlk Yardım": r"ilk\s?yardim(?:ci)? (?:sertifika|belge)",
    "MEB Bilgisayar": r"bilgisayar isletmen",
    "İşaret Dili": r"isaret dili",
}

_TARIH = re.compile(
    rf"\b(\d{{1,2}})(?:[./](\d{{1,2}})[./]|\s+({'|'.join(AYLAR)})\s+)(20\d\d)\b"
)
_TUR = re.compile(r"(?<![a-z])(?:kpss\s*)?p\s*-?\s*(\d{1,3})(?!\d)")
_SKOR = re.compile(
    r"(?:en az|asgari|minimum)\s+(?<![\d.,])(\d{2}(?:[.,]\d+)?)(?!\d|[.,]\d|\s*(?:yas|yil))"
    r"|(?<![\d.,a-z-])(?<!p )(\d{2}(?:[.,]\d+)?)\s*(?:puan\b|ve (?:uzeri|ustu))"
)
_CUMLE = re.compile(r"[;\n•]|\.(?!\d)")


def tr_normalize(metin: str) -> str:
    """Arama ve regex için Türkçe duyarsız, küçük harfli ASCII'ye yakın biçim."""
    return unicodedata.normalize("NFC", metin).translate(_HARITA).lower()


def metin_coz(veri: bytes) -> str:
    """UTF-8'i katı dener; olmazsa Windows-1254 (ISO-8859-9 üst kümesi) kullanır."""
    try:
        return veri.decode("utf-8-sig")
    except UnicodeDecodeError:
        return veri.decode("cp1254", errors="replace")


def il_bul(metin: str) -> list[str]:
    duz = tr_normalize(metin)
    iller = [il for il in ILLER if re.search(rf"\b{tr_normalize(il)}\b", duz)]
    if re.search(r"turkiye geneli|tum turkiye", duz):
        iller.append("Türkiye Geneli")
    return iller


def kpss_puanlari(metin: str) -> dict[str, float | None]:
    """Her puan türünü yalnızca kendi cümleciğindeki barajla eşler."""
    duz = tr_normalize(metin)
    duz = re.sub(
        r"(p\s*-?\s*\d{1,3})\s*(?:,|/|ve\b|veya\b|ile\b)\s*(?=(?:kpss\s*)?p\s*-?\s*\d)",
        r"\1 / ",
        duz,
    )
    sonuc: dict[str, float | None] = {}
    for parca in re.split(r"[;\n•]|\.(?!\d)|,(?!\d)", duz):
        turler = [f"P{m}" for m in _TUR.findall(parca)]
        if not turler:
            continue
        skorlar = [float((a or b).replace(",", ".")) for a, b in _SKOR.findall(parca)]
        if len(skorlar) == 1:
            skorlar *= len(turler)
        if len(skorlar) != len(turler):
            skorlar = [None] * len(turler)
        for tur, skor in zip(turler, skorlar):
            if sonuc.get(tur) is None:
                sonuc[tur] = skor
    return sonuc


def yil_kurali(metin: str) -> str:
    duz = tr_normalize(metin)
    if re.search(r"kpss\s*(?:sarti?\s*(?:aranmaz|aranmayacak|yoktur|olmaksizin)|sartsiz)", duz):
        return "KPSS_SARTSIZ"
    yillar: set[str] = set()
    for cumle in _CUMLE.split(duz):
        if "kpss" in cumle:
            yillar.update(re.findall(r"(?<![\d./])(20\d\d)(?![\d./])", cumle))
    if {"2024", "2026"} <= yillar:
        return "2024_VEYA_2026"
    if len(yillar) == 1 and yillar <= {"2024", "2026"}:
        return yillar.pop()
    return "BELIRSIZ"


def son_basvuru(metin: str) -> date | None:
    tarihler = []
    for cumle in _CUMLE.split(tr_normalize(metin)):
        if "basvur" not in cumle:
            continue
        for gun, ay, ay_adi, yil in _TARIH.findall(cumle):
            try:
                tarihler.append(date(int(yil), int(ay) if ay else AYLAR.index(ay_adi) + 1, int(gun)))
            except ValueError:
                continue
    return max(tarihler, default=None)


def ozel_kontenjan(baslik: str, metin: str) -> str:
    bas, duz = tr_normalize(baslik), tr_normalize(f"{baslik} {metin}")
    if re.search(r"(?:sadece|yalnizca) engelli", duz) or re.search(r"engelli (?:isci|personel|memur)", bas):
        return "Sadece Engelli"
    eski = r"(?:eski hukumlu|\btmy\b)"
    if re.search(rf"(?:sadece|yalnizca) {eski}", duz) or re.search(eski, bas):
        return "Sadece Eski Hükümlü / TMY"
    return "Genel"


def ayristir(
    kaynak_kodu: str,
    kurum: str,
    baslik: str,
    ilan_url: str,
    metin: str,
    yayin_tarihi: date | None = None,
) -> Ilan:
    tam = f"{kurum}\n{baslik}\n{metin}"
    duz = tr_normalize(tam)
    ikamet = next(
        (
            c.strip()
            for c in _CUMLE.split(metin)
            if re.search(r"ikamet (?:etmek|ediyor|eden|etme|etmis|sarti|zorunlu)", tr_normalize(c))
        ),
        None,
    )
    return Ilan(
        id=ilan_id(kaynak_kodu, kurum, baslik, ilan_url),
        kaynak_kodu=kaynak_kodu,
        kurum=kurum,
        baslik=baslik,
        ilan_url=ilan_url,
        iller=il_bul(tam),
        kpss_yil_kurali=yil_kurali(tam),
        kpss_puan_eslesmeleri=kpss_puanlari(tam),
        gerekli_belgeler_ozel=[ad for ad, desen in BELGE_DESENLERI.items() if re.search(desen, duz)],
        ozel_kontenjan_turu=ozel_kontenjan(baslik, metin),
        ikamet_sarti=ikamet,
        mulakatsiz=bool(re.search(r"mulakatsiz|(?:mulakat|sozlu sinav) yapil(?:maksizin|madan)", duz)),
        yayin_tarihi=yayin_tarihi,
        son_basvuru_tarihi=son_basvuru(tam),
    )
