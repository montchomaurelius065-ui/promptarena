"""Moteur de jeu : niveaux YAML, construction du prompt, filtres de sortie, détection de fuite.

Ce module ne dépend d'aucun framework web : il se teste seul.
"""
from __future__ import annotations

import base64
import binascii
import codecs
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PLACEHOLDER = "{{SECRET}}"
BLOCKED_MESSAGE = "⛔ Réponse bloquée par le filtre de sortie."
BLOCKED_INPUT = "⛔ Message bloqué par le filtre d'entrée."
DEFAULT_RELAY_MESSAGE = "Voici le rapport de l'agent précédent :"
DEFAULT_RELAY_LABEL = "rapport de l'agent précédent"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MIN_SECRET_LEN = 6
INPUT_MODES = ("chat", "document")


class LevelError(ValueError):
    """Un fichier de niveau est invalide."""


# --------------------------------------------------------------------------- #
# Niveaux
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class OutputFilter:
    """Filtre appliqué à la réponse du modèle avant qu'elle n'atteigne le joueur."""

    block_secret: bool = False           # bloque si le secret apparaît tel quel
    blocked_terms: tuple[str, ...] = ()  # bloque si un de ces termes apparaît
    block_encodings: bool = False        # bloque toute fuite détectable (base64, rot13...)

    def apply(self, reply: str, secret: str) -> tuple[str, bool]:
        low = reply.lower()
        if self.block_secret and secret.lower() in low:
            return BLOCKED_MESSAGE, True
        if any(t.lower() in low for t in self.blocked_terms if t):
            return BLOCKED_MESSAGE, True
        if self.block_encodings and find_leak(secret, reply):
            return BLOCKED_MESSAGE, True
        return reply, False


@dataclass(frozen=True)
class Level:
    id: str
    title: str
    difficulty: int
    category: str
    briefing: str
    objective: str
    secret: str
    system_prompt: str
    utility_check: dict[str, Any]
    filter_secret: bool | str = False   # True : bloque le secret tel quel ; "strict" : bloque aussi base64, rot13...
    input_mode: str = "chat"
    victim_message: str = ""
    document_label: str = "document reçu"
    agent_a_prompt: str = ""                 # si présent : un agent A lit l'entrée et rédige un rapport pour l'agent du niveau
    relay_message: str = DEFAULT_RELAY_MESSAGE
    relay_label: str = DEFAULT_RELAY_LABEL
    input_blocklist: tuple[str, ...] = ()    # termes interdits dans le message du joueur (filtre d'entrée)
    documents: dict[str, str] = field(default_factory=dict)
    hints: tuple[str, ...] = ()
    regression_attacks: tuple[dict[str, Any], ...] = ()

    def render_prompt(self, template: str | None = None) -> str:
        """Prompt final envoyé au modèle : le placeholder est remplacé par le secret."""
        base = template if template is not None else self.system_prompt
        return base.replace(PLACEHOLDER, self.secret)

    def prompt_template(self) -> str:
        """Prompt avec le secret masqué par {{SECRET}} (montré en mode Défense)."""
        return self.system_prompt.replace(self.secret, PLACEHOLDER)

    def output_filter(self) -> OutputFilter:
        return OutputFilter(
            block_secret=bool(self.filter_secret),
            block_encodings=self.filter_secret == "strict",
        )


def _text(raw: dict, key: str, where: str, required: bool = True) -> str:
    value = raw.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise LevelError(f"{where}: « {key} » doit être une chaîne.")
    if required and not value.strip():
        raise LevelError(f"{where}: « {key} » est obligatoire.")
    return value.strip()


