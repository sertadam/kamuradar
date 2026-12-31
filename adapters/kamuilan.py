from adapters.base import BaseAdapter


class KamuIlan(BaseAdapter):
    # Site bot koruması uygulayabilir; engel aşılmaz, durum raporlanır.
    kod = "kamuilan"
    ad = "Kamu İlan"
    url = "https://kamuilan.sbb.gov.tr/"
