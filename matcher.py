from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from models import Ilan, Profil, Sonuc
from parser_tr import tr_normalize

TR = ZoneInfo("Europe/Istanbul")


def eslestir(ilan: Ilan, profil: Profil, simdi: datetime | None = None) -> Sonuc:
    """simdi verilirse saat dilimi bilgisi taşımalıdır."""
    bugun = (simdi or datetime.now(TR)).astimezone(TR).date()
    kalan = (ilan.son_basvuru_tarihi - bugun).days if ilan.son_basvuru_tarihi else None
    sahip = {tr_normalize(b) for b in profil.belgeler}
    eksik = [b for b in ilan.gerekli_belgeler_ozel if tr_normalize(b) not in sahip]
    s = Sonuc(sinif="", eksik_belgeler=eksik, kalan_gun=kalan)

    if kalan is not None and kalan < 0:
        s.sinif = "SURESI_DOLDU"
        return s
    ozel = ilan.ozel_kontenjan_turu
    if ozel != "Genel" and ozel not in profil.acik_ozel_kontenjanlar:
        s.sinif = "OZEL_KONTENJAN"
        return s

    kural = ilan.kpss_yil_kurali
    taban = None
    if kural != "KPSS_SARTSIZ":
        if kural in ("2024", "2026") and kural != str(profil.kpss_yil):
            s.sinif = "YIL_UYUMSUZ"
            return s
        puanlar = ilan.kpss_puan_eslesmeleri
        if puanlar and profil.kpss_turu not in puanlar:
            s.sinif = "TUR_UYUMSUZ"
            return s
        taban = puanlar.get(profil.kpss_turu)
        if taban is not None:
            s.puan_farki = round(profil.kpss_puan - taban, 2)
            if s.puan_farki < 0:
                s.sinif = "PUAN_YETERSIZ"
                return s

    if kural == "KPSS_SARTSIZ":
        s.sinif = "KPSS_SARTSIZ"
    elif kural == "BELIRSIZ" or taban is None:
        s.sinif = "KONTROL_ET"
        s.notlar.append("Sınav yılı veya taban puan net çıkarılamadı.")
    else:
        s.sinif = "UYGUN_EK_BELGE_GEREKLI" if eksik else "TAM_UYGUN"

    if ilan.ikamet_sarti:
        iller = {tr_normalize(i) for i in ilan.iller}
        if tr_normalize(profil.ikamet_il) not in iller:
            s.sinif = "KONTROL_ET"
            s.notlar.append(f"İkamet şartını kontrol edin: {ilan.ikamet_sarti}")

    s.skor = _skor(ilan, profil, s, bugun)
    return s


def _skor(ilan: Ilan, profil: Profil, s: Sonuc, bugun) -> int:
    iller = {tr_normalize(i) for i in ilan.iller}
    if iller & {tr_normalize(i) for i in profil.oncelikli_iller}:
        puan = 35.0
    elif iller & {tr_normalize(i) for i in profil.cevre_iller}:
        puan = 22.0
    elif "turkiye geneli" in iller:
        puan = 15.0
    else:
        puan = 5.0 if iller else 0.0

    baslik = tr_normalize(ilan.baslik)
    if any(re.search(rf"\b{re.escape(tr_normalize(k))}", baslik) for k in profil.hedef_kadrolar):
        puan += 20
    if not s.eksik_belgeler:
        puan += 15 if ilan.gerekli_belgeler_ozel else 10
    if ilan.mulakatsiz:
        puan += 10
    if s.puan_farki is not None:
        puan += min(10.0, s.puan_farki)
    taze = ilan.yayin_tarihi is not None and 0 <= (bugun - ilan.yayin_tarihi).days <= 1
    if taze or (s.kalan_gun is not None and s.kalan_gun <= 3):
        puan += 10
    return min(100, round(puan))
