"""Connecteurs IA interchangeables. Aucun SDK propriétaire nécessaire."""
import base64
import json
import re
from io import BytesIO
from urllib import error, request
from uuid import uuid4

from PIL import Image

from .config import DEFAULT_OPENAI_MODEL, current_openai_model
from .ai_errors import openai_http_error
from .images import jpeg_bytes, open_photo, simulation_effect


def ai_upload_jpeg(photo):
    upload = photo.copy()
    upload.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
    return jpeg_bytes(upload, quality=86, optimize=True)


def openai_output_size(photo, model, *, fast=False):
    """Format proche de l’original, dans les limites documentées de GPT Image 2."""
    if model.startswith("gpt-image-2"):
        # Multiples de 16 et ratio de 1:3 à 3:1, avec un budget réduit en mode Rapide.
        pixels = 768 * 1024 if fast else 1536 * 1024
        ratio = min(3, max(1 / 3, photo.width / photo.height))
        height = min(1536, 1536 / ratio, (pixels / ratio) ** 0.5)
        width = height * ratio
        return f"{round(width / 16) * 16}x{round(height / 16) * 16}"
    return "1536x1024" if photo.width >= photo.height else "1024x1536"


class SimulationProvider:
    def transform(self, photo, prompt):
        return simulation_effect(photo)


class OpenAIProvider:
    """Édition d'image via POST https://api.openai.com/v1/images/edits.

    Documentation : https://developers.openai.com/api/reference/resources/images/methods/edit
    Multipart avec la photo source ; aucune génération texte seule ni réessai payant automatique.
    """
    def __init__(self, key, model=DEFAULT_OPENAI_MODEL, quality="medium", opener=None, *, size="auto"):
        key = key.strip()
        if not key:
            raise ValueError("Ajouter une clé API OpenAI dans les paramètres pour activer le manga.")
        if any(character.isspace() for character in key):
            raise ValueError("Clé OpenAI incorrecte : vérifier les espaces et les retours à la ligne.")
        if not re.fullmatch(r"[a-zA-Z0-9._-]+", model):
            raise ValueError("Identifiant du modèle OpenAI incorrect.")
        if quality not in {"low", "medium", "high"}:
            raise ValueError("Qualité OpenAI incorrecte.")
        model = current_openai_model(model)
        self.key, self.model, self.quality = key, model, quality
        self.size = size
        self.opener = opener or request.urlopen

    def transform(self, photo, prompt):
        fast = self.size == "fast"
        size = openai_output_size(photo, self.model, fast=fast) if self.size in {"auto", "fast"} else self.size
        fields = {
            "model": self.model, "prompt": prompt,
            "quality": "low" if fast else self.quality, "n": "1", "output_format": "jpeg",
            "output_compression": "95",
            "size": size,
        }
        boundary = "MySelfieAI_" + uuid4().hex
        parts = []
        for name, value in fields.items():
            header = f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
            parts.append(header.encode("ascii") + value.encode("utf-8") + b"\r\n")
        header = (f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; '
                  'filename="photo.jpg"\r\nContent-Type: image/jpeg\r\n\r\n')
        parts.append(header.encode("ascii") + ai_upload_jpeg(photo) + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode("ascii"))
        req = request.Request("https://api.openai.com/v1/images/edits", method="POST",
                              data=b"".join(parts), headers={
                                  "Authorization": "Bearer " + self.key,
                                  "Content-Type": "multipart/form-data; boundary=" + boundary,
                              })
        try:
            with self.opener(req, timeout=180) as response:
                raw = response.read(40 * 1024 * 1024 + 1)
            if len(raw) > 40 * 1024 * 1024:
                raise RuntimeError("Réponse OpenAI trop volumineuse.")
            result = json.loads(raw)
        except error.HTTPError as exc:
            raise openai_http_error(exc, self.model, self.key) from None
        except (error.URLError, TimeoutError, OSError):
            raise RuntimeError("Connexion OpenAI interrompue ou délai dépassé. Original conservé ; aucun réessai automatique.") from None
        except (ValueError, UnicodeError):
            raise RuntimeError("Réponse OpenAI illisible.") from None
        if isinstance(result, dict):
            for item in result.get("data") or []:
                if isinstance(item, dict) and item.get("b64_json"):
                    try:
                        return open_photo(base64.b64decode(item["b64_json"], validate=True))
                    except Exception:
                        raise RuntimeError("OpenAI a renvoyé une image invalide.") from None
        raise RuntimeError("OpenAI n’a renvoyé aucune image. Réessayer ou conserver l’original.")


