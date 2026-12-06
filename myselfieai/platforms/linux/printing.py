"""Reconnaissance des files DS620 déclarées par CUPS/Gutenprint."""

import re


def is_ds620(info):
    model = info.makeAndModel().strip()
    pattern = r'^(?:(?:DNP|Dai Nippon Printing)[ -]+)?(?:DP[ -]*)?DS620A?(?=$|[\s(/,-])'
    return re.match(pattern, model, re.IGNORECASE) is not None
