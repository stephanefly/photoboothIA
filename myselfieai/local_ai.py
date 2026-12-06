"""Pont vers le moteur AMD isolé : aucune dépendance torch dans le logiciel."""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

from .images import open_photo
from . import __version__
from . import platforms


class LocalMangaError(RuntimeError):
    def __init__(self, message, details):
        super().__init__(message)
        self.details = details


def local_error(message, stage, result=None, returncode=None, sensitive=()):
    """Diagnostic borné ; ne jamais reprendre stdout, les photos ou le prompt."""
    result = result if isinstance(result, dict) else {}

    def clean(value, limit=500):
        text = str(value)
        for secret in sorted((str(s) for s in sensitive if s), key=len, reverse=True):
            text = text.replace(secret, '[masqué]')
        text = re.sub(r'sk-[a-zA-Z0-9_-]+', '[clé masquée]', text)
        return ' '.join(text.split())[:limit]

    stages = {'installation': 'installation', 'start': 'démarrage du moteur',
              'load': 'chargement du modèle', 'prepare': 'préparation de la photo',
              'encode': 'encodage du prompt', 'generate': 'génération',
              'save': 'enregistrement du résultat', 'response': 'lecture du résultat',
              'timeout': 'délai de calcul dépassé'}
    phase = stages.get(result.get('stage') if isinstance(result.get('stage'), str) else '', stages.get(stage, stage))
    technical = clean(result.get('error', 'non communiqué'))
    kind = clean(result.get('error_type', 'non communiqué'), 80)
    advice = 'Vérifier le moteur local et le pilote AMD. Conserver ce diagnostic pour identifier le problème.'
    if 'version_counter' in technical and 'inference tensor' in technical:
        advice = ('Incompatibilité connue entre DirectML et inference_mode. Mettre à jour le logiciel '
                  'pour utiliser no_grad, puis refaire un essai manuel.')
    elif stage == 'installation':
        advice = 'Fermer le logiciel, puis lancer windows/Installer_IA_locale.cmd.'
    lines = [message, '', 'Fournisseur : Local — DirectML', f'Application : {__version__}',
             f'Étape : {phase}', f'Type : {kind}', f'Erreur technique : {technical}',
             f'Code de sortie : {returncode if isinstance(returncode, int) else "non communiqué"}']
    runtime = result.get('runtime')
    if isinstance(runtime, dict):
        for name in ('Python', 'GPU', 'Modèle', 'Révision', 'torch', 'torch-directml', 'diffusers', 'transformers'):
            if isinstance(runtime.get(name), str):
                lines.append(f'{name} : {clean(runtime[name], 120)}')
    frames = result.get('frames')
    if isinstance(frames, list):
        for frame in frames[-8:]:
            if not isinstance(frame, dict):
                continue
            filename, function, line = frame.get('file'), frame.get('function'), frame.get('line')
            if (isinstance(filename, str) and re.fullmatch(r'[a-zA-Z0-9_.-]{1,100}', filename)
                    and isinstance(function, str) and re.fullmatch(r'[a-zA-Z0-9_<>]{1,100}', function)
                    and type(line) is int and 0 < line < 1000000):
                lines.append(f'  {filename}:{line} — {function}')
    lines.extend(['', advice, '', 'Aucun réessai ni repli API automatique. Original conservé.'])
    return LocalMangaError(message, '\n'.join(lines))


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
    if platforms.is_linux():
        return False
    root, python, worker = local_paths()
    return (python.is_file() and worker.is_file()
            and (root / "local_manga" / "modele" / "installation_complete.txt").is_file())


class LocalMangaProvider:
    def __init__(self, *, resolution=512, steps=20):
        self.resolution = resolution
        self.steps = steps

    def transform(self, photo, prompt):
        try:
            return self._transform(photo, prompt)
        except LocalMangaError:
            raise
        except Exception as error:
            # Un incident disque/préparation garde lui aussi un bouton Détails.
            raise local_error("Transformation locale interrompue. Voir Détails.", 'prepare',
                              {'error_type': type(error).__name__}) from None

    def _transform(self, photo, prompt):
        if platforms.is_linux():
            raise local_error('IA locale indisponible sur Linux. Choisir OpenAI.', 'installation')
        root, python, worker = local_paths()
        if not local_ready():
            raise local_error("Moteur local absent. Lancer windows/Installer_IA_locale.cmd.", 'installation')
        # Le dossier temporaire est privé à cette transformation, puis supprimé.
        with tempfile.TemporaryDirectory(prefix="myselfieai_local_") as folder:
            folder = Path(folder)
            source, output = folder / "source.png", folder / "manga.png"
            response = folder / "response.json"
            working_photo = photo.copy()
            working_photo.thumbnail((self.resolution, self.resolution), Image.Resampling.LANCZOS)
            working_photo.save(source, format="PNG")
            payload = folder / "request.json"
            payload.write_text(json.dumps({"source": str(source), "output": str(output),
                                           "response": str(response), "prompt": prompt,
                                           "resolution": self.resolution, "steps": self.steps},
                                          ensure_ascii=False), encoding="utf-8")
            environment = os.environ.copy()
            environment.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                               HF_HUB_DISABLE_TELEMETRY="1", PYTHONUTF8="1")
            sensitive = (prompt, str(folder), str(root), str(python), str(worker))
            # Aucune commande shell, aucun réessai, aucun repli vers une API.
            try:
                process = subprocess.run(
                    [str(python), str(worker), "--request", str(payload)],
                    cwd=str(root), env=environment, capture_output=True,
                    encoding="utf-8", errors="replace", timeout=1800,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except subprocess.TimeoutExpired:
                raise local_error("Calcul local interrompu après 30 minutes.", 'timeout') from None
            except OSError as error:
                raise local_error("Impossible de démarrer le moteur local.", 'start',
                                  {'error_type': type(error).__name__, 'error': f'Code système : {error.errno}'}) from None
            try:
                with response.open('r', encoding='utf-8') as file:
                    raw = file.read(65537)
                if len(raw) > 65536:
                    raise ValueError('Réponse trop volumineuse')
                result = json.loads(raw)
                if not isinstance(result, dict):
                    raise ValueError('Réponse incorrecte')
            except (OSError, ValueError, RecursionError):
                # La dernière ligne d'erreur suffit ; ne pas recopier tout stderr.
                stderr = (process.stderr or '').strip().splitlines()
                error = {'error': stderr[-1] if stderr else 'Réponse absente ou invalide'}
                raise local_error("Le moteur local s’est arrêté sans résultat.", 'response', error,
                                  process.returncode, sensitive) from None
            if process.returncode or not result.get("ok"):
                raise local_error("Transformation locale interrompue. Voir Détails.", 'generate', result,
                                  process.returncode, sensitive)
            try:
                image = open_photo(output)
                if image.size != working_photo.size:
                    raise ValueError("Dimensions incohérentes")
                return image.resize(photo.size, Image.Resampling.LANCZOS)
            except Exception:
                raise local_error("Le moteur local a renvoyé une image invalide.", 'response',
                                  returncode=process.returncode) from None
