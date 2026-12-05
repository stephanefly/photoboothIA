"""Mise à jour explicite depuis le dépôt GitHub, sans compilation."""
from pathlib import Path
import shutil
import subprocess
import sys

from .instance import acquire_app_lock


REPOSITORY = "https://github.com/stephanefly/photoboothIA.git"
BRANCH = "main"


def git(root, *arguments):
    executable = shutil.which("git")
    if not executable:
        raise RuntimeError("Git pour Windows est nécessaire : https://git-scm.com/downloads/win")
    result = subprocess.run([executable, "-C", str(root), *arguments],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        # Les messages Git peuvent contenir une URL distante avec un secret.
        raise RuntimeError("Commande Git échouée. Vérifier la connexion GitHub, les droits sur le dépôt et l’accès réseau. Aucune modification locale n’est supprimée.")
    return result.stdout.strip()


def update_checkout(root, expected_origin=REPOSITORY):
    root = Path(root).resolve()
    if not (root / ".git").exists():
        raise RuntimeError("Cette copie vient d’un ZIP. Utiliser d’abord windows/Installer_depuis_GitHub.cmd.")
    origin = git(root, "remote", "get-url", "origin")
    allowed = {expected_origin}
    if expected_origin == REPOSITORY:
        allowed.add("git@github.com:stephanefly/photoboothIA.git")
    if origin not in allowed:
        raise RuntimeError("Le dépôt distant n’est pas celui de MySelfieAI. Mise à jour arrêtée.")
    if git(root, "branch", "--show-current") != BRANCH:
        raise RuntimeError("La copie doit être sur la branche main. Aucun changement de branche automatique.")
    if git(root, "status", "--porcelain", "--untracked-files=normal"):
        raise RuntimeError("Des fichiers de code ont été modifiés localement. Les conserver dans Git avant de mettre à jour ; rien n’a été écrasé.")
    before = git(root, "rev-parse", "HEAD")
    git(root, "pull", "--ff-only", "--no-rebase", "--no-recurse-submodules", "origin", BRANCH)
    after = git(root, "rev-parse", "HEAD")
    return before, after


def main():
    root = Path(__file__).resolve().parents[1]
    lock = None
    try:
        lock = acquire_app_lock()
        print("Vérification et mise à jour de MySelfieAI…", flush=True)
        before, after = update_checkout(root)
        print("Code déjà à jour." if before == after else "Nouvelle version récupérée : " + after[:10], flush=True)
        result = subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(root / "requirements.txt")], cwd=root)
        if result.returncode:
            print("Le code est à jour, mais les dépendances n’ont pas pu être installées. Relancer la mise à jour avant d’ouvrir l’application.")
            return 1
        print("Mise à jour terminée. Relancer MySelfieAI depuis le bureau.")
        return 0
    except RuntimeError as exc:
        print("Mise à jour interrompue : " + str(exc))
        return 1
    finally:
        if lock is not None:
            lock.unlock()


if __name__ == "__main__":
    sys.exit(main())
