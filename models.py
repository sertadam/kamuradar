from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date


@dataclass
class Profil:
    kpss_yil: int
    kpss_turu: str
    kpss_puan: float
    oncelikli_iller: list[str] = field(default_factory=list)
    cevre_iller: list[str] = field(default_factory=list)
    hedef_kadrolar: list[str] = field(default_factory=list)
    belgeler: list[str] = field(default_factory=list)
    ikamet_il: str = ""
    acik_ozel_kontenjanlar: list[str] = field(default_factory=list)


@dataclass
class Ilan:
    kaynak_kodu: str
    kurum: str
    baslik: str
    ilan_url: str
    iller: list[str] = field(default_factory=list)
    kpss_yil_kurali: str = "BELIRSIZ"
    kpss_puan_eslesmeleri: dict[str, float | None] = field(default_factory=dict)
    gerekli_belgeler_ozel: list[str] = field(default_factory=list)
    ozel_kontenjan_turu: str = "Genel"
    ikamet_sarti: str | None = None
    mulakatsiz: bool = False
    yayin_tarihi: date | None = None
    son_basvuru_tarihi: date | None = None
    id: str = ""
    kaynak_site: str = ""
    ek_pdf_urlleri: list[str] = field(default_factory=list)
    guncelleme_tarihi: str | None = None
    tespit_zamani_tr: str = ""
    durum_etiketi: str = ""
    degisiklik_gecmisi: list[dict] = field(default_factory=list)
    ilceler: list[str] = field(default_factory=list)
    kadro_listesi: list[dict] = field(default_factory=list)
    kontenjan_toplam: int | None = None
    ogrenim_duzeyleri: list[str] = field(default_factory=list)
    basvuru_kanali: str = "Belirtilmemiş"
    ozel_sartlar: dict = field(default_factory=dict)
    ozet_metin: str = ""
    ayristirma_guveni: str = "KONTROL_ET"


@dataclass
class Sonuc:
    sinif: str
    skor: int = 0
    eksik_belgeler: list[str] = field(default_factory=list)
    puan_farki: float | None = None
    kalan_gun: int | None = None
    notlar: list[str] = field(default_factory=list)


def ilan_id(*parcalar: str) -> str:
    ham = "|".join(" ".join(p.split()).casefold() for p in parcalar)
    return hashlib.sha256(ham.encode("utf-8")).hexdigest()
