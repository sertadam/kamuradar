from adapters.base import BaseAdapter, Rapor
from adapters.ilangov import IlanGov
from adapters.iskur import Iskur
from adapters.kamuilan import KamuIlan
from adapters.kariyerkapisi import KariyerKapisi
from adapters.osym import Osym
from adapters.ozel_kaynaklar import ozel_adaptorler
from adapters.resmigazete import ResmiGazete
from adapters.yerelyonetimler import YerelYonetimler

RESMI = (KamuIlan, KariyerKapisi, Iskur, IlanGov, ResmiGazete, YerelYonetimler, Osym)


def tum_adaptorler() -> list[BaseAdapter]:
    return [sinif() for sinif in RESMI] + ozel_adaptorler()


__all__ = ["BaseAdapter", "Rapor", "tum_adaptorler"]
