from __future__ import annotations

import io
import logging
import time

from pypdf import PdfReader

log = logging.getLogger(__name__)


def pdf_metni(
    veri: bytes, max_bayt: int = 5 * 1024 * 1024, max_sayfa: int = 20, max_sure: float = 20.0
) -> tuple[str, str | None]:
    """(metin, hata_kodu) döndürür. Süre sınırı sayfa aralarında denetlenir."""
    if len(veri) > max_bayt:
        return "", "BOYUT_SINIRI"
    parcalar: list[str] = []
    basla = time.monotonic()
    hata = None
    try:
        okuyucu = PdfReader(io.BytesIO(veri))
        for no, sayfa in enumerate(okuyucu.pages):
            if no >= max_sayfa:
                hata = "SAYFA_SINIRI"
                break
            if time.monotonic() - basla > max_sure:
                hata = "SURE_SINIRI"
                break
            parcalar.append(sayfa.extract_text() or "")
    except Exception as exc:  # bozuk PDF taramayı durdurmamalı
        log.warning("PDF okunamadı: %s", exc)
        return "\n".join(parcalar), "PDF_BOZUK"
    metin = "\n".join(parcalar).strip()
    if not metin:
        return "", hata or "METIN_YOK"
    return metin, hata
