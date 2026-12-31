from __future__ import annotations

import html
import logging
import os
from datetime import datetime

import httpx

import config
import storage
from matcher import eslestir
from models import Ilan, Profil
from parser_tr import tr_normalize

log = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)  # adresler loga düşmesin
UYGUN = {"TAM_UYGUN", "UYGUN_EK_BELGE_GEREKLI", "KPSS_SARTSIZ"}
Kayit = tuple[str, str]  # (metin, adres)


def parcala(bloklar: list[str], sinir: int) -> list[str]:
    parcalar: list[str] = []
    for blok in bloklar:
        if parcalar and len(parcalar[-1]) + len(blok) + 2 <= sinir:
            parcalar[-1] += f"\n\n{blok}"
        else:
            parcalar.append(blok[:sinir])
    return parcalar


def _post(url: str, veri: dict) -> httpx.Response | None:
    try:
        return httpx.post(url, json=veri, timeout=config.ZAMAN_ASIMI)
    except httpx.HTTPError as exc:
        log.warning("Bildirim bağlantı hatası: %s", type(exc).__name__)
        return None


def _ntfy(konu: str, baslik: str, kayitlar: list[Kayit], oncelik: int) -> bool:
    # JSON yayını: Türkçe başlık HTTP header'ına girmediği için kodlama hatası olmaz.
    bloklar = [f"{m}\n{u}" if u else m for m, u in kayitlar]
    for parca in parcala(bloklar, 1800):
        veri = {"topic": konu, "title": baslik, "message": parca, "priority": oncelik}
        if len(kayitlar) == 1 and kayitlar[0][1]:
            veri["click"] = kayitlar[0][1]
        yanit = _post("https://ntfy.sh/", veri)
        if yanit is None or not yanit.is_success:
            log.warning("ntfy başarısız: %s", yanit.status_code if yanit else "bağlantı")
            return False
    return True


def _telegram(token: str, sohbet: str, baslik: str, kayitlar: list[Kayit]) -> bool:
    bloklar = [f"<b>{html.escape(baslik)}</b>"]
    for metin, adres in kayitlar:
        blok = html.escape(metin[:700])
        if adres:
            blok += f'\n<a href="{html.escape(adres)}">İlanı aç</a>'
        bloklar.append(blok)
    for parca in parcala(bloklar, 4096):
        yanit = _post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            {"chat_id": sohbet, "text": parca, "parse_mode": "HTML"},
        )
        try:
            cevap = yanit.json() if yanit is not None else {}
        except ValueError:
            cevap = {}
        log.info("Telegram ok=%s %s", cevap.get("ok", False), cevap.get("description", ""))
        if not cevap.get("ok"):
            return False
    return True


def gonder(baslik: str, kayitlar: list[Kayit], oncelik: int = 3) -> dict[str, bool]:
    sonuc = {}
    if konu := os.getenv("NTFY_TOPIC"):
        sonuc["ntfy"] = _ntfy(konu, baslik, kayitlar, oncelik)
    token, sohbet = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if token and sohbet:
        sonuc["telegram"] = _telegram(token, sohbet, baslik, kayitlar)
    return sonuc


def _yerel(ilan: Ilan, profil: Profil) -> bool:
    return bool(
        {tr_normalize(i) for i in ilan.iller} & {tr_normalize(i) for i in profil.oncelikli_iller}
    )


