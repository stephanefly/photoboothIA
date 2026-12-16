"""Vérification du numéro de version des distributions publiques."""

import re
import sys

from . import __version__


TAG_PREFIX = "booth-v"


def is_stable_version(version):
    return re.fullmatch(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", version) is not None


if __name__ == "__main__":
    if not is_stable_version(__version__):
        sys.exit(f"Version {__version__!r} invalide. Utiliser X.X.X, sans suffixe.")
    if len(sys.argv) > 1 and sys.argv[1] != TAG_PREFIX + __version__:
        sys.exit(f"Le tag de publication doit être {TAG_PREFIX}{__version__}.")
    print(__version__)
