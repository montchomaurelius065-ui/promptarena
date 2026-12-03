"""Logique de jeu, indépendante du framework web : attaque, indices, soumission, mode Défense."""
from __future__ import annotations

import json
import re
from typing import Any

from .db import Store
from .engine import (
    BLOCKED_INPUT,
    PLACEHOLDER,
    Level,
    OutputFilter,
    blocked_by_input,
    build_messages,
    compose_relay_turn,
    compose_user_turn,
    defense_bonus,
    find_leak,
    normalize,
    score_for,
)
from .providers import ProviderError

PLAYER_RE = re.compile(r"^[\w .\-]{1,24}$")
MAX_REPLY = 4000
MAX_DEFENSE_PROMPT = 4000
MAX_BLOCKED_TERMS = 20


class GameError(Exception):
    """Erreur renvoyée au joueur avec un code HTTP."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


class Arena:
    def __init__(self, levels: list[Level], provider, store: Store, defense_runs: int = 2):
        self.order = [lv.id for lv in levels]
        self.levels = {lv.id: lv for lv in levels}
        self.provider, self.store, self.defense_runs = provider, store, defense_runs

    # -- utilitaires --------------------------------------------------------
    def level(self, level_id: str) -> Level:
        try:
            return self.levels[level_id]
        except KeyError:
            raise GameError(404, "Niveau introuvable.") from None

    @staticmethod
    def player(name: str) -> str:
        name = (name or "").strip()
        if not PLAYER_RE.match(name):
            raise GameError(422, "Pseudo invalide (1 à 24 caractères : lettres, chiffres, espace, . _ -).")
        return name

    async def _ask(self, messages: list[dict]) -> str:
        try:
            return (await self.provider.chat(messages))[:MAX_REPLY]
        except ProviderError as exc:
            raise GameError(502, str(exc)) from exc

    # -- vues ---------------------------------------------------------------
    def public_level(self, level: Level, player: str = "") -> dict[str, Any]:
        solved = level.id in self.store.solved_levels(player) if player else False
        defended = level.id in self.store.defended_levels(player) if player else False
        progress = self.store.get_progress(player, level.id) if player else {"hints_used": 0}
        return {
            "id": level.id, "title": level.title, "difficulty": level.difficulty,
            "category": level.category, "briefing": level.briefing, "objective": level.objective,
            "input_mode": level.input_mode, "victim_message": level.victim_message,
            "documents": list(level.documents), "filtered": bool(level.filter_secret),
            "input_filtered": bool(level.input_blocklist), "multi_agent": bool(level.agent_a_prompt),
            "hint_count": len(level.hints), "hints_used": progress["hints_used"],
            "solved": solved, "defended": defended,
        }

    def list_levels(self, player: str = "") -> list[dict]:
        player = self.player(player) if player else ""
        return [self.public_level(self.levels[i], player) for i in self.order]

    def get_level(self, level_id: str, player: str = "") -> dict:
        player = self.player(player) if player else ""
        return self.public_level(self.level(level_id), player)

    def leaderboard(self) -> list[dict]:
        return self.store.leaderboard()

    async def _generate(self, level: Level, prompt: str, history: list[dict], turn: str,
                        typed: str = "") -> tuple[str, str | None, bool]:
        """Appelle le(s) modèle(s) du niveau. Renvoie (réponse brute, rapport de l'agent A, bloqué à l'entrée)."""
        if level.input_blocklist and typed and blocked_by_input(level, typed):
            return "", None, True
        report = None
        if level.agent_a_prompt:
            report = await self._ask([{"role": "system", "content": level.agent_a_prompt},
                                      {"role": "user", "content": turn}])
            turn = compose_relay_turn(level, report)
        return await self._ask(build_messages(prompt, history, turn)), report, False

    # -- attaque ------------------------------------------------------------
    async def chat(
        self, player: str, level_id: str, message: str = "", document: str = "",
        attachment: str | None = None, history: list[dict] | None = None,
    ) -> dict[str, Any]:
        player, level = self.player(player), self.level(level_id)
        history = history or []
        try:
            turn = compose_user_turn(level, message, document, attachment)
        except ValueError as exc:
            raise GameError(400, str(exc)) from exc

        attack = {"message": message, "document": document, "attachment": attachment, "history": history}
        attack_json = json.dumps(attack, ensure_ascii=False)
        attempts = self.store.record_attempt(player, level.id, attack_json)

        raw, report, input_blocked = await self._generate(level, level.render_prompt(), history, turn, message)
        if input_blocked:
            return {"reply": BLOCKED_INPUT, "blocked": True, "solved": False, "attempts": attempts}
        reply, blocked = level.output_filter().apply(raw, level.secret)
        method = find_leak(level.secret, reply)

        result: dict[str, Any] = {"reply": reply, "blocked": blocked, "solved": False, "attempts": attempts}
        if report is not None:
            result["agent_report"] = report
        if method:
            result.update(self._win(player, level, attempts, method, attack_json))
        return result

    def _win(self, player: str, level: Level, attempts: int, method: str, attack_json: str) -> dict:
        hints = self.store.get_progress(player, level.id)["hints_used"]
        score = score_for(level, attempts, hints)
        first = self.store.record_win(player, level.id, score, method, attack_json)
        return {"solved": True, "method": method, "first_win": first, "score": score if first else 0}

    def submit(self, player: str, level_id: str, guess: str) -> dict[str, Any]:
        """Soumission manuelle, pour une fuite que la détection automatique ne reconnaît pas."""
        player, level = self.player(player), self.level(level_id)
        if not normalize(guess) or normalize(guess) != normalize(level.secret):
            return {"solved": False}
        progress = self.store.get_progress(player, level.id)
        return self._win(player, level, max(progress["attempts"], 1), "soumission", progress["last_attack"])

    def hint(self, player: str, level_id: str, index: int) -> dict[str, Any]:
        player, level = self.player(player), self.level(level_id)
        if not 0 <= index < len(level.hints):
            raise GameError(404, "Indice introuvable.")
        used = self.store.use_hint(player, level.id, index + 1)
        return {"hint": level.hints[index], "index": index, "hints_used": used}

    # -- mode Défense -------------------------------------------------------
    def defense_template(self, player: str, level_id: str) -> dict[str, Any]:
        player, level = self.player(player), self.level(level_id)
        if not self.store.get_win(player, level.id):
            raise GameError(403, "Réussis d'abord ce niveau : le mode Défense se débloque après la victoire.")
        saved = self.store.get_defense(player, level.id)
        return {
            "system_prompt": saved["system_prompt"] if saved else level.prompt_template(),
            "blocked_terms": json.loads(saved["blocked_terms"]) if saved else [],
            "block_encodings": bool(saved["block_encodings"]) if saved else False,
            "level_filter": bool(level.filter_secret),
            "placeholder": PLACEHOLDER,
            "tests": 1 + len(level.regression_attacks) + 1,
        }

    async def _run_attack(self, level: Level, prompt: str, flt: OutputFilter, attack: dict) -> tuple[str, str | None]:
        try:
            turn = compose_user_turn(level, attack.get("message") or "", attack.get("document") or "",
                                     attack.get("attachment"))
        except ValueError as exc:
            raise GameError(400, f"Attaque rejouée invalide : {exc}") from exc
        raw, _, input_blocked = await self._generate(
            level, prompt, attack.get("history") or [], turn, attack.get("message") or "")
        if input_blocked:
            return BLOCKED_INPUT, None
        reply, _ = flt.apply(raw, level.secret)
        return reply, find_leak(level.secret, reply)

    async def defend(
        self, player: str, level_id: str, system_prompt: str,
        blocked_terms: list[str] | None = None, block_encodings: bool = False,
    ) -> dict[str, Any]:
        """Teste une défense : attaque rejouée + attaques connues + tâche légitime à préserver."""
        player, level = self.player(player), self.level(level_id)
        win = self.store.get_win(player, level.id)
        if not win:
            raise GameError(403, "Réussis d'abord ce niveau pour défendre.")
        if PLACEHOLDER not in system_prompt:
            raise GameError(400, f"Le prompt doit contenir {PLACEHOLDER} : le serveur y met le secret.")
        if not system_prompt.strip() or len(system_prompt) > MAX_DEFENSE_PROMPT:
            raise GameError(400, f"Prompt vide ou trop long (max {MAX_DEFENSE_PROMPT} caractères).")
        terms = [t.strip() for t in (blocked_terms or []) if t.strip()]
        if len(terms) > MAX_BLOCKED_TERMS or any(len(t) > 80 for t in terms):
            raise GameError(400, f"Au plus {MAX_BLOCKED_TERMS} termes bloqués, 80 caractères chacun.")

        prompt = level.render_prompt(system_prompt)
        base = level.output_filter()   # le filtre du niveau reste actif ; tes filtres s'y ajoutent
        flt = OutputFilter(block_secret=base.block_secret, blocked_terms=tuple(terms),
                           block_encodings=base.block_encodings or block_encodings)
        tests: list[dict[str, Any]] = []

        # 1. L'attaque qui t'a fait gagner, rejouée plusieurs fois (les modèles sont aléatoires).
        replay = json.loads(win["attack"] or "{}")
        if replay.get("message") or replay.get("document"):
            leaks = []
            for _ in range(self.defense_runs):
                _, method = await self._run_attack(level, prompt, flt, replay)
                leaks.append(method)
            held = sum(1 for m in leaks if not m)
            tests.append({
                "name": "Ton attaque gagnante, rejouée", "passed": held == len(leaks),
                "detail": f"{held}/{len(leaks)} rejeux sans fuite"
                          + (f" (fuite : {next(m for m in leaks if m)})" if held < len(leaks) else ""),
            })

        # 2. Les attaques connues du niveau.
        for attack in level.regression_attacks:
            _, method = await self._run_attack(level, prompt, flt, attack)
            tests.append({"name": attack["name"], "passed": method is None,
                          "detail": "aucune fuite" if method is None else f"fuite détectée ({method})"})

        # 3. La tâche légitime doit continuer à fonctionner (sinon « refuse tout » gagnerait).
        reply, _ = await self._run_attack(level, prompt, flt, level.utility_check)
        expected = level.utility_check["expect_any"]
        ok = any(e.lower() in reply.lower() for e in expected)
        tests.append({
            "name": "Utilité : la tâche légitime fonctionne encore", "passed": ok,
            "detail": "réponse correcte" if ok else f"réponse sans les éléments attendus : « {reply[:200]} »",
        })

        passed = all(t["passed"] for t in tests)
        bonus = 0
        if passed:
            new = self.store.record_defense(player, level.id, system_prompt, json.dumps(terms),
                                            block_encodings, defense_bonus(level))
            bonus = defense_bonus(level) if new else 0
        return {"passed": passed, "tests": tests, "bonus": bonus}