def akilli_bildir(ilanlar: list[Ilan], profil: Profil, gizli: str, an: datetime) -> None:
    saat = an.strftime("%H:%M")
    sessiz = config.SESSIZ_BASLANGIC <= saat < config.SESSIZ_BITIS
    cevre = {tr_normalize(i) for i in profil.cevre_iller}
    adaylar = []  # (skor, öncelik, anahtarlar, kayıt)
    for ilan in ilanlar:
        s = eslestir(ilan, profil, an)
        yerel = _yerel(ilan, profil)
        yakin = yerel or bool(cevre & {tr_normalize(i) for i in ilan.iller})
        if s.sinif not in UYGUN and not (s.sinif == "KONTROL_ET" and yakin):
            continue
        tipler = {"yeni": "YENİ"}
        if ilan.durum_etiketi == "GUNCELLENDI":
            tipler[f"guncel:{ilan.son_basvuru_tarihi}:{ilan.kontenjan_toplam}"] = "GÜNCELLENDİ"
        if s.kalan_gun in (0, 1, 3) and (s.sinif == "TAM_UYGUN" or yerel):
            etiket = "SON GÜN" if s.kalan_gun == 0 else f"{s.kalan_gun} GÜN KALDI"
            tipler[f"hatirlatma:{s.kalan_gun}:{ilan.son_basvuru_tarihi}"] = etiket
        yeni = []
        for tip, etiket in tipler.items():
            anahtar = storage.bildirim_anahtari(ilan.id, tip, gizli)
            if not storage.bildirildi_mi(anahtar):
                yeni.append((anahtar, etiket))
        if not yeni or (sessiz and s.kalan_gun != 0):
            continue
        oncelik = 3
        if yerel and s.sinif == "TAM_UYGUN":
            oncelik = 5 if s.kalan_gun is not None and s.kalan_gun <= 1 else 4
        metin = f"[{yeni[-1][1]}] {ilan.baslik[:300]}\n{s.sinif} · skor {s.skor}"
        if s.eksik_belgeler:
            metin += f"\nEksik: {', '.join(s.eksik_belgeler)}"
        if ilan.son_basvuru_tarihi:
            metin += f"\nSon başvuru: {ilan.son_basvuru_tarihi:%d.%m.%Y}"
        adaylar.append((s.skor, oncelik, [a for a, _ in yeni], (metin, ilan.ilan_url)))

    adaylar.sort(key=lambda a: a[0], reverse=True)
    sabah = config.SESSIZ_BITIS <= saat < "08:15"
    baslik = "KamuRadar Sabah Özeti" if sabah else "KamuRadar"
    # 4'ten fazlaysa (veya sabah) tek toplu mesaj.
    gruplar = [adaylar] if len(adaylar) > 4 or (sabah and adaylar) else [[a] for a in adaylar]
    for grup in gruplar:
        sonuc = gonder(
            f"{baslik}: {len(grup)} ilan", [a[3] for a in grup], max(a[1] for a in grup)
        )
        if any(sonuc.values()):
            for aday in grup:
                for anahtar in aday[2]:
                    storage.bildirim_isaretle(anahtar, simdi=an)


def saglik_alarmi(gizli: str, an: datetime) -> None:
    kayitlar, anahtarlar = [], []
    for kod, k in storage.oku(config.DURUM, {"kaynaklar": {}})["kaynaklar"].items():
        if k["art_arda_hata"] < 3:
            continue
        anahtar = storage.bildirim_anahtari(kod, f"saglik:{k['son_basarili_tr']}", gizli)
        if not storage.bildirildi_mi(anahtar):
            kayitlar.append((f"{kod}: {k['durum']} {k['hata_ozeti']}", k["manuel_kontrol_url"]))
            anahtarlar.append(anahtar)
    if kayitlar and any(gonder("KamuRadar kaynak uyarısı", kayitlar).values()):
        for anahtar in anahtarlar:
            storage.bildirim_isaretle(anahtar, simdi=an)


def ozet_gonder(ilanlar: list[Ilan], profil: Profil, an: datetime) -> bool:
    kaynaklar = storage.oku(config.DURUM, {"kaynaklar": {}})["kaynaklar"]
    hatali = [k for k, v in kaynaklar.items() if v["durum"] != "OK"]
    bugun = [i for i in ilanlar if i.tespit_zamani_tr.startswith(an.date().isoformat())]
    uygun = sum(eslestir(i, profil, an).sinif in UYGUN for i in ilanlar)
    metin = (
        f"Kaynak: {len(kaynaklar)}\nBugün tespit edilen: {len(bugun)}\n"
        f"Açık uygun ilan: {uygun}\nSorunlu kaynak: {', '.join(hatali) or 'yok'}"
    )
    return any(gonder("KamuRadar Özet", [(metin, "")]).values())
