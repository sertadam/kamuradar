import json
import logging
import re
import xml.etree.ElementTree as ET

import config
from adapters.base import BaseAdapter
from parser_tr import tr_normalize

log = logging.getLogger(__name__)


class OzelKaynak(BaseAdapter):
    def __init__(self, ayar: dict):
        super().__init__()
        self.ad, self.url, self.tip = ayar["ad"], ayar["url"], ayar.get("tip", "html_liste")
        self.kod = "ozel_" + re.sub(r"\W+", "_", tr_normalize(self.ad))
        kelimeler = [re.escape(tr_normalize(k)) for k in ayar.get("anahtar_kelimeler", [])]
        if kelimeler:
            self.desen = "|".join(kelimeler)

    def liste(self, zorla):
        if self.tip != "rss":
            return super().liste(zorla)
        govde, _, _, kod = self.indir(self.url)
        sonuc = []
        for oge in ET.fromstring(govde).iter("item"):
            baslik = (oge.findtext("title") or "").strip()
            adres = (oge.findtext("link") or "").strip()
            ozet = oge.findtext("description") or ""
            if adres.startswith("http") and re.search(self.desen, tr_normalize(f"{baslik} {ozet}")):
                sonuc.append((adres, baslik, ozet))
        return sonuc, kod


def ozel_adaptorler() -> list[OzelKaynak]:
    try:
        ayarlar = json.loads(config.OZEL_KAYNAKLAR.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    sonuc = []
    for ayar in ayarlar:
        if not ayar.get("aktif"):
            continue
        if not ayar.get("ad") or not str(ayar.get("url", "")).startswith("https://"):
            log.warning("Geçersiz özel kaynak atlandı: %s", ayar.get("ad"))
            continue
        sonuc.append(OzelKaynak(ayar))
    return sonuc
