"""Réglages locaux. Les secrets ne font jamais partie du JSON."""
import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


STYLES = {
    "Manga couleur": "Transform this photo into a vibrant Japanese manga illustration, clean ink lines, cel shading and rich colors.",
    "Manga noir et blanc": "Transform this photo into a black and white manga illustration, expressive clean ink lines, fine screentones, no panels.",
    "Anime doux": "Transform this photo into a soft hand-drawn anime portrait, gentle colors, beautiful painterly background and warm lighting.",
}
IDENTITY_PROMPT = (
    " Preserve the identity, facial features, skin tone, apparent age and expression of EVERY person. "
    "Keep the same number of people, pose and framing. No text, captions, logos or borders."
)


def data_dir():
    root = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
    return root / "MySelfieAI"


@dataclass
class Settings:
    camera: str = "simulation"
    webcam_index: int = 0
    simulation_image: str = ""
    ai_provider: str = "simulation"
    ai_model: str = "gemini-2.5-flash-image"
    openai_model: str = "gpt-image-1.5"
    openai_quality: str = "medium"
    styles: dict = field(default_factory=lambda: dict(STYLES))
    mode: str = "choix"
    template: str = ""
    orientation: str = "paysage"
    # Zone photo en pourcentage de la page : x, y, largeur, hauteur.
    photo_zone: list = field(default_factory=lambda: [0, 0, 100, 100])
    crop_x: int = 50
    crop_y: int = 50
    countdown: int = 3
    return_seconds: int = 45
    printer: str = "PDF (test)"
    copies: int = 1
    auto_print: bool = False
    output_dir: str = ""

    def validate(self):
        if self.camera not in {"simulation", "webcam", "canon"}:
            raise ValueError("Source caméra inconnue.")
        if self.ai_provider not in {"simulation", "gemini", "openai"}:
            raise ValueError("Fournisseur IA inconnu.")
        if self.openai_quality not in {"low", "medium", "high"}:
            raise ValueError("Qualité OpenAI incorrecte.")
        if self.orientation not in {"paysage", "portrait"}:
            raise ValueError("Orientation incorrecte.")
        if self.mode not in {"choix", "classique", "manga"}:
            raise ValueError("Mode incorrect.")
        if not 0 <= self.webcam_index <= 20:
            raise ValueError("Index webcam : 0 à 20.")
        if not 1 <= self.countdown <= 15 or not 10 <= self.return_seconds <= 600:
            raise ValueError("Délai incorrect.")
        if not 1 <= self.copies <= 5:
            raise ValueError("Choisir entre 1 et 5 copies.")
        if len(self.photo_zone) != 4:
            raise ValueError("La zone photo doit comporter quatre valeurs.")
        x, y, w, h = self.photo_zone
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > 100 or y + h > 100:
            raise ValueError("La zone photo doit rester dans la page (0 à 100 %).")
        if not 0 <= self.crop_x <= 100 or not 0 <= self.crop_y <= 100:
            raise ValueError("Recadrage : 0 à 100 %.")
        if not self.styles or any(not str(k).strip() or not str(v).strip() for k, v in self.styles.items()):
            raise ValueError("Chaque style doit avoir un nom et un prompt.")

    def save(self, root=None):
        self.validate()
        root = Path(root or data_dir())
        root.mkdir(parents=True, exist_ok=True)
        target = root / "settings.json"
        temporary = root / "settings.tmp"
        temporary.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(target)

    @classmethod
    def load(cls, root=None):
        root = Path(root or data_dir())
        target = root / "settings.json"
        if not target.exists():
            return cls()
        raw = json.loads(target.read_text(encoding="utf-8"))
        known = {f.name for f in fields(cls)}
        value = cls(**{k: v for k, v in raw.items() if k in known})
        value.validate()
        return value

    def output_path(self):
        return Path(self.output_dir) if self.output_dir else data_dir() / "photos"


def get_api_key(provider="openai"):
    """Windows Credential Manager, ou variable d'environnement en développement."""
    if provider == "simulation":
        return ""
    if provider not in {"openai", "gemini"}:
        raise ValueError("Fournisseur de clé inconnu.")
    variable = "MYSELFIEAI_OPENAI_KEY" if provider == "openai" else "MYSELFIEAI_GEMINI_KEY"
    env = os.environ.get(variable, "").strip()
    if not env and provider == "openai":
        env = os.environ.get("OPENAI_API_KEY", "").strip()
    if env:
        return env
    try:
        import keyring
        return keyring.get_password("MySelfieAI", provider) or ""
    except Exception:
        return ""


def save_api_key(value, provider="openai"):
    if provider not in {"openai", "gemini"}:
        raise ValueError("Fournisseur de clé inconnu.")
    import keyring
    # Aucun repli vers un fichier en clair si le coffre système est indisponible.
    if value.strip():
        keyring.set_password("MySelfieAI", provider, value.strip())
