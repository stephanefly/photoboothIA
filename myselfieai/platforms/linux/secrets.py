"""Le coffre Secret Service de la session Linux."""


def backend():
    from keyring.backends.SecretService import Keyring
    return Keyring()


def get_password(service, provider):
    return backend().get_password(service, provider)


def set_password(service, provider, value):
    try:
        backend().set_password(service, provider, value)
    except Exception as error:
        raise RuntimeError('Coffre Secret Service indisponible. Ouvrir une session avec le trousseau déverrouillé.') from error
