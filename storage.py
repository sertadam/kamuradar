from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path

from config import BILDIRIM_GECMISI, DURUM, ILANLAR, TR
from models import Ilan

# Depo herkese açık: eşleşme sonucu, skor ve profil bilgisi buraya asla yazılmaz.
IZLENEN = ("son_basvuru_tarihi", "kontenjan_toplam")


def _simdi(simdi: datetime | None) -> datetime:
    return (simdi or datetime.now(TR)).astimezone(TR)


def oku(yol: Path, varsayilan):
    """Bozuk JSON bilerek hata verir; böylece eski veri sessizce ezilmez."""
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return varsayilan


def yaz(yol: Path, veri) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_suffix(".tmp")
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(gecici, yol)


def ilanlari_kaydet(
    ilanlar: list[Ilan], yol: Path = ILANLAR, simdi: datetime | None = None
) -> dict[str, str]:
    """{ilan_id: 'YENI' | 'GUNCELLENDI'} döndürür."""
    an = _simdi(simdi)
    kayitlar = {k["id"]: k for k in oku(yol, [])}
    degisim: dict[str, str] = {}
    for ilan in ilanlar:
        veri = json.loads(json.dumps(asdict(ilan), default=str))
        eski = kayitlar.get(ilan.id)
        if eski is None:
            veri["tespit_zamani_tr"] = an.isoformat(timespec="seconds")
            veri["durum_etiketi"] = degisim[ilan.id] = "YENI"
            kayitlar[ilan.id] = veri
            continue
        farklar = [
            {"alan": a, "eski": eski[a], "yeni": veri[a], "zaman": an.isoformat(timespec="seconds")}
            for a in IZLENEN
            if eski.get(a) is not None and veri[a] is not None and eski[a] != veri[a]
        ]
        # Geçici ayrıştırma boşlukları eski değerleri silmez.
        eski.update({k: v for k, v in veri.items() if v not in (None, "", [], {})})
        if farklar:
            eski["degisiklik_gecmisi"] = eski.get("degisiklik_gecmisi", []) + farklar
            eski["guncelleme_tarihi"] = an.isoformat(timespec="seconds")
            eski["durum_etiketi"] = degisim[ilan.id] = "GUNCELLENDI"

    for kayit in kayitlar.values():
        son = kayit.get("son_basvuru_tarihi")
        kalan = (date.fromisoformat(son) - an.date()).days if son else None
        kayit["kalan_gun"] = kalan
        kayit["arsivde"] = kalan is not None and kalan < 0
    yaz(yol, sorted(kayitlar.values(), key=lambda k: k["tespit_zamani_tr"], reverse=True))
    return degisim


def sonraki_tarama(simdi: datetime | None = None) -> datetime:
    """'7,37 * * * *' zamanlamasına göre tahmini bir sonraki çalışma."""
    an = _simdi(simdi).replace(second=0, microsecond=0) + timedelta(minutes=1)
    while an.minute not in (7, 37):
        an += timedelta(minutes=1)
    return an


def durum_kaydet(
    kaynak_kodu: str,
    durum: str,
    manuel_kontrol_url: str,
    http_kodu: int | None = None,
    cekilen_adet: int = 0,
    yeni_adet: int = 0,
    hata_ozeti: str = "",
    yol: Path = DURUM,
    simdi: datetime | None = None,
) -> int:
    """Kaynağın art arda hata sayısını döndürür."""
    an = _simdi(simdi)
    veri = oku(yol, {"kaynaklar": {}})
    eski = veri["kaynaklar"].get(kaynak_kodu, {})
    basarili = durum in ("OK", "KISMI")
    hata_sayisi = 0 if basarili else eski.get("art_arda_hata", 0) + 1
    veri["kaynaklar"][kaynak_kodu] = {
        "durum": durum,
        "http_kodu": http_kodu,
        "cekilen_adet": cekilen_adet,
        "yeni_adet": yeni_adet,
        "hata_ozeti": hata_ozeti[:300],
        "son_basarili_tr": an.isoformat(timespec="seconds") if basarili else eski.get("son_basarili_tr"),
        "manuel_kontrol_url": manuel_kontrol_url,
        "art_arda_hata": hata_sayisi,
    }
    veri["son_tarama_tr"] = an.isoformat(timespec="seconds")
    veri["sonraki_tahmini_tr"] = sonraki_tarama(an).isoformat()
    yaz(yol, veri)
    return hata_sayisi


def bildirim_anahtari(ilan_id: str, tip: str, gizli: str) -> str:
    """HMAC sayesinde herkese açık geçmişten eşleşen ilanlar anlaşılamaz."""
    if not gizli:
        raise ValueError("BILDIRIM_ANAHTARI veya NTFY_TOPIC tanımlı olmalı")
    return hmac.new(gizli.encode(), f"{ilan_id}|{tip}".encode(), hashlib.sha256).hexdigest()


def bildirildi_mi(anahtar: str, yol: Path = BILDIRIM_GECMISI) -> bool:
    return anahtar in oku(yol, {})


def bildirim_isaretle(
    anahtar: str, yol: Path = BILDIRIM_GECMISI, simdi: datetime | None = None
) -> None:
    veri = oku(yol, {})
    veri[anahtar] = _simdi(simdi).date().isoformat()
    yaz(yol, veri)
