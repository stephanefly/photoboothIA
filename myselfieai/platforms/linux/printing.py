"""Reconnaissance des files DS620 déclarées par CUPS/Gutenprint."""

import re


def is_ds620(info):
    model = info.makeAndModel().strip()
    return re.match(r'^(?:DNP[ -]+)?(?:DP[ -]*)?DS620A?(?=$|[\s(/,-])', model, re.IGNORECASE) is not None
