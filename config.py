from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path
from zoneinfo import ZoneInfo

from models import Profil
from parser_tr import BELGE_DESENLERI, tr_normalize

TR = ZoneInfo("Europe/Istanbul")
VERI = Path(__file__).resolve().parent / "data"
ILANLAR = VERI / "ilanlar.json"
DURUM = VERI / "durum.json"
BILDIRIM_GECMISI = VERI / "bildirim_gecmisi.json"
OZEL_KAYNAKLAR = VERI / "ozel_kaynaklar.json"

USER_AGENT = "Mozilla/5.0 (compatible; KamuRadarTR/1.0; kisisel ilan takibi)"
ZAMAN_ASIMI = 25.0
DENEME_SAYISI = 3
BEKLEME_TABANI = 1.5
ISTEK_ARASI = 1.0
SESSIZ_BASLANGIC = "00:00"
SESSIZ_BITIS = "07:30"


def playwright_acik() -> bool:
    return os.getenv("USE_PLAYWRIGHT", "").lower() == "true"


def bildirim_gizli_anahtari() -> str:
    return os.getenv("BILDIRIM_ANAHTARI") or os.getenv("NTFY_TOPIC") or ""


def belge_adlari(belgeler: list[str]) -> list[str]:
    """Serbest yazılmış belge adlarını ayrıştırıcının kullandığı adlara da eşler."""
    sonuc = set(belgeler)
    for belge in belgeler:
        duz = tr_normalize(belge)
        sonuc.update(ad for ad, desen in BELGE_DESENLERI.items() if re.search(desen, duz))
    return sorted(sonuc)


def profil_yukle(env: Mapping[str, str] | None = None) -> Profil:
    env = os.environ if env is None else env

    def liste(ad: str) -> list[str]:
        return [p.strip() for p in env.get(ad, "").split(",") if p.strip()]

    eksik = [a for a in ("KPSS_YIL", "KPSS_TURU", "KPSS_PUAN") if not env.get(a)]
    if eksik:
        raise ValueError(f"Eksik GitHub Secret: {', '.join(eksik)}")
    # Puanda ondalık virgül de kabul edilir.
    return Profil(
        kpss_yil=int(env["KPSS_YIL"]),
        kpss_turu=env["KPSS_TURU"].strip().upper(),
        kpss_puan=float(env["KPSS_PUAN"].replace(",", ".")),
        oncelikli_iller=liste("ONCELIKLI_ILLER"),
        cevre_iller=liste("CEVRE_ILLER"),
        hedef_kadrolar=liste("HEDEF_KADROLAR"),
        belgeler=belge_adlari(liste("SAHIP_OLUNAN_BELGELER")),
        ikamet_il=env.get("IKAMET_IL", "").strip(),
        acik_ozel_kontenjanlar=liste("ACIK_OZEL_KONTENJANLAR"),
    )
