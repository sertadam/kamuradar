import re

from adapters.base import BaseAdapter
from parser_tr import metin_coz, tr_normalize


class ResmiGazete(BaseAdapter):
    kod = "resmigazete"
    ad = "Resmî Gazete"
    url = "https://www.resmigazete.gov.tr/"

    def baglantilar(self, html, taban):
        sonuc = []
        for adres, yazi in self.linkler(html, taban, r"cesitli ilan", en_az=8):
            govde, _, son, _ = self.indir(adres)
            sayfa = metin_coz(govde)
            alt = self.linkler(sayfa, son, self.desen)
            if alt:
                sonuc += alt
            elif re.search(self.desen, tr_normalize(sayfa)):
                sonuc.append((adres, yazi))
        return sonuc
