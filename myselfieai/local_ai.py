"""Pont vers le moteur AMD isolé : aucune dépendance torch dans le logiciel."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .images import open_photo


def project_root():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parents[1]


def local_paths():
    root = project_root()
    python = root / ".venv-local" / "Scripts" / "python.exe"
    worker = root / "local_manga" / "worker.py"
    return root, python, worker


def local_ready():
    root, python, worker = local_paths()
    return (python.is_file() and worker.is_file()
            and (root / "local_manga" / "modele" / "installation_complete.txt").is_file())


class LocalMangaProvider:
    def transform(self, photo, prompt):
        root, python, worker = local_paths()
        if not local_ready():
            raise RuntimeError("Moteur local absent. Fermer le logiciel et lancer windows/Installer_IA_locale.cmd dans son dossier.")
        # Le dossier temporaire est privé à cette transformation, puis supprimé.
        with tempfile.TemporaryDirectory(prefix="myselfieai_local_") as folder:
            folder = Path(folder)
            source, output = folder / "source.png", folder / "manga.png"
            response = folder / "response.json"
            photo.save(source, format="PNG")
            payload = folder / "request.json"
            payload.write_text(json.dumps({"source": str(source), "output": str(output),
                                           "response": str(response), "prompt": prompt},
                                          ensure_ascii=False), encoding="utf-8")
            environment = os.environ.copy()
            environment.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                               HF_HUB_DISABLE_TELEMETRY="1", PYTHONUTF8="1")
            # Aucune commande shell, aucun réessai, aucun repli vers une API.
            try:
                process = subprocess.run(
                    [str(python), str(worker), "--request", str(payload)],
                    cwd=str(root), env=environment, capture_output=True,
                    encoding="utf-8", errors="replace", timeout=1800,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except subprocess.TimeoutExpired:
                raise RuntimeError("Calcul local interrompu après 30 minutes. Original conservé ; aucun réessai automatique.") from None
            except OSError:
                raise RuntimeError("Impossible de démarrer le moteur local. Relancer windows/Installer_IA_locale.cmd.") from None
            try:
                result = json.loads(response.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise RuntimeError("Le moteur local s’est arrêté sans résultat. Vérifier le pilote AMD et relancer windows/Installer_IA_locale.cmd.") from None
            if process.returncode or not result.get("ok"):
                raise RuntimeError("Transformation locale interrompue : " + str(result.get("error", "Erreur inconnue.")))
            try:
                image = open_photo(output)
                if image.size != photo.size:
                    raise ValueError("Dimensions incohérentes")
                return image
            except Exception:
                raise RuntimeError("Le moteur local a renvoyé une image invalide. Original conservé.") from None
