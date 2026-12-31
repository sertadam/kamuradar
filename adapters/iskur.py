from adapters.base import BaseAdapter


class Iskur(BaseAdapter):
    # Arama formu gönderimi ve il filtresi doğrulanmadı; il sitede elle seçilmeli.
    kod = "iskur"
    ad = "İŞKUR"
    url = "https://esube.iskur.gov.tr/istihdam/AcikisilanAra.aspx"
    js_gerekli = True
