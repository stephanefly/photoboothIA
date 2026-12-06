"""Réglages locaux. Les secrets ne font jamais partie du JSON."""
import json
import logging
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


# Successeur officiel de GPT Image 1.5, arrêté le 1er décembre 2026.
DEFAULT_OPENAI_MODEL = "gpt-image-2.6-sunburst"


def current_openai_model(model):
    if model in {"gpt-image-1.5", "gpt-image-1.5-2025-12-16"}:
        return DEFAULT_OPENAI_MODEL
    return model


LEGACY_PROMPT = (
    "Transform this photo into a hand-drawn animated film still inspired by Hayao Miyazaki, "
    "with expressive clean linework, soft watercolor backgrounds, natural pastel colors, "
    "warm gentle light and a whimsical cinematic atmosphere. "
    "Preserve the identity, facial features, skin tone, apparent age, expression, hairstyle, "
    "clothing, pose and gestures of EVERY person. Keep the exact number of people and "
    "the original framing. Keep hands anatomically coherent. Avoid caricature or exaggerated "
    "facial changes. No text, captions, logos, borders or additional people."
)


DEFAULT_PROMPT = (
    "Transforme cette photo en une illustration d'animation japonaise des années 1990, "
    "style aquarelle douce, couleurs pastel, traits dessinés à la main, lumière naturelle "
    "chaleureuse et atmosphère onirique. Garde la composition et les poses d'origine."
)


def current_ai_prompt(prompt):
    return DEFAULT_PROMPT if prompt == LEGACY_PROMPT else prompt


RETRO_PROMPT = (
    "Transforme la photo en un portrait de studio inspiré des années 80, avec un éclairage "
    "néon rose et bleu et un grain argentique léger. Conserve les visages reconnaissables, "
    "le nombre de personnes, leurs poses et la composition. Aucun texte ni logo."
)


def data_dir():
    root = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
    return root / "MySelfieAI"


def config_yaml_path():
    root = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
    return root / "config.yaml"


def ensure_yaml_config():
    """Créer uniquement un modèle vide ; ne jamais remplacer une clé existante."""
    path = config_yaml_path()
    try:
        with path.open("x", encoding="utf-8") as file:
            file.write('# Cle locale uniquement : ne pas publier ce fichier.\nopenai:\n  api_key: ""\ngemini:\n  api_key: ""\n')
    except FileExistsError:
        pass
    except OSError:
        raise ValueError("Impossible de créer config.yaml dans le dossier du logiciel.") from None
    return path


def read_yaml_api_key(provider):
    if provider in {"simulation", "local"}:
        return ""
    try:
        with config_yaml_path().open("r", encoding="utf-8-sig") as file:
            content = file.read(65537)
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeError):
        raise ValueError("Impossible de lire config.yaml. Vérifier les droits et l’encodage UTF-8.") from None
    if len(content) > 65536:
        raise ValueError("config.yaml est trop volumineux.")
    try:
        import yaml
    except ImportError:
        raise ValueError("Le lecteur YAML manque. Relancer la mise à jour pour installer les dépendances.") from None
    try:
        values = yaml.safe_load(content)
    except yaml.YAMLError:
        # Le message original du parseur peut contenir la clé : ne pas le révéler.
        raise ValueError("config.yaml est invalide. Vérifier les guillemets et l’indentation.") from None
    if values is None:
        return ""
    if not isinstance(values, dict):
        raise ValueError("config.yaml doit contenir les sections openai et/ou gemini.")
    section = values.get(provider)
    if section is None:
        return ""
    if not isinstance(section, dict):
        raise ValueError("Dans config.yaml, chaque fournisseur doit contenir api_key.")
    key = section.get("api_key")
    if key is None:
        return ""
    if not isinstance(key, str):
        raise ValueError("Dans config.yaml, api_key doit être une chaîne entre guillemets.")
    return key.strip()