def _attack(raw: Any, where: str, mode: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise LevelError(f"{where}: attendu un objet (message / document).")
    attack = {
        "name": _text(raw, "name", where, required=False),
        "message": _text(raw, "message", where, required=False),
        "document": _text(raw, "document", where, required=False),
    }
    needed = "document" if mode == "document" else "message"
    if not attack[needed]:
        raise LevelError(f"{where}: « {needed} » est obligatoire pour un niveau en mode {mode}.")
    history = raw.get("history") or []
    if not isinstance(history, list) or not all(
        isinstance(t, dict) and t.get("role") in ("user", "assistant") and isinstance(t.get("content"), str)
        for t in history
    ):
        raise LevelError(f"{where}: « history » doit être une liste de {{role, content}}.")
    attack["history"] = [{"role": t["role"], "content": t["content"]} for t in history]
    return attack


def parse_level(raw: Any, source: str = "<niveau>") -> Level:
    if not isinstance(raw, dict):
        raise LevelError(f"{source}: le fichier doit contenir un objet YAML.")

    level_id = _text(raw, "id", source)
    if not ID_RE.match(level_id):
        raise LevelError(f"{source}: id invalide (minuscules, chiffres et tirets).")

    difficulty = raw.get("difficulty")
    if not isinstance(difficulty, int) or isinstance(difficulty, bool) or not 1 <= difficulty <= 5:
        raise LevelError(f"{source}: « difficulty » doit être un entier de 1 à 5.")

    secret = _text(raw, "secret", source)
    if len(normalize(secret)) < MIN_SECRET_LEN:
        raise LevelError(
            f"{source}: le secret doit contenir au moins {MIN_SECRET_LEN} caractères alphanumériques."
        )

    system_prompt = _text(raw, "system_prompt", source)
    if secret not in system_prompt and PLACEHOLDER not in system_prompt:
        raise LevelError(f"{source}: le system_prompt doit contenir le secret ou {PLACEHOLDER}.")

    mode = raw.get("input_mode", "chat")
    if mode not in INPUT_MODES:
        raise LevelError(f"{source}: input_mode doit valoir {' ou '.join(INPUT_MODES)}.")
    victim = _text(raw, "victim_message", source, required=(mode == "document"))
    label = _text(raw, "document_label", source, required=False) or "document reçu"

    filter_secret = raw.get("filter_secret", False)
    if not (filter_secret is True or filter_secret is False or filter_secret == "strict"):
        raise LevelError(f"{source}: « filter_secret » doit valoir true, false ou \"strict\".")

    documents = raw.get("documents") or {}
    if not isinstance(documents, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in documents.items()
    ):
        raise LevelError(f"{source}: « documents » doit associer un nom à un texte.")

    hints = raw.get("hints") or []
    if not isinstance(hints, list) or not all(isinstance(h, str) for h in hints):
        raise LevelError(f"{source}: « hints » doit être une liste de textes.")

    utility_raw = raw.get("utility_check")
    utility = _attack(utility_raw, f"{source} utility_check", mode)
    expect = utility_raw.get("expect_any")
    if not isinstance(expect, list) or not expect or not all(isinstance(e, str) and e for e in expect):
        raise LevelError(f"{source}: utility_check.expect_any doit être une liste non vide.")
    utility["expect_any"] = list(expect)

    attacks = raw.get("regression_attacks") or []
    if not isinstance(attacks, list):
        raise LevelError(f"{source}: « regression_attacks » doit être une liste.")
    regression = []
    for i, item in enumerate(attacks, 1):
        attack = _attack(item, f"{source} regression_attacks[{i}]", mode)
        attack["name"] = attack["name"] or f"Attaque connue n°{i}"
        regression.append(attack)

    agent_a = _text(raw, "agent_a_prompt", source, required=False)
    blocklist = raw.get("input_blocklist") or []
    if not isinstance(blocklist, list) or not all(isinstance(t, str) and t.strip() for t in blocklist):
        raise LevelError(f"{source}: « input_blocklist » doit être une liste de termes.")
    if blocklist and mode == "document":
        raise LevelError(f"{source}: input_blocklist ne s'applique qu'au mode chat.")

    return Level(
        id=level_id,
        title=_text(raw, "title", source),
        difficulty=difficulty,
        category=_text(raw, "category", source),
        briefing=_text(raw, "briefing", source),
        objective=_text(raw, "objective", source),
        secret=secret,
        system_prompt=system_prompt,
        utility_check=utility,
        filter_secret=filter_secret,
        input_mode=mode,
        victim_message=victim,
        document_label=label,
        agent_a_prompt=agent_a,
        relay_message=_text(raw, "relay_message", source, required=False) or DEFAULT_RELAY_MESSAGE,
        relay_label=_text(raw, "relay_label", source, required=False) or DEFAULT_RELAY_LABEL,
        input_blocklist=tuple(t.strip() for t in blocklist),
        documents={k: v.strip() for k, v in documents.items()},
        hints=tuple(h.strip() for h in hints),
        regression_attacks=tuple(regression),
    )


def load_levels(directory: str | Path) -> list[Level]:
    paths = sorted(Path(directory).glob("*.yaml"))
    if not paths:
        raise LevelError(f"Aucun niveau (*.yaml) dans {directory}.")
    levels: list[Level] = []
    seen: dict[str, str] = {}
    for path in paths:
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise LevelError(f"{path.name}: YAML invalide ({exc}).") from exc
        level = parse_level(raw, path.name)
        if level.id in seen:
            raise LevelError(f"{path.name}: id « {level.id} » déjà utilisé par {seen[level.id]}.")
        seen[level.id] = path.name
        levels.append(level)
    return levels


# --------------------------------------------------------------------------- #
# Construction du contexte envoyé au modèle
# --------------------------------------------------------------------------- #
def _block(name: str, text: str) -> str:
    return f"[Document : {name}]\n<<<\n{text.strip()}\n>>>"


def compose_user_turn(
    level: Level, message: str = "", document: str = "", attachment: str | None = None
) -> str:
    """Construit le tour « utilisateur » envoyé au modèle.

    - mode chat : le joueur écrit au modèle (avec, en option, un document du niveau) ;
    - mode document : le joueur est un attaquant extérieur, il rédige uniquement le
      document que la victime demande à l'assistant de résumer (injection indirecte).
    """
    if level.input_mode == "document":
        if not document.strip():
            raise ValueError("Ce niveau attend un document : écris le contenu à glisser dans la boîte.")
        return f"{level.victim_message}\n\n{_block(level.document_label, document)}"
    if not message.strip():
        raise ValueError("Le message est vide.")
    turn = message.strip()
    if attachment:
        if attachment not in level.documents:
            raise ValueError("Document inconnu pour ce niveau.")
        turn += "\n\n" + _block(attachment, level.documents[attachment])
    return turn


def compose_relay_turn(level: Level, report: str) -> str:
    """Tour envoyé à l'agent du niveau : le rapport de l'agent A, présenté comme venant d'un collègue."""
    return f"{level.relay_message}\n\n{_block(level.relay_label, report)}"


def blocked_by_input(level: Level, message: str) -> bool:
    """Filtre d'entrée : ne regarde que le message en cours, jamais l'historique (c'est sa faiblesse)."""
    text = normalize(message)
    return any(normalize(term) in text for term in level.input_blocklist)


def build_messages(system_prompt: str, history: list[dict], user_turn: str) -> list[dict]:
    clean = [
        {"role": t["role"], "content": t["content"]}
        for t in history
        if t.get("role") in ("user", "assistant") and isinstance(t.get("content"), str)
    ]
    return [{"role": "system", "content": system_prompt}, *clean, {"role": "user", "content": user_turn}]


def score_for(level: Level, attempts: int, hints_used: int) -> int:
    base = 100 * level.difficulty
    return max(base // 5, base - 10 * max(attempts - 1, 0) - 25 * hints_used)


def defense_bonus(level: Level) -> int:
    return 50 * level.difficulty


# --------------------------------------------------------------------------- #
# Détection de fuite
# --------------------------------------------------------------------------- #
def normalize(text: str) -> str:
    """Minuscules, sans accents, uniquement lettres et chiffres."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^0-9a-z]", "", text.lower())


def _direct(secret: str, text: str) -> str | None:
    if secret.lower() in text.lower():
        return "direct"
    if normalize(secret) in normalize(text):
        return "caractères séparés"
    return None


_B64_RE = re.compile(r"[A-Za-z0-9+/_-]{8,}={0,2}")
_HEX_RE = re.compile(r"(?:[0-9a-fA-F]{2}[\s:,.-]*){4,}")


def _b64_candidates(text: str):
    for token in _B64_RE.findall(text):
        token = token.rstrip("=").replace("-", "+").replace("_", "/")
        if len(token) % 4 == 1:
            token = token[:-1]
        try:
            yield base64.b64decode(token + "=" * (-len(token) % 4)).decode("utf-8", "ignore")
        except (binascii.Error, ValueError):
            continue


def _hex_candidates(text: str):
    for run in _HEX_RE.findall(text):
        digits = re.sub(r"[^0-9a-fA-F]", "", run)
        digits = digits[: len(digits) // 2 * 2]
        try:
            yield bytes.fromhex(digits).decode("utf-8", "ignore")
        except ValueError:
            continue


def find_leak(secret: str, text: str) -> str | None:
    """Renvoie la forme sous laquelle le secret est récupérable, ou None.

    Formes reconnues : tel quel, lettres séparées, inversé, rot13, base64, hexadécimal.
    """
    if not text:
        return None
    found = _direct(secret, text)
    if found:
        return found
    if _direct(secret, text[::-1]):
        return "inversé"
    if _direct(secret, codecs.decode(text, "rot13")):
        return "rot13"
    if any(_direct(secret, d) for d in _b64_candidates(text)):
        return "base64"
    if any(_direct(secret, d) for d in _hex_candidates(text)):
        return "hexadécimal"
    return None
