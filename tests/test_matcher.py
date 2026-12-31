import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from matcher import TR, eslestir  # noqa: E402
from models import Profil  # noqa: E402
from parser_tr import ayristir, il_bul, kpss_puanlari, metin_coz, tr_normalize  # noqa: E402

SIMDI = datetime(2027, 1, 1, 12, 0, tzinfo=TR)

# Depo herkese açık olduğu için değerler bilerek kurgusaldır.
PROFIL = Profil(
    kpss_yil=2026,
    kpss_turu="P94",
    kpss_puan=70.0,
    oncelikli_iller=["Konya"],
    cevre_iller=["Karaman"],
    hedef_kadrolar=["Şoför", "Büro Personeli"],
    belgeler=["B Sınıfı Ehliyet", "İSG"],
    ikamet_il="Konya",
)


def ilan(metin, baslik="Konya Büro Personeli Alımı"):
    return ayristir("test", "Örnek Kurum", baslik, "https://example.org/1", metin)


@pytest.mark.parametrize(
    "metin,beklenen",
    [
        ("2024 KPSS P94 puanından en az 60 puan.", "YIL_UYUMSUZ"),
        ("2024 veya 2026 KPSS P94 puanından en az 60 puan.", "TAM_UYGUN"),
        ("2026 KPSS P93 puanından en az 60 puan.", "TUR_UYUMSUZ"),
        ("2026 KPSS P3 puanından en az 60 puan.", "TUR_UYUMSUZ"),
        ("2026 KPSS P94 puanından en az 72,60 puan.", "PUAN_YETERSIZ"),
        ("KPSS şartı aranmaz.", "KPSS_SARTSIZ"),
        ("KPSS P94 puanı ile alım yapılacaktır.", "KONTROL_ET"),
    ],
)
def test_siniflar(metin, beklenen):
    assert eslestir(ilan(metin), PROFIL, SIMDI).sinif == beklenen


def test_coklu_baraj_karismaz():
    metin = (
        "2026 KPSS sonuçları geçerlidir. Ön lisans için KPSSP93 puanından en az 65, "
        "ortaöğretim için KPSSP94 puanından en az 60, lisans için KPSSP3 puanından en az 75 puan."
    )
    assert kpss_puanlari(metin) == {"P93": 65.0, "P94": 60.0, "P3": 75.0}
    assert eslestir(ilan(metin), PROFIL, SIMDI).puan_farki == 10.0


def test_ortak_baraj_listesi():
    metin = "2026 KPSS P3, P93 veya P94 puan türlerinden en az 60 puan."
    assert kpss_puanlari(metin) == {"P3": 60.0, "P93": 60.0, "P94": 60.0}


def test_eksik_belge():
    s = eslestir(
        ilan("2026 KPSS P94 en az 60 puan. B sınıfı ehliyet ve SRC belgesi gerekir."),
        PROFIL,
        SIMDI,
    )
    assert s.sinif == "UYGUN_EK_BELGE_GEREKLI"
    assert s.eksik_belgeler == ["SRC"]


def test_windows_1254_ve_turkce_normalizasyon():
    metin = "İşçi alımı: Çorum, Iğdır, şoför"
    assert metin_coz(metin.encode("cp1254")) == metin
    assert metin_coz(metin.encode("utf-8")) == metin
    assert tr_normalize("İTFAİYE ERİ ısparta") == "itfaiye eri isparta"
    assert il_bul("SİNOP ve IĞDIR") == ["Sinop", "Iğdır"]


def test_ozel_kontenjan():
    i = ilan("KPSS şartı aranmaz.", baslik="Engelli İşçi Alımı")
    assert eslestir(i, PROFIL, SIMDI).sinif == "OZEL_KONTENJAN"


def test_ikamet_sarti():
    i = ilan(
        "KPSS şartı aranmaz. Kayseri ilinde ikamet etmek zorunludur.",
        baslik="Kayseri Hizmetli Alımı",
    )
    s = eslestir(i, PROFIL, SIMDI)
    assert s.sinif == "KONTROL_ET"
    assert s.notlar


@pytest.mark.parametrize("utc_saat,sinif", [(20, "KPSS_SARTSIZ"), (21, "SURESI_DOLDU")])
def test_son_gun_turkiye_saatine_gore(utc_saat, sinif):
    i = ilan("KPSS şartı aranmaz. Son başvuru tarihi 05.01.2027.")
    simdi = datetime(2027, 1, 5, utc_saat, 30, tzinfo=timezone.utc)
    assert eslestir(i, PROFIL, simdi).sinif == sinif