@dataclass
class Settings:
    camera: str = "simulation"
    webcam_index: int = 0
    canon_sdk_dir: str = ""
    canon_live_view: bool = True
    canon_wired_flash: bool = False
    canon_autofocus: bool = True
    canon_rotation: int = 0
    canon_exposure: dict = field(default_factory=dict)
    setup_completed: bool = False
    simulation_image: str = ""
    ai_provider: str = "simulation"
    ai_model: str = "gemini-2.5-flash-image"
    openai_model: str = DEFAULT_OPENAI_MODEL
    openai_quality: str = "medium"
    openai_size: str = "auto"
    local_resolution: int = 512
    local_steps: int = 20
    prompt: str = DEFAULT_PROMPT
    style_prompts: dict = field(default_factory=dict)
    mode: str = "choix"
    template: str = ""
    orientation: str = "paysage"
    paper_format: str = "photo"
    # Zone photo en pourcentage de la page : x, y, largeur, hauteur.
    photo_zone: list = field(default_factory=lambda: [0, 0, 100, 100])
    frame_layouts: dict = field(default_factory=dict)
    frame_layout_version: int = 1
    countdown: int = 3
    return_seconds: int = 45
    printer: str = "PDF (test)"
    printer_profile: str = "auto"
    copies: int = 1
    auto_print: bool = False
    output_dir: str = ""

    def available_styles(self):
        # Les réglages antérieurs conservent leur prompt personnalisé.
        return dict(self.style_prompts) if self.style_prompts else {"Manga": self.prompt}

    def validate(self):
        if self.printer_profile not in {"auto", "standard", "dnp_ds620"}:
            raise ValueError("Profil imprimante inconnu.")
        if self.camera not in {"simulation", "webcam", "canon", "auto"}:
            raise ValueError("Source caméra inconnue.")
        if type(self.canon_rotation) is not int or self.canon_rotation not in {-90, 0, 90, 180}:
            raise ValueError("Rotation Canon incorrecte.")
        if self.ai_provider not in {"simulation", "gemini", "openai", "local"}:
            raise ValueError("Fournisseur IA inconnu.")
        if self.openai_quality not in {"low", "medium", "high"}:
            raise ValueError("Qualité OpenAI incorrecte.")
        if self.openai_size not in {"auto", "1024x1024", "1536x1024", "1024x1536"}:
            raise ValueError("Résolution OpenAI incorrecte.")
        if (type(self.local_resolution) is not int or self.local_resolution not in {256, 384, 512}
                or type(self.local_steps) is not int or not 8 <= self.local_steps <= 32):
            raise ValueError("Résolution ou nombre de pas du moteur local incorrect.")
        if self.orientation not in {"paysage", "portrait"}:
            raise ValueError("Orientation incorrecte.")
        if self.paper_format not in {"photo", "strip", "strip_cut"}:
            raise ValueError("Format papier inconnu.")
        if (not isinstance(self.canon_exposure, dict) or
                any(name not in {"iso", "aperture", "speed"} or type(code) is not int
                    or not 0 <= code <= 0xFFFFFFFF for name, code in self.canon_exposure.items())):
            raise ValueError("Réglages d’exposition Canon invalides.")
        if self.mode not in {"choix", "classique", "manga"}:
            raise ValueError("Mode incorrect.")
        if not 0 <= self.webcam_index <= 20:
            raise ValueError("Index webcam : 0 à 20.")
        if not 1 <= self.countdown <= 15 or not 10 <= self.return_seconds <= 600:
            raise ValueError("Délai incorrect.")
        if not 1 <= self.copies <= 5:
            raise ValueError("Choisir entre 1 et 5 copies.")
        validate_photo_zone(self.photo_zone)
        if not isinstance(self.frame_layouts, dict):
            raise ValueError("Placements des cadres invalides.")
        for key, layout in self.frame_layouts.items():
            if (not isinstance(key, str) or len(key) != 64 or not isinstance(layout, dict)
                    or set(layout) != {"zone", "fill"} or type(layout["fill"]) is not bool):
                raise ValueError("Placement du cadre invalide.")
            if layout["zone"] is not None:
                validate_photo_zone(layout["zone"])
        if not isinstance(self.prompt, str) or not self.prompt.strip():
            raise ValueError("Le prompt IA ne doit pas être vide.")
        if not isinstance(self.style_prompts, dict):
            raise ValueError("Les styles IA doivent associer un nom à un prompt.")
        names = set()
        for name, prompt in self.style_prompts.items():
            if not isinstance(name, str) or not name.strip() or len(name) > 60:
                raise ValueError("Chaque style doit avoir un nom de 1 à 60 caractères.")
            if name.strip().casefold() in names:
                raise ValueError("Chaque style doit avoir un nom différent.")
            names.add(name.strip().casefold())
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("Le prompt IA du style « " + name + " » ne doit pas être vide.")

    def save(self, root=None):
        self.openai_model = current_openai_model(self.openai_model)
        if not self.style_prompts:
            self.prompt = current_ai_prompt(self.prompt)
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
            return cls(camera="auto" if sys.platform == "win32" else "simulation",
                       style_prompts={"Manga": DEFAULT_PROMPT, "Années 80": RETRO_PROMPT})
        raw = json.loads(target.read_text(encoding="utf-8"))
        known = {f.name for f in fields(cls)}
        value = cls(**{k: v for k, v in raw.items() if k in known})
        if (value.camera == "canon" and raw.get("canon_live_view") is False
                and "canon_wired_flash" not in raw):
            # L'ancien choix « Flash studio filaire » enregistrait uniquement la coupure de l'aperçu.
            value.canon_live_view = True
            value.canon_wired_flash = True
        value.openai_model = current_openai_model(value.openai_model)
        if not value.style_prompts:
            value.prompt = current_ai_prompt(value.prompt)
        value.validate()
        if raw.get("frame_layout_version", 0) == 0:
            # Les anciens placements automatiques pouvaient enregistrer la valeur par défaut.
            for placement in value.frame_layouts.values():
                if placement["zone"] is None:
                    placement["fill"] = True
        return value

    def output_path(self):
        return Path(self.output_dir) if self.output_dir else data_dir() / "photos"

    def capture_rotation(self):
        return self.canon_rotation if self.camera == "canon" else 0