class GeminiProvider:
    """Gemini generateContent : image + texte en entrée, image inline en sortie.

    Documentation : https://ai.google.dev/gemini-api/docs/image-generation
    Le modèle est configurable ; défaut : gemini-2.5-flash-image (Nano Banana).
    """
    def __init__(self, key, model, opener=None):
        if not key:
            raise ValueError("Ajouter une clé Gemini dans les paramètres pour activer le manga.")
        if not re.fullmatch(r"[a-zA-Z0-9._-]+", model):
            raise ValueError("Identifiant du modèle Gemini incorrect.")
        self.key = key
        self.model = model
        self.opener = opener or request.urlopen

    def transform(self, photo, prompt):
        encoded_photo = base64.b64encode(ai_upload_jpeg(photo)).decode("ascii")
        payload = {
            "contents": [{"role": "user", "parts": [
                {"inlineData": {"mimeType": "image/jpeg", "data": encoded_photo}},
                {"text": prompt},
            ]}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        req = request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                              headers={"Content-Type": "application/json", "x-goog-api-key": self.key})
        try:
            with self.opener(req, timeout=100) as response:
                raw = response.read(40 * 1024 * 1024 + 1)
            if len(raw) > 40 * 1024 * 1024:
                raise ValueError("Réponse IA trop volumineuse.")
            result = json.loads(raw)
        except error.HTTPError as exc:
            # Ne pas enregistrer le corps HTTP ou les en-têtes (clé / photo).
            messages = {400: "Requête IA refusée : vérifier le modèle et la photo.",
                        401: "Clé API refusée.", 403: "Accès API refusé : vérifier la clé et la facturation.",
                        404: "Modèle indisponible : vérifier son identifiant dans les paramètres.",
                        429: "Quota IA atteint. Réessayer plus tard."}
            raise RuntimeError(messages.get(exc.code, f"Service IA indisponible (HTTP {exc.code}).")) from None
        except (error.URLError, TimeoutError, OSError):
            raise RuntimeError("Connexion IA interrompue ou délai dépassé. La photo originale est conservée.") from None
        except json.JSONDecodeError:
            raise RuntimeError("Réponse IA illisible.") from None
        for candidate in result.get("candidates", []):
            for part in candidate.get("content", {}).get("parts", []):
                blob = part.get("inlineData", part.get("inline_data", {}))
                mime = blob.get("mimeType", blob.get("mime_type", ""))
                if mime.startswith("image/") and blob.get("data"):
                    try:
                        return open_photo(base64.b64decode(blob["data"], validate=True))
                    except Exception:
                        raise RuntimeError("Le service IA a renvoyé une image invalide.") from None
        raise RuntimeError("Aucune image générée (refus du modèle ou réponse texte). Réessayer ou conserver l’original.")


def make_provider(settings, key=""):
    if settings.ai_provider == "local":
        from .local_ai import LocalMangaProvider
        return LocalMangaProvider(resolution=settings.local_resolution, steps=settings.local_steps)
    if settings.ai_provider == "simulation":
        return SimulationProvider()
    if settings.ai_provider == "gemini":
        return GeminiProvider(key, settings.ai_model)
    if settings.ai_provider == "openai":
        return OpenAIProvider(key, settings.openai_model, settings.openai_quality, size=settings.openai_size)
    raise ValueError("Connecteur IA inconnu.")
