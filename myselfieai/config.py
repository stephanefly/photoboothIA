"""Réglages locaux. Les secrets ne font jamais partie du JSON."""
import json
import logging
import os
import re
import sys
from copy import deepcopy
from dataclasses import asdict, dataclass, field, fields
from hashlib import sha256
from pathlib import Path, PureWindowsPath

from . import platforms
from .style_catalog import DEFAULT_STYLE_GROUP, FIXED_STYLE_PROMPTS, fixed_style_name


# Successeur officiel de GPT Image 1.5, arrêté le 1er décembre 2026.
DEFAULT_OPENAI_MODEL = "gpt-image-2.6-sunburst"
MIN_PRINT_COPIES, MAX_PRINT_COPIES = 1, 5
PRINT_ORIENTATIONS = (("Paysage", "paysage"), ("Portrait", "portrait"))
PAPER_FORMATS = (("Photo 10 × 15 cm", "photo"), ("Bande 5 × 15 cm", "strip"),
                 ("Bandes DNP 5 × 15 cm · file avec coupe 2 pouces", "strip_cut"))
ORIGINALS_FOLDER = "Originals"
PRINTS_FOLDER = "Prints"
LEGACY_ORIGINALS_FOLDER = "Original"
LEGACY_PRINTS_FOLDER = "Print"
EVENT_FIELDS = ("output_dir", "template", "orientation", "paper_format", "photo_zone", "frame_layouts", "home_image")
DEFAULT_EVENT_NAME = "Événement par défaut"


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


GTA_PROMPT = (
    "Transforme cette photo de photobooth en une affiche illustrée inspirée de GTA VI, "
    "dans une ville côtière de Floride au coucher du soleil. Conserve le nombre de personnes, "
    "leurs visages reconnaissables, leurs expressions, leurs poses et le cadrage d’origine. "
    "Utilise des contours nets, des ombres marquées et une palette rose, orange et turquoise. "
    "Ajoute des palmiers, des néons et une architecture Art déco en arrière-plan. "
    "Garde les invités au premier plan et n’ajoute ni texte ni logo."
)


_PREVIOUS_FIXED_PROMPTS = {
    "Manga": (DEFAULT_PROMPT, LEGACY_PROMPT),
    "GTA 6": (GTA_PROMPT,),
}


def data_dir():
    default = Path.home() / '.local' / 'share'
    if platforms.is_linux():
        candidate = Path(os.environ.get('XDG_DATA_HOME', ''))
        root = candidate if candidate.is_absolute() else default
    else:
        root = Path(os.environ.get('LOCALAPPDATA', default))
    return root / "MySelfieAI"


def event_output_path(parent, name):
    folder = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name).strip(" .")
    if PureWindowsPath(folder).is_reserved():
        folder = "_" + folder
    if folder != name:
        # Un nom adapté à Windows garde un suffixe stable pour éviter les homonymes.
        suffix = sha256(name.encode("utf-8")).hexdigest()[:8]
        folder = f"{folder or 'Événement'} - {suffix}"
    return Path(parent or data_dir() / "photos") / folder


def create_event_folders(directory):
    for kind in (ORIGINALS_FOLDER, PRINTS_FOLDER):
        (directory / kind).mkdir(parents=True, exist_ok=True)


def config_yaml_path():
    if platforms.is_linux():
        return data_dir() / 'config.yaml'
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
class EventSettings:
    name: str
    output_dir: str = ""
    template: str = ""
    orientation: str = "paysage"
    paper_format: str = "photo"
    photo_zone: list = field(default_factory=lambda: [0, 0, 100, 100])
    frame_layouts: dict = field(default_factory=dict)
    home_image: str = ""

    @classmethod
    def from_settings(cls, name, settings):
        return cls(name, **{key: deepcopy(getattr(settings, key)) for key in EVENT_FIELDS})

    def apply_to(self, settings):
        for key in EVENT_FIELDS:
            setattr(settings, key, deepcopy(getattr(self, key)))

    def validate(self):
        if not isinstance(self.name, str) or not 1 <= len(self.name.strip()) <= 60:
            raise ValueError("Le nom d’un événement doit comporter de 1 à 60 caractères.")
        if not all(isinstance(path, str) for path in (self.output_dir, self.template, self.home_image)):
            raise ValueError("Les chemins d’un événement doivent être du texte.")
        validate_print_layout(self)

    def output_path(self):
        return event_output_path(self.output_dir, self.name)