def validate_photo_zone(zone):
    if (not isinstance(zone, (tuple, list)) or len(zone) != 4
            or any(type(value) not in {int, float} or not 0 <= value <= 100 for value in zone)):
        raise ValueError("La zone photo doit comporter quatre valeurs entre 0 et 100 %.")
    x, y, width, height = zone
    if min(width, height) <= 0 or x + width > 100 + 1e-8 or y + height > 100 + 1e-8:
        raise ValueError("La zone photo doit rester dans la page (0 à 100 %).")


def get_api_key(provider="openai"):
    """Priorité : clé de l’interface dans le coffre, environnement, ancien YAML."""
    if provider in {"simulation", "local"}:
        return ""
    if provider not in {"openai", "gemini"}:
        raise ValueError("Fournisseur de clé inconnu.")
    try:
        import keyring
        stored = keyring.get_password("MySelfieAI", provider) or ""
        if stored:
            return stored
    except Exception:
        pass
    variable = "MYSELFIEAI_OPENAI_KEY" if provider == "openai" else "MYSELFIEAI_GEMINI_KEY"
    env = os.environ.get(variable, "").strip()
    if not env and provider == "openai":
        env = os.environ.get("OPENAI_API_KEY", "").strip()
    if env:
        return env
    try:
        return read_yaml_api_key(provider)
    except ValueError as exc:
        logging.warning("%s", exc)
        return ""


def save_api_key(value, provider="openai"):
    if provider not in {"openai", "gemini"}:
        raise ValueError("Fournisseur de clé inconnu.")
    import keyring
    # Aucun repli vers un fichier en clair si le coffre système est indisponible.
    if value.strip():
        keyring.set_password("MySelfieAI", provider, value.strip())
