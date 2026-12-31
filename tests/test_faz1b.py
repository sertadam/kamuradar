import json
import sys
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import storage  # noqa: E402
from config import TR, belge_adlari, profil_yukle  # noqa: E402
from parser_detay import detaylandir  # noqa: E402
from parser_tr import ayristir  # noqa: E402
from pdf_okuyucu import pdf_metni  # noqa: E402

SIMDI = datetime(2027, 1, 1, 12, 0, tzinfo=TR)
METIN = (
    "2026 KPSS P94 puanından en az 60 puan.\n"
    "3 adet Zabıta Memuru, lise mezunu.\n"
    "Başvurular e-Devlet üzerinden 05.01.2027 tarihine kadar yapılacaktır."
)


def ornek():
    ilan = ayristir(
        "test", "Selçuklu Belediyesi", "Konya Zabıta Alımı", "https://example.org/2", METIN
    )
    return detaylandir(ilan, METIN)


def test_ayrintili_alanlar():
    i = ornek()
    assert i.ilceler == ["Selçuklu"]
    assert i.kontenjan_toplam == 3
    assert i.kadro_listesi[0]["unvan"] == "Zabıta Memuru"
    assert i.kadro_listesi[0]["taban_puan"] == 60.0
    assert i.ogrenim_duzeyleri == ["Ortaöğretim"]
    assert i.basvuru_kanali == "e-Devlet / Kariyer Kapısı"
    assert i.ayristirma_guveni == "YUKSEK"


def test_yeni_ve_guncellendi(tmp_path):
    yol = tmp_path / "ilanlar.json"
    i = ornek()
    assert storage.ilanlari_kaydet([i], yol, SIMDI) == {i.id: "YENI"}
    assert storage.ilanlari_kaydet([i], yol, SIMDI) == {}
    uzatilan = replace(i, son_basvuru_tarihi=date(2027, 1, 9))
    assert storage.ilanlari_kaydet([uzatilan], yol, SIMDI) == {i.id: "GUNCELLENDI"}
    kayit = json.loads(yol.read_text(encoding="utf-8"))[0]
    assert len(kayit["degisiklik_gecmisi"]) == 1
    assert kayit["kalan_gun"] == 8


def test_durum_ve_bildirim(tmp_path):
    durum = tmp_path / "durum.json"
    for beklenen in (1, 2):
        sayi = storage.durum_kaydet(
            "test", "BAGLANTI_HATASI", "https://example.org", yol=durum, simdi=SIMDI
        )
        assert sayi == beklenen
    assert storage.sonraki_tarama(SIMDI).minute == 7
    gecmis = tmp_path / "gecmis.json"
    anahtar = storage.bildirim_anahtari("abc", "yeni", "gizli")
    assert not storage.bildirildi_mi(anahtar, gecmis)
    storage.bildirim_isaretle(anahtar, gecmis, SIMDI)
    assert storage.bildirildi_mi(anahtar, gecmis)


def test_pdf_hatalari():
    assert pdf_metni(b"bozuk") == ("", "PDF_BOZUK")
    assert pdf_metni(b"x" * 10, max_bayt=5) == ("", "BOYUT_SINIRI")


def test_profil():
    assert "İSG" in belge_adlari(["İSG (İş Sağlığı ve Güvenliği) Sertifikası"])
    env = {"KPSS_YIL": "2026", "KPSS_TURU": "p94", "KPSS_PUAN": "70,5"}
    assert profil_yukle(env).kpss_puan == 70.5
    with pytest.raises(ValueError):
        profil_yukle({})
