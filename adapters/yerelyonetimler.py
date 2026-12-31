from adapters.base import BaseAdapter
from parser_tr import metin_coz


class YerelYonetimler(BaseAdapter):
    kod = "yerelyonetimler"
    ad = "Yerel Yönetimler GM"
    url = "https://yerelyonetimler.csb.gov.tr/"

    def baglantilar(self, html, taban):
        sonuc = self.linkler(html, taban, self.desen)
        for adres, _ in self.linkler(html, taban, r"duyuru", en_az=5)[:2]:
            govde, _, son, _ = self.indir(adres)
            sonuc += self.linkler(metin_coz(govde), son, self.desen)
        return list(dict(sonuc).items())
