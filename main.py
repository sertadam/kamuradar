from __future__ import annotations

import argparse
import logging
import os
import sys
from dataclasses import fields
from datetime import date, datetime

import config
import notifier
import storage
from adapters import tum_adaptorler
from models import Ilan

log = logging.getLogger("kamuradar")


def aktif_ilanlar() -> list[Ilan]:
    ilanlar = []
    for kayit in storage.oku(config.ILANLAR, []):
        if kayit.get("arsivde"):
            continue
        veri = {f.name: kayit[f.name] for f in fields(Ilan) if f.name in kayit}
        for alan in ("yayin_tarihi", "son_basvuru_tarihi"):
            if veri.get(alan):
                veri[alan] = date.fromisoformat(veri[alan])
        ilanlar.append(Ilan(**veri))
    return ilanlar


def tara(zorla: bool = False, yalniz_saglik: bool = False) -> None:
    for adaptor in tum_adaptorler():
        if yalniz_saglik:
            adaptor.azami = 0
        rapor = adaptor.tara(zorla)
        bilinen = {k["id"] for k in storage.oku(config.ILANLAR, [])}
        degisim = storage.ilanlari_kaydet(
            [i for i in rapor.ilanlar if i.id not in rapor.eksik_idler or i.id not in bilinen]
        )
        storage.durum_kaydet(
            rapor.kod,
            rapor.durum,
            rapor.manuel_url,
            http_kodu=rapor.http_kodu,
            cekilen_adet=len(rapor.ilanlar),
            yeni_adet=sum(v == "YENI" for v in degisim.values()),
            hata_ozeti=rapor.hata,
        )
        log.info("%s: %s (%d)", rapor.kod, rapor.durum, len(rapor.ilanlar))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mod",
        default="normal_tara",
        choices=["normal_tara", "test_bildirim", "ozet_gonder", "saglik_kontrolu", "playwright_ile_zorla"],
    )
    mod = parser.parse_args().mod
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    an = datetime.now(config.TR)

    if mod == "test_bildirim":
        sonuc = notifier.gonder("KamuRadar testi: Şğİı", [(f"Test {an:%d.%m.%Y %H:%M}", "")])
        log.info("Kanal sonuçları: %s", sonuc or "tanımlı kanal yok")
        return 0 if sonuc and all(sonuc.values()) else 1

    if mod != "ozet_gonder":
        tara(mod == "playwright_ile_zorla", mod == "saglik_kontrolu")

    gizli = config.bildirim_gizli_anahtari() or os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not gizli:
        log.warning("Bildirim kanalı tanımlı değil; yalnızca tarama yapıldı")
        return 0
    notifier.saglik_alarmi(gizli, an)
    if mod == "saglik_kontrolu":
        return 0
    try:
        profil = config.profil_yukle()
    except ValueError as exc:
        log.error("Profil yüklenemedi, Secrets değerlerini kontrol edin (%s)", type(exc).__name__)
        return 1
    ilanlar = aktif_ilanlar()
    if mod == "ozet_gonder":
        return 0 if notifier.ozet_gonder(ilanlar, profil, an) else 1
    notifier.akilli_bildir(ilanlar, profil, gizli, an)

    if os.getenv("GUNLUK_OZET") == "true":
        saat = an.strftime("%H:%M")
        dilim = "aksam" if saat >= "21:00" else "sabah" if "09:00" <= saat < "12:00" else None
        if dilim:
            anahtar = storage.bildirim_anahtari(an.date().isoformat(), f"ozet:{dilim}", gizli)
            if not storage.bildirildi_mi(anahtar) and notifier.ozet_gonder(ilanlar, profil, an):
                storage.bildirim_isaretle(anahtar, simdi=an)
    return 0


if __name__ == "__main__":
    sys.exit(main())
