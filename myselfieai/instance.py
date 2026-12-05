"""Verrou système commun, sans charger Qt dans le programme de mise à jour."""
import sys

from .config import data_dir


class AppLock:
    def __init__(self):
        folder = data_dir()
        folder.mkdir(parents=True, exist_ok=True)
        self.handle = (folder / "myselfieai.lock").open("a+b")
        try:
            self.handle.seek(0, 2)
            if self.handle.tell() == 0:
                self.handle.write(b"0")
                self.handle.flush()
            self.handle.seek(0)
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            raise RuntimeError("MySelfieAI est déjà ouvert, ou une mise à jour est en cours. Fermer l’application avant de continuer.") from None

    def unlock(self):
        if self.handle.closed:
            return
        try:
            self.handle.seek(0)
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        finally:
            self.handle.close()


def acquire_app_lock():
    return AppLock()  # Garder cette référence vivante pendant toute l'opération.
