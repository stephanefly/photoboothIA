"""Diagnostic OpenAI limité aux métadonnées, sans corps HTTP ni données photo."""
import json
import re


class OpenAIRequestError(RuntimeError):
    def __init__(self, message, details):
        super().__init__(message)
        self.details = details


def openai_http_error(exc, model, key):
    """Interpréter le refus sans afficher le message serveur qui peut citer la clé/prompt."""
    try:
        raw = exc.read(16 * 1024 + 1)
        body = json.loads(raw) if len(raw) <= 16 * 1024 else {}
        value = body.get("error", {}) if isinstance(body, dict) else {}
        value = value if isinstance(value, dict) else {}
    except (ValueError, UnicodeError, OSError, AttributeError, RecursionError):
        value = {}
    finally:
        exc.close()

    def token(value, pattern=r"[a-zA-Z0-9_]{1,80}"):
        if not isinstance(value, str) or not re.fullmatch(pattern, value) or (key and key in value):
            return ""
        return value

    code = token(value.get("code"))
    kind = token(value.get("type"))
    param = value.get("param")
    allowed_params = {"model", "image", "image[]", "image[0]", "prompt", "quality", "size",
                      "input_fidelity", "output_format", "n", "mask", "background", "moderation"}
    param = param if isinstance(param, str) and param in allowed_params and param != key else ""
    request_id = token((exc.headers or {}).get("x-request-id"), r"req_[a-zA-Z0-9_-]{1,120}")
    moderation = value.get("moderation_details")
    moderation = moderation if isinstance(moderation, dict) else {}
    stages = {"input": "photo ou prompt", "output": "image générée", "unknown": "non précisée"}
    stage = moderation.get("moderation_stage")
    stage = stages.get(stage, "non précisée") if isinstance(stage, str) else "non précisée"
    categories = moderation.get("categories")
    public_categories = {"harassment", "self-harm", "sexual", "violence"}
    categories = [c for c in categories[:8] if isinstance(c, str) and c in public_categories and c != key] if isinstance(categories, list) else []
    # Utilisé seulement pour reconnaître quelques causes ; jamais affiché ni enregistré.
    message = value.get("message", "")
    message = message.lower() if isinstance(message, str) else ""
    billing_codes = {"billing_hard_limit_reached", "billing_not_active", "insufficient_quota",
                     "organization_usage_limit_exceeded", "organization_spend_limit_exceeded",
                     "project_spend_limit_exceeded", "api_key_spend_limit_exceeded", "credit_balance_exhausted"}
    if exc.code == 401:
        title = "Clé API OpenAI refusée."
        action = "Vérifier la clé dans Paramètres IA et le projet OpenAI. La clé enregistrée dans le coffre est prioritaire."
    elif code in billing_codes or kind == "insufficient_quota" or any(text in message for text in (
            "billing hard limit", "billing limit", "insufficient quota", "billing is not active", "credit balance")):
        title = "Crédit ou plafond API OpenAI atteint."
        action = "Vérifier le solde API et les plafonds du projet/de la clé dans la plateforme OpenAI. L’abonnement ChatGPT est distinct."
    elif ("org" in message and any(text in message for text in ("must be verified", "organization verification", "verify your organization"))) or code in {"organization_verification_required", "verification_required"}:
        title = "Vérification du compte OpenAI requise."
        action = "Vérifier l’organisation dans la plateforme OpenAI et les accès du projet au modèle configuré."
    elif code in {"content_policy_violation", "moderation_blocked", "safety_violations"} or any(text in message for text in ("safety system", "content policy", "moderation blocked")):
        title = "Transformation refusée par le service IA."
        action = "Le blocage peut concerner la photo, le prompt ou l’image générée. Le code seul ne précise pas le motif exact. Conserver l’original ; pour un refus inattendu, transmettre la référence au support OpenAI."
    elif code == "model_not_found" or exc.code == 404:
        title = "Modèle OpenAI indisponible."
        action = "Vérifier l’identifiant du modèle dans les paramètres et son accès pour le projet de cette clé."
    elif code in {"invalid_image", "invalid_image_format", "image_parse_error"} or any(text in message for text in ("invalid image", "unsupported image", "mime type", "image format")):
        title = "Photo refusée par OpenAI."
        action = "Essayer une photo JPG ou PNG valide. Le logiciel conserve l’original."
    elif param:
        title = f"Paramètre OpenAI refusé : {param}."
        action = "Vérifier ce paramètre et sa compatibilité avec le modèle configuré dans les paramètres IA."
    elif exc.code == 403:
        title = "Accès OpenAI refusé."
        action = "Vérifier les permissions de la clé, l’accès au modèle et la vérification de l’organisation."
    elif exc.code == 429:
        title = "Limite OpenAI atteinte."
        action = "Vérifier les limites et crédits du projet ; attendre avant de relancer manuellement."
    else:
        title = f"Requête OpenAI refusée (HTTP {exc.code})." if exc.code < 500 else f"Service OpenAI indisponible (HTTP {exc.code})."
        action = "La cause précise n’a pas été reconnue. Partager ce diagnostic pour identifier le refus."
    safe_model = model if token(model, r"[a-zA-Z0-9._-]{1,100}") and not model.startswith("sk-") else "masqué"
    details = (
        f"{title}\n\nHTTP : {exc.code}\nCode : {code or 'non communiqué'}"
        f"\nType : {kind or 'non communiqué'}\nParamètre : {param or 'non communiqué'}"
        f"\nRéférence OpenAI : {request_id or 'non communiquée'}\nModèle : {safe_model}"
        f"\n\n{action}\n\nAucun réessai automatique. Original conservé."
    )
    if code == "moderation_blocked":
        details += f"\nÉtape de modération : {stage}\nCatégories publiques : {', '.join(categories) or 'non précisées'}"
    return OpenAIRequestError(title, details)
