"""Sélection de la plateforme sans charger ses dépendances natives."""

import sys


def is_linux():
    return sys.platform.startswith('linux')


class CanonDisconnected(RuntimeError):
    """La session caméra peut être rouverte après le retour du boîtier."""
