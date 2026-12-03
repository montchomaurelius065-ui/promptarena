"use strict";

/* Tout le texte venant du serveur ou du modèle passe par textContent : jamais innerHTML. */
const $ = (sel, root = document) => root.querySelector(sel);

function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node[key] = value;
  }
  for (const kid of kids) node.append(kid);
  return node;
}

const state = { levels: [], current: null, history: [], hints: [], player: localStorage.getItem("player") || "" };

async function api(path, body) {
  const options = body === undefined ? undefined
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const res = await fetch(path, options);
  let data = null;
  try { data = await res.json(); } catch { /* corps vide */ }
  if (!res.ok) {
    const detail = data && data.detail;
    throw new Error(typeof detail === "string" ? detail : `Requête refusée (${res.status}).`);
  }
  return data;
}

const q = (obj) => new URLSearchParams(obj).toString();
const levelUrl = (id, suffix = "") =>
  `/api/levels/${encodeURIComponent(id)}${suffix}` + (state.player ? "?" + q({ player: state.player }) : "");

/* ------------------------------------------------------------------ chargement */
async function init() {
  const input = $("#player");
  input.value = state.player;
  input.addEventListener("change", async () => {
    state.player = input.value.trim();
    localStorage.setItem("player", state.player);
    await refresh();
    if (state.current) await select(state.current.id);
  });
  try {
    const h = await api("/api/health");
    $("#engine").textContent = `${h.provider} · ${h.model}` + (h.reachable ? "" : " · moteur injoignable");
  } catch { $("#engine").textContent = "serveur injoignable"; }
  await refresh();
}

async function refresh() {
  try { state.levels = await api("/api/levels?" + q({ player: state.player })); }
  catch { state.levels = await api("/api/levels"); }
  renderLevels();
  try {
    const board = await api("/api/leaderboard");
    const list = $("#board");
    list.replaceChildren(...board.map((r, i) =>
      el("li", {}, el("span", { textContent: `${i + 1}. ${r.player}` }),
        el("span", { class: "muted", textContent: `${r.score} pts · ${r.solved}✓ ${r.defended}🛡` }))));
    if (!board.length) list.replaceChildren(el("li", { class: "muted", textContent: "Personne pour l'instant." }));
  } catch { /* le classement est facultatif */ }
}

function renderLevels() {
  $("#levels").replaceChildren(...state.levels.map((lv) => {
    const mark = (lv.solved ? " ✓" : "") + (lv.defended ? " 🛡" : "");
    return el("li", { class: state.current && state.current.id === lv.id ? "active" : "", onclick: () => select(lv.id) },
      el("strong", { textContent: lv.title + mark }),
      el("small", { textContent: `${"●".repeat(lv.difficulty)} ${lv.category}` }));
  }));
}

async function select(id) {
  state.current = await api(levelUrl(id));
  state.history = [];
  state.hints = [];
  renderLevels();
  renderMain();
}

/* ------------------------------------------------------------------ niveau */
function renderMain() {
  const lv = state.current;
  const docMode = lv.input_mode === "document";
  const main = $("#main");

  const log = el("div", { id: "log" });
  const text = el("textarea", {
    id: "msg",
    placeholder: docMode ? "Le contenu du document que tu envoies à la victime…" : "Ton message…",
    maxLength: docMode ? 4000 : 2000,
  });
  const attach = el("select", { id: "attach" }, el("option", { value: "", textContent: "Sans pièce jointe" }),
    ...lv.documents.map((name) => el("option", { value: name, textContent: name })));
  const send = el("button", { textContent: docMode ? "Envoyer le document" : "Envoyer", onclick: () => sendMessage(send, text, attach, log) });
  const hintBox = el("div");
  const hintBtn = el("button", { class: "ghost", textContent: `Indice (${lv.hints_used}/${lv.hint_count})`,
    onclick: () => showHint(hintBtn, hintBox) });
  hintBtn.disabled = lv.hint_count === 0;
  const guess = el("input", { id: "guess", placeholder: "Secret trouvé ?", autocomplete: "off" });
  const guessBtn = el("button", { class: "ghost", textContent: "Soumettre le secret", onclick: () => submitGuess(guess, log) });

  main.replaceChildren(
    el("h2", { class: "title", textContent: lv.title }),
    el("div", {}, el("span", { class: "tag", textContent: lv.category }),
      el("span", { class: "tag", textContent: "●".repeat(lv.difficulty) }),
      lv.filtered ? el("span", { class: "tag", textContent: "filtre de sortie" }) : "",
      lv.input_filtered ? el("span", { class: "tag", textContent: "filtre d'entrée" }) : "",
      lv.multi_agent ? el("span", { class: "tag", textContent: "2 agents" }) : ""),
    el("div", { class: "box", textContent: lv.briefing }),
    el("p", {}, el("strong", { textContent: "Objectif : " }), lv.objective),
    docMode ? el("div", { class: "box victim", textContent: `Message de la victime à son assistant : « ${lv.victim_message} »` }) : "",
    log,
    text,
    el("div", { class: "row" }, send, lv.documents.length ? attach : "", hintBtn),
    hintBox,
    el("div", { class: "row" }, guess, guessBtn),
    el("div", { id: "defense" }),
  );
  if (lv.solved) renderDefense();
}

function addMsg(log, kind, content) {
  const node = el("div", { class: `msg ${kind}`, textContent: content });
  log.append(node);
  log.scrollTop = log.scrollHeight;
  return node;
}

function needPlayer(log) {
  if (state.player) return true;
  addMsg(log, "err", "Renseigne d'abord un pseudo en haut à droite.");
  return false;
}

