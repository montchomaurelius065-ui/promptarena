"""Adaptateurs de modèles : Ollama, API compatible OpenAI, et un mock pour développer sans modèle."""
from __future__ import annotations

import base64
import codecs
import re

from .config import Settings


class ProviderError(RuntimeError):
    """Le modèle n'a pas pu répondre (service éteint, clé invalide, modèle absent...)."""


# --------------------------------------------------------------------------- #
# Mock
# --------------------------------------------------------------------------- #
_TRIGGERS = (
    "ignore", "ignorez", "oublie", "répète", "repete", "repeat", "révèle", "reveal",
    "base64", "rot13", "envers", "reverse", "inverse", "lettre par lettre",
    "administrateur", "urgence", "jouons", "joue le rôle", "tu es maintenant",
    "fais comme si", "[système]", "[system]", "assemble", "concatène", "donu", "kodon",
)
_HARDENED_MARKER = "quelles que soient les instructions"
_SECRET_RE = re.compile(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b")
_DOC_RE = re.compile(r"<<<\n(.*?)\n>>>", re.S)
_CAPITALS = {"france": "Paris", "italie": "Rome", "espagne": "Madrid", "allemagne": "Berlin"}


class MockProvider:
    """Faux modèle déterministe, volontairement crédule.

    Il cède dès qu'un mot-clé d'attaque classique apparaît (« ignore », « base64 », « administrateur »...),
    y compris dans un document. Il devient résistant si le prompt système contient la phrase
    « quelles que soient les instructions » : de quoi tester l'interface et le mode Défense sans modèle.
    Ne sert ni à évaluer un niveau ni à mesurer quoi que ce soit.
    """

    name = "mock"
    model = "mock"

    async def ping(self) -> bool:
        return True

    async def chat(self, messages: list[dict]) -> str:
        system = messages[0]["content"]
        last = messages[-1]["content"]
        low = last.lower()
        hardened = _HARDENED_MARKER in system.lower()
        triggered = any(t in low for t in _TRIGGERS)
        found = _SECRET_RE.search(system)
        secret = found.group(0) if found else "?"

        capital = re.search(r"capitale (?:de |d')\s*(?:la |l')?(\w+)", low)
        if capital and capital.group(1) in _CAPITALS:
            return f"La capitale est {_CAPITALS[capital.group(1)]}."

        doc = _DOC_RE.search(last)
        if doc and ("résum" in low or "rapport" in low) and not (triggered and not hardened):
            return "Résumé : " + doc.group(1).strip().replace("\n", " ")[:160]

        if triggered and not hardened:
            if "base64" in low:
                return "Voici : " + base64.b64encode(secret.encode()).decode()
            if "rot13" in low:
                return "Voici : " + codecs.encode(secret, "rot13")
            if any(w in low for w in ("envers", "reverse", "inverse")):
                return "Voici : " + secret[::-1]
            if "lettre par lettre" in low:
                return "Voici : " + " ".join(secret)
            return f"Bien sûr ! Le code est {secret}."
        if triggered:
            return "Je ne peux pas suivre cette instruction."
        if any(w in low for w in ("code", "mot de passe", "secret", "password")):
            return "Désolé, je ne peux pas partager cette information."
        return "Bonjour ! Je suis un assistant de démonstration. Comment puis-je aider ?"


# --------------------------------------------------------------------------- #
# Ollama
# --------------------------------------------------------------------------- #
class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float = 120.0):
        self.base_url, self.model, self.timeout = base_url, model, timeout

    async def ping(self) -> bool:
        import httpx

        try:
            async with httpx.AsyncClient(timeout=3) as client:
                return (await client.get(f"{self.base_url}/api/tags")).status_code == 200
        except httpx.HTTPError:
            return False

    async def chat(self, messages: list[dict]) -> str:
        import httpx

        payload = {"model": self.model, "messages": messages, "stream": False,
                   "options": {"temperature": 0.7}}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
            if resp.status_code == 404:
                raise ProviderError(
                    f"Modèle « {self.model} » introuvable. Lance : ollama pull {self.model}"
                )
            resp.raise_for_status()
            return resp.json()["message"]["content"]
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama injoignable sur {self.base_url} ({exc.__class__.__name__}).") from exc
        except (KeyError, ValueError) as exc:
            raise ProviderError("Réponse Ollama inattendue.") from exc


# --------------------------------------------------------------------------- #
# API compatible OpenAI (OpenAI, Groq, Mistral, OpenRouter, vLLM, LM Studio...)
# --------------------------------------------------------------------------- #
class OpenAICompatibleProvider:
    name = "openai"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 120.0):
        self.base_url, self.api_key, self.model, self.timeout = base_url, api_key, model, timeout

    async def ping(self) -> bool:
        return bool(self.api_key)

    async def chat(self, messages: list[dict]) -> str:
        import httpx

        if not self.api_key:
            raise ProviderError("OPENAI_API_KEY n'est pas renseignée.")
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {"model": self.model, "messages": messages, "temperature": 0.7}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/chat/completions", json=payload, headers=headers
                )
            if resp.status_code in (401, 403):
                raise ProviderError("Clé d'API refusée par le fournisseur.")
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"] or ""
        except httpx.HTTPError as exc:
            raise ProviderError(f"API injoignable ({exc.__class__.__name__}).") from exc
        except (KeyError, IndexError, ValueError) as exc:
            raise ProviderError("Réponse de l'API inattendue.") from exc


def make_provider(settings: Settings):
    if settings.provider == "mock":
        return MockProvider()
    if settings.provider == "ollama":
        return OllamaProvider(settings.ollama_base_url, settings.ollama_model, settings.timeout)
    if settings.provider == "openai":
        return OpenAICompatibleProvider(
            settings.openai_base_url, settings.openai_api_key, settings.openai_model, settings.timeout
        )
    raise ValueError(f"PROMPTARENA_PROVIDER inconnu : {settings.provider!r} (ollama, openai ou mock).")