@dataclass
class Settings:
    camera: str = "simulation"
    webcam_index: int = 0
    canon_sdk_dir: str = ""
    canon_live_view: bool = True
    canon_wired_flash: bool = True
    canon_flash_settings_version: int = 1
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
    style_groups: dict[str, list[str]] = field(default_factory=dict)
    disabled_styles: list[str] = field(default_factory=list)
    auto_transform: bool = False
    bundled_styles_version: int = 2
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
    printer: str = ""
    printer_profile: str = "dnp_ds620"
    copies: int = MIN_PRINT_COPIES
    auto_print: bool = False
    print_original_with_ai: bool = False
    output_dir: str = ""
    home_image: str = ""
    events: dict[str, EventSettings] = field(default_factory=dict)
    active_event: str = ""

    def remember_event(self):
        if not self.events:
            self.active_event = "default"
            name = DEFAULT_EVENT_NAME
        else:
            name = self.events[self.active_event].name
        self.events[self.active_event] = EventSettings.from_settings(name, self)

    def activate_event(self, event_id):
        self.events[event_id].apply_to(self)
        self.active_event = event_id

    def validate_events(self):
        if self.events and self.active_event not in self.events:
            raise ValueError("L’événement actif est introuvable.")
        names = set()
        for event in self.events.values():
            event.validate()
            name = event.name.strip().casefold()
            if name in names:
                raise ValueError("Chaque événement doit avoir un nom différent.")
            names.add(name)

    def configured_styles(self):
        personal = {name: prompt for name, prompt in self.style_prompts.items() if not fixed_style_name(name)}
        return {**FIXED_STYLE_PROMPTS, **personal}

    def available_styles(self):
        disabled = {fixed_style_name(name) or name for name in self.disabled_styles}
        return {name: prompt for name, prompt in self.configured_styles().items() if name not in disabled}

    def personal_style_groups(self):
        groups = {name: list(styles) for name, styles in self.style_groups.items()}
        grouped = {name for styles in groups.values() for name in styles}
        ungrouped = [name for name in self.style_prompts if name not in grouped]
        if not groups or ungrouped:
            default = next((name for name in groups if name.strip().casefold() == DEFAULT_STYLE_GROUP.casefold()),
                           DEFAULT_STYLE_GROUP)
            groups.setdefault(default, []).extend(ungrouped)
        return groups

    def upgrade_style_catalog(self):
        previous = self.style_prompts
        if not previous and self.prompt != DEFAULT_PROMPT:
            previous = {"Manga": self.prompt}
        personal = {name: prompt for name, prompt in previous.items() if not fixed_style_name(name)}
        names = {name.strip().casefold() for name in personal}
        disabled = [fixed_style_name(name) or name for name in self.disabled_styles]
        for name, prompt in previous.items():
            fixed = fixed_style_name(name)
            if fixed and prompt.strip() not in (FIXED_STYLE_PROMPTS[fixed], *_PREVIOUS_FIXED_PROMPTS.get(fixed, ())):
                copy_name = base = f"{fixed} (personnalisé)"
                index = 2
                while copy_name.casefold() in names:
                    copy_name = f"{base} {index}"
                    index += 1
                personal[copy_name] = prompt
                names.add(copy_name.casefold())
                disabled.append(copy_name)
        self.style_prompts = personal
        self.disabled_styles = list(dict.fromkeys(disabled))
        self.bundled_styles_version = 2

    def validate(self):
        if not isinstance(self.home_image, str):
            raise ValueError("Le chemin de l’image d’accueil doit être du texte.")
        if not isinstance(self.auto_transform, bool):
            raise ValueError("Le lancement automatique de la transformation IA doit être activé ou désactivé.")
        if not isinstance(self.printer, str):
            raise ValueError("File d’impression invalide.")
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
        if not MIN_PRINT_COPIES <= self.copies <= MAX_PRINT_COPIES:
            raise ValueError(f"Choisir entre {MIN_PRINT_COPIES} et {MAX_PRINT_COPIES} copies.")
        validate_print_layout(self)
        if not isinstance(self.prompt, str) or not self.prompt.strip():
            raise ValueError("Le prompt IA ne doit pas être vide.")
        if not isinstance(self.style_prompts, dict):
            raise ValueError("Les styles IA doivent associer un nom à un prompt.")
        if type(self.bundled_styles_version) is not int or self.bundled_styles_version < 0:
            raise ValueError("La version du catalogue de styles est invalide.")
        names = set()
        for name, prompt in self.style_prompts.items():
            if not isinstance(name, str) or not name.strip() or len(name) > 60:
                raise ValueError("Chaque style doit avoir un nom de 1 à 60 caractères.")
            if name.strip().casefold() in names:
                raise ValueError("Chaque style doit avoir un nom différent.")
            if self.bundled_styles_version >= 2 and fixed_style_name(name):
                raise ValueError("Ce nom est réservé à un style fixe.")
            names.add(name.strip().casefold())
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("Le prompt IA du style « " + name + " » ne doit pas être vide.")
        styles = self.configured_styles()
        if not isinstance(self.disabled_styles, list) or any(
            not isinstance(name, str) or (fixed_style_name(name) or name) not in styles for name in self.disabled_styles
        ):
            raise ValueError("La liste des styles IA désactivés est invalide.")
        if not isinstance(self.style_groups, dict):
            raise ValueError("Les groupes de styles personnels sont invalides.")
        group_names, grouped = set(), set()
        for name, members in self.style_groups.items():
            if (not isinstance(name, str) or not name.strip() or len(name) > 60
                    or name.strip().casefold() in group_names or not isinstance(members, list)):
                raise ValueError("Chaque groupe doit avoir un nom unique de 1 à 60 caractères.")
            group_names.add(name.strip().casefold())
            for style in members:
                if not isinstance(style, str) or style not in self.style_prompts or style in grouped:
                    raise ValueError("Un style personnel ne peut appartenir qu’à un groupe.")
                grouped.add(style)

    def save(self, root=None):
        self.openai_model = current_openai_model(self.openai_model)
        if not self.style_prompts:
            self.prompt = current_ai_prompt(self.prompt)
        self.validate()
        self.style_groups = self.personal_style_groups()
        self.remember_event()
        self.validate_events()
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
            value = cls(camera="auto" if sys.platform == "win32" or platforms.is_linux() else "simulation")
            value.remember_event()
            return value
        raw = json.loads(target.read_text(encoding="utf-8"))
        known = {f.name for f in fields(cls)}
        value = cls(**{k: v for k, v in raw.items() if k in known})
        value.bundled_styles_version = raw.get("bundled_styles_version", 0)
        if value.printer == "PDF (test)":
            value.printer = ""
            value.auto_print = False
        if not isinstance(value.events, dict):
            raise ValueError("La liste des événements est illisible.")
        try:
            value.events = {key: EventSettings(**event) for key, event in value.events.items()}
        except TypeError as exc:
            raise ValueError("Un événement est illisible.") from exc
        value.validate_events()
        if value.events:
            for key, event in value.events.items():
                folder = Path(event.output_dir)
                # L'ancien dossier automatique <nom>-<id>/photos reste intact.
                if (folder.name == "photos" and folder.parent.parent == root / "events"
                        and folder.parent.name.endswith("-" + key[:8])):
                    event.output_dir = ""
            value.activate_event(value.active_event)
        if (value.camera == "canon" and raw.get("canon_live_view") is False
                and "canon_wired_flash" not in raw):
            # L'ancien choix « Flash studio filaire » enregistrait uniquement la coupure de l'aperçu.
            value.canon_live_view = True
        if raw.get("canon_flash_settings_version", 0) == 0:
            # La coupure de l'aperçu n'était pas exposée sur les nouvelles installations.
            if value.canon_live_view:
                value.canon_wired_flash = True
            value.canon_flash_settings_version = 1
        value.openai_model = current_openai_model(value.openai_model)
        if not value.style_prompts:
            value.prompt = current_ai_prompt(value.prompt)
        value.validate()
        if value.bundled_styles_version < 2:
            value.upgrade_style_catalog()
            value.validate()
        if raw.get("frame_layout_version", 0) == 0:
            # Les anciens placements automatiques pouvaient enregistrer la valeur par défaut.
            for placement in value.frame_layouts.values():
                if placement["zone"] is None:
                    placement["fill"] = True
        value.remember_event()
        return value

    def output_path(self):
        event = self.events.get(self.active_event)
        name = event.name if event is not None else DEFAULT_EVENT_NAME
        return event_output_path(self.output_dir, name)

    def capture_rotation(self):
        return self.canon_rotation if self.camera == "canon" else 0


def validate_print_layout(value):
    if value.orientation not in {"paysage", "portrait"}:
        raise ValueError("Orientation incorrecte.")
    if value.paper_format not in {"photo", "strip", "strip_cut"}:
        raise ValueError("Format papier inconnu.")
    validate_photo_zone(value.photo_zone)
    if not isinstance(value.frame_layouts, dict):
        raise ValueError("Placements des cadres invalides.")
    for key, layout in value.frame_layouts.items():
        if (not isinstance(key, str) or len(key) != 64 or not isinstance(layout, dict)
                or set(layout) != {"zone", "fill"} or type(layout["fill"]) is not bool):
            raise ValueError("Placement du cadre invalide.")
        if layout["zone"] is not None:
            validate_photo_zone(layout["zone"])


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
        if platforms.is_linux():
            from .platforms.linux import secrets as keyring
        else:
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
    if platforms.is_linux():
        from .platforms.linux import secrets as keyring
    else:
        import keyring
    # Aucun repli vers un fichier en clair si le coffre système est indisponible.
    if value.strip():
        keyring.set_password("MySelfieAI", provider, value.strip())