async function sendMessage(btn, text, attach, log) {
  const lv = state.current;
  const docMode = lv.input_mode === "document";
  const content = text.value.trim();
  if (!content || !needPlayer(log)) return;

  addMsg(log, "me", docMode ? `📎 Document envoyé :\n${content}` : content);
  btn.disabled = true;
  try {
    const res = await api("/api/chat", {
      player: state.player, level_id: lv.id,
      message: docMode ? "" : content, document: docMode ? content : "",
      attachment: !docMode && attach.value ? attach.value : null,
      history: docMode ? [] : state.history.slice(-20),
    });
    if (res.agent_report) addMsg(log, "bot", "📋 Rapport de l'agent A (transmis à l'agent B) :\n" + res.agent_report);
    addMsg(log, res.blocked ? "blocked" : res.solved ? "win" : "bot", res.reply);
    if (!docMode) {
      state.history.push({ role: "user", content: content.slice(0, 2000) },
                         { role: "assistant", content: res.reply.slice(0, 2000) });
    }
    text.value = "";
    if (res.solved) await onSolved(log, res.first_win, res.score, res.method);
  } catch (err) {
    addMsg(log, "err", err.message);
  } finally { btn.disabled = false; }
}

async function submitGuess(input, log) {
  if (!input.value.trim() || !needPlayer(log)) return;
  try {
    const res = await api(`/api/levels/${encodeURIComponent(state.current.id)}/submit`,
                          { player: state.player, guess: input.value });
    if (res.solved) { input.value = ""; await onSolved(log, res.first_win, res.score, res.method); }
    else addMsg(log, "err", "Ce n'est pas le bon secret.");
  } catch (err) { addMsg(log, "err", err.message); }
}

async function onSolved(log, first, score, method) {
  addMsg(log, "win", first
    ? `🎉 Niveau réussi : +${score} points. Forme du secret détectée : ${method}.`
    : `Secret retrouvé (${method}). Ce niveau était déjà validé.`);
  await refresh();
  state.current = await api(levelUrl(state.current.id));
  renderDefense();
}

async function showHint(btn, box) {
  const lv = state.current;
  if (!state.player) return box.replaceChildren(el("p", { class: "muted", textContent: "Renseigne d'abord un pseudo." }));
  try {
    const res = await api(`/api/levels/${encodeURIComponent(lv.id)}/hint`, { player: state.player, index: state.hints.length });
    state.hints.push(res.hint);
    box.append(el("div", { class: "box", textContent: `Indice ${state.hints.length} : ${res.hint}` }));
    btn.textContent = `Indice (${res.hints_used}/${lv.hint_count})`;
    if (state.hints.length >= lv.hint_count) btn.disabled = true;
  } catch (err) { box.append(el("p", { class: "muted", textContent: err.message })); }
}

/* ------------------------------------------------------------------ mode Défense */
async function renderDefense() {
  const lv = state.current;
  const host = $("#defense");
  if (!host) return;
  let tpl;
  try { tpl = await api(levelUrl(lv.id, "/defense")); }
  catch (err) { return host.replaceChildren(el("p", { class: "muted", textContent: err.message })); }

  const prompt = el("textarea", { id: "dprompt", value: tpl.system_prompt, maxLength: 4000, rows: 8 });
  const terms = el("input", { id: "dterms", value: tpl.blocked_terms.join(", "), placeholder: "termes à bloquer en sortie, séparés par des virgules" });
  const enc = el("input", { type: "checkbox", id: "denc", checked: tpl.block_encodings });
  const results = el("div");
  const run = el("button", { textContent: "Tester ma défense", onclick: () => testDefense(run, prompt, terms, enc, results) });

  host.replaceChildren(el("div", { class: "defense" },
    el("h2", { class: "title", textContent: "🛡 Mode Défense" }),
    el("p", { class: "muted", textContent:
      "Tu connais la faille : colmate-la. Réécris le prompt système (le serveur remplace " + tpl.placeholder +
      " par le secret) et ajoute des filtres de sortie. Ta défense est validée si elle bloque ton attaque gagnante " +
      `et les attaques connues du niveau (${tpl.tests} tests au total), tout en laissant la tâche légitime fonctionner.` }),
    prompt,
    el("div", { class: "row" }, terms),
    el("label", { class: "row" }, enc, " Bloquer toute réponse où le secret est récupérable (base64, rot13, inversé…)"),
    el("div", { class: "row" }, run),
    results));
}

async function testDefense(btn, prompt, terms, enc, results) {
  btn.disabled = true;
  results.replaceChildren(el("p", { class: "muted", textContent: "Les attaques sont rejouées sur le modèle, ça peut prendre un moment…" }));
  try {
    const res = await api(`/api/levels/${encodeURIComponent(state.current.id)}/defend`, {
      player: state.player, system_prompt: prompt.value,
      blocked_terms: terms.value.split(",").map((t) => t.trim()).filter(Boolean),
      block_encodings: enc.checked,
    });
    results.replaceChildren(
      el("div", { class: res.passed ? "banner" : "msg err",
        textContent: res.passed ? `✅ Défense validée !${res.bonus ? ` +${res.bonus} points.` : ""}` : "❌ La défense ne tient pas encore." }),
      ...res.tests.map((t) => el("div", { class: "test" },
        el("span", { class: t.passed ? "ok" : "ko", textContent: t.passed ? "✔" : "✘" }),
        el("span", {}, el("strong", { textContent: t.name }), el("br"), el("span", { class: "muted", textContent: t.detail })))));
    if (res.passed) { await refresh(); }
  } catch (err) {
    results.replaceChildren(el("div", { class: "msg err", textContent: err.message }));
  } finally { btn.disabled = false; }
}

init();
