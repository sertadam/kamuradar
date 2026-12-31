from adapters.base import BaseAdapter


class Osym(BaseAdapter):
    kod = "osym"
    ad = "ÖSYM"
    url = "https://www.osym.gov.tr/"
    desen = r"kpss.*(?:tercih|yerlestirme|kilavuz)|(?:tercih|yerlestirme).*kpss"
