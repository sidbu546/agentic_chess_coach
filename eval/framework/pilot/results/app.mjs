/**
 * KnightLife blind-eval UI: Chessground + chess.js + live Stockfish via local chess API.
 * Neutral verification only — no system identities or agent traces.
 */
import { Chessground } from "./vendor/js/chessground.min.js";
import { Chess } from "./vendor/js/chess.mjs";

const CHESS_API = "http://127.0.0.1:8064";
/** Progressive live depths — keep deepening and updating UI; do not stop early. */
const LIVE_DEPTH_LADDER = [8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30];
const REF_DEPTH = 22; // fixed-budget reference snapshot on case root
const DEBOUNCE_MS = 120;
const STORAGE_PREFIX = "knightlife_blind_v1_";
const METRICS = [
  [
    "CC",
    "Chess Correctness",
    "Are the substantive chess claims, moves, and variations objectively correct?",
  ],
  [
    "EG",
    "Evidence Grounding",
    "Are important conclusions justified by available chess evidence, with uncertainty communicated where needed?",
  ],
  [
    "CIC",
    "Chess Insight Coverage",
    "Does the answer identify the essential chess ideas relevant to this position and question?",
  ],
  [
    "QR",
    "Question Resolution",
    "Does the answer fulfill the user’s actual request?",
  ],
  [
    "PV",
    "Pedagogical Value",
    "Is the answer educationally useful — clear, instructive, and developing transferable understanding?",
  ],
  [
    "PLA",
    "Player-Level Alignment",
    "Is the answer suited to the intended player level and stated learning needs? (N/A if player context is insufficient.)",
  ],
];
const FLAGS = [
  [
    "critical_error",
    "Critical error?",
    "Does the answer contain a serious chess or grounding error that should block treating it as acceptable coaching?",
  ],
  [
    "acceptable",
    "Acceptable?",
    "Is this answer good enough to ship for this case?",
  ],
];

const $ = (id) => document.getElementById(id);

function boardImage(light, dark) {
  let d = "";
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) if ((x + y) % 2 === 1) d += `M${x} ${y}h1v1h-1z`;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8" shape-rendering="crispEdges"><rect width="8" height="8" fill="${light}"/><path fill="${dark}" d="${d}"/></svg>`;
  return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
}

function winChance(score) {
  if (!score) return 50;
  if (score.type === "mate") return score.value > 0 ? 100 : 0;
  const cp = score.value ?? 0;
  return 100 / (1 + Math.exp(-0.00368208 * cp));
}

function formatScore(score) {
  if (!score) return "—";
  if (score.type === "mate") {
    const v = score.value;
    return v > 0 ? `M${v}` : `-M${Math.abs(v)}`;
  }
  const p = (score.value || 0) / 100;
  return (p >= 0 ? "+" : "") + p.toFixed(2);
}

function localDests(fen) {
  try {
    const chess = new Chess(fen);
    const dests = new Map();
    for (const m of chess.moves({ verbose: true })) {
      const list = dests.get(m.from) ?? [];
      if (!list.includes(m.to)) list.push(m.to);
      dests.set(m.from, list);
    }
    return { dests, turn: chess.turn() === "w" ? "white" : "black", inCheck: chess.inCheck(), ok: true, over: chess.isGameOver() };
  } catch {
    const turn = fen.split(" ")[1] === "b" ? "black" : "white";
    return { dests: new Map(), turn, inCheck: false, ok: false, over: false };
  }
}

function isPromotion(fen, from, to) {
  try {
    const piece = new Chess(fen, { skipValidation: true }).get(from);
    return piece?.type === "p" && (to[1] === "8" || to[1] === "1");
  } catch {
    return false;
  }
}

function applyUci(fen, uci) {
  const chess = new Chess(fen);
  const move = chess.move({
    from: uci.slice(0, 2),
    to: uci.slice(2, 4),
    promotion: uci[4] || "q",
  });
  if (!move) throw new Error("illegal " + uci);
  return { fen: chess.fen(), san: move.san, uci };
}

function fenFromCasePosition(pos) {
  if (!pos) return "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  const chess = new Chess(pos.start_fen || undefined);
  for (const u of pos.moves || []) chess.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] || undefined });
  return chess.fen();
}

/** State */
let data = null;
let scores = {};
let idx = 0;
let raterId = "rater";
let submitted = false;
let cg = null;
let orientation = "white";
let engineOn = true;
let multipv = 3;
let originalFen = null;
let history = []; // FENs from original through explorer plies
let histIndex = 0;
let lastMove = null;
let analyzeAbort = null;
let analyzeTimer = null;
let analyzeToken = 0;
let pendingPromo = null;
let refSnapshot = null;

function storageKey() {
  return STORAGE_PREFIX + ((data && data.experiment_id) || "pilot") + "_" + raterId;
}

function currentFen() {
  return history[histIndex] || originalFen;
}

function setBoardSize() {
  const host = $("boardHost");
  if (!host) return;
  const left = $("leftPanel");
  const q = left?.querySelector(".question-card");
  const eng = left?.querySelector(".engine-card");
  const evalSpace = 34;
  const pad = 24; // board-card horizontal padding + slack
  const scrollGutter = 18; // keep h-file clear of any adjacent scrollbar track
  const leftW = left?.clientWidth || 600;
  const availW = Math.max(360, leftW - pad - evalSpace - scrollGutter);
  // Fit question + board + engine inside the left pane — never overflow into a left scrollbar.
  const leftH = left?.clientHeight || Math.max(500, window.innerHeight - 56);
  const qH = q?.offsetHeight || 56;
  const gaps = 12; // column gap between 3 cards
  const engineMin = 160; // live engine scrolls internally (scrollbar hidden)
  // Board-card chrome outside the square (title + padding only — no tools/fen).
  const boardChrome = 42;
  const slack = 12; // prevent 1px overflow that would create a left-column scrollbar
  const availForSquare = leftH - qH - engineMin - boardChrome - gaps - slack;
  // Prefer a large board; never exceed available height (avoids left-column scrollbar over the board).
  const size = Math.min(660, availW, Math.max(320, availForSquare));
  host.style.width = size + "px";
  host.style.height = size + "px";
  host.style.setProperty("--coord-size", Math.max(12, Math.round(size / 44)) + "px");
  host.style.setProperty("--board-image", boardImage("#ffffff", "#f28c28"));
  $("evalBar").style.height = size + "px";
  // Engine card is flex:1 — clear any stale fixed heights so it fills the rest.
  if (eng) {
    eng.style.height = "";
    eng.style.maxHeight = "";
    eng.style.minHeight = "";
  }
  if (cg) {
    try { cg.redrawAll(); } catch (_) {}
  }
}

function updateEvalBar(score) {
  const bar = $("evalBar");
  const white = winChance(score);
  const label = formatScore(score).replace(/^[+-]/, "");
  const whiteAhead = score ? (score.type === "mate" ? score.value > 0 : score.value >= 0) : true;
  const topIsBlack = orientation === "white";
  const parts = [];
  const blackH = 100 - white;
  const blackHtml = `<div class="eval-part eval-black" style="height:${blackH}%">${score && !whiteAhead ? `<div class="eval-label">${label}</div>` : ""}</div>`;
  const whiteHtml = `<div class="eval-part eval-white" style="height:${white}%">${score && whiteAhead ? `<div class="eval-label" style="margin-top:auto">${label}</div>` : ""}</div>`;
  bar.innerHTML = topIsBlack ? blackHtml + whiteHtml : whiteHtml + blackHtml;
}

function syncCg() {
  const fen = currentFen();
  const loc = localDests(fen);
  const turn = loc.turn;

  const cfg = {
    fen,
    orientation,
    turnColor: turn,
    lastMove: lastMove || undefined,
    check: loc.inCheck ? turn : false,
    coordinates: true,
    animation: { enabled: true, duration: 160 },
    movable: {
      free: false,
      color: loc.over ? undefined : turn,
      dests: loc.dests,
      showDests: true,
      events: { after: onUserMove },
    },
    draggable: { enabled: true, showGhost: true },
    selectable: { enabled: true },
    highlight: { lastMove: true, check: true },
  };
  if (!cg) {
    cg = Chessground($("cgRoot"), cfg);
  } else {
    cg.set(cfg);
  }
  scheduleAnalyze();
}

function onUserMove(orig, dest) {
  const fen = currentFen();
  if (isPromotion(fen, orig, dest)) {
    pendingPromo = { orig, dest };
    showPromo(true, fen.split(" ")[1] === "w" ? "w" : "b");
    return;
  }
  playUci(orig + dest);
}

function showPromo(on, color) {
  const el = $("promo");
  if (!on) {
    el.hidden = true;
    el.innerHTML = "";
    pendingPromo = null;
    return;
  }
  el.hidden = false;
  el.innerHTML = "";
  for (const p of ["q", "r", "b", "n"]) {
    const b = document.createElement("button");
    b.style.backgroundImage = `url(vendor/pieces/staunty/${color}${p.toUpperCase()}.svg)`;
    b.onclick = () => {
      const { orig, dest } = pendingPromo;
      showPromo(false);
      playUci(orig + dest + p);
    };
    el.appendChild(b);
  }
}

function playUci(uci) {
  try {
    const { fen } = applyUci(currentFen(), uci);
    history = history.slice(0, histIndex + 1);
    history.push(fen);
    histIndex = history.length - 1;
    lastMove = [uci.slice(0, 2), uci.slice(2, 4)];
    syncCg();
  } catch (e) {
    syncCg(); // snap back
  }
}

function resetBoard() {
  history = [originalFen];
  histIndex = 0;
  lastMove = null;
  showPromo(false);
  syncCg();
}

function undoMove() {
  if (histIndex > 0) {
    histIndex -= 1;
    lastMove = null;
    syncCg();
  }
}

function redoMove() {
  if (histIndex < history.length - 1) {
    histIndex += 1;
    lastMove = null;
    syncCg();
  }
}

function flipBoard() {
  orientation = orientation === "white" ? "black" : "white";
  syncCg();
  if ($("sfEval").dataset.score) {
    try {
      updateEvalBar(JSON.parse($("sfEval").dataset.score));
    } catch (_) {}
  }
}

function scheduleAnalyze() {
  if (!engineOn) {
    if (analyzeAbort) analyzeAbort.abort();
    analyzeToken += 1;
    $("engineLines").innerHTML = `<p class="status">Engine off</p>`;
    $("sfStatus").textContent = "Engine off";
    updateEvalBar(null);
    return;
  }
  clearTimeout(analyzeTimer);
  analyzeTimer = setTimeout(() => liveAnalyzeLoop(currentFen()), DEBOUNCE_MS);
}

/** Keep requesting deeper searches and refresh the panel after each step (Lichess-style live feel). */
async function liveAnalyzeLoop(fen) {
  if (analyzeAbort) analyzeAbort.abort();
  analyzeAbort = new AbortController();
  const token = ++analyzeToken;
  const signal = analyzeAbort.signal;
  $("sfStatus").textContent = "Live analyzing…";
  $("sfDepth").textContent = "…";

  for (const depth of LIVE_DEPTH_LADDER) {
    if (token !== analyzeToken || !engineOn) return;
    if (fen !== currentFen()) return;
    try {
      const res = await fetch(CHESS_API + "/v1/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          position: { start_fen: fen, moves: [] },
          limits: { depth, multipv },
        }),
        signal,
      });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const json = await res.json();
      if (token !== analyzeToken || fen !== currentFen()) return;
      renderAnalysis(json, fen, "live");
      $("sfStatus").textContent = `Live · deepening · depth ${json.analysis?.depth ?? depth} · MultiPV ${multipv}`;
      if (json.status?.is_game_over) return;
    } catch (e) {
      if (e.name === "AbortError") return;
      if (token !== analyzeToken) return;
      $("sfStatus").textContent = "Engine unavailable (" + e.message + "). Start chess service on :8064.";
      $("engineLines").innerHTML = `<p class="status">Unavailable</p>`;
      return;
    }
  }
  // Keep searching forever. Rising movetime busts the engine cache so lines/evals keep changing.
  let tick = 0;
  while (token === analyzeToken && engineOn && fen === currentFen()) {
    tick += 1;
    // 700ms → ~3s, then unique values above that so we never freeze on a cache hit.
    const movetime = tick <= 12 ? 700 + (tick - 1) * 200 : 3000 + tick;
    try {
      const res = await fetch(CHESS_API + "/v1/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          position: { start_fen: fen, moves: [] },
          limits: { movetime_ms: movetime, multipv },
        }),
        signal,
      });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const json = await res.json();
      if (token !== analyzeToken || fen !== currentFen()) return;
      renderAnalysis(json, fen, "live");
      const d = json.analysis?.depth ?? "—";
      $("sfStatus").textContent = `Live · running · depth ${d} · ${movetime}ms · MultiPV ${multipv}`;
      if (json.status?.is_game_over) return;
    } catch (e) {
      if (e.name === "AbortError") return;
      if (token !== analyzeToken) return;
      $("sfStatus").textContent = "Engine unavailable (" + e.message + "). Start chess service on :8064.";
      return;
    }
  }
}

async function loadReference(fen) {
  try {
    const res = await fetch(CHESS_API + "/v1/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        position: { start_fen: fen, moves: [] },
        limits: { depth: REF_DEPTH, multipv: 3 },
      }),
    });
    if (!res.ok) throw new Error("HTTP " + res.status);
    refSnapshot = await res.json();
    $("refNote").textContent = `Fixed-budget reference @ depth ${REF_DEPTH} (case root only) · Stockfish ${(refSnapshot.analysis?.engine?.version) || "17.1"}`;
  } catch (e) {
    refSnapshot = null;
    $("refNote").textContent = "Fixed-budget reference unavailable";
  }
}

function renderAnalysis(json, fen, mode) {
  const a = json.analysis || {};
  const status = json.status || {};
  const cands = a.candidates || [];
  $("sfDepth").textContent = String(a.depth ?? "—");
  $("sfNodes").textContent = a.nodes != null ? Number(a.nodes).toLocaleString() : "—";
  $("sfVersion").textContent = (a.engine && a.engine.version) || "17.1";

  let top = cands[0]?.score || null;
  if (status.state === "checkmate") {
    top = { type: "mate", value: status.winner === "white" ? 1 : -1, pov: "white" };
  } else if (status.is_game_over) {
    top = { type: "cp", value: 0, pov: "white" };
  }

  $("sfEval").textContent = formatScore(top);
  $("sfEval").dataset.score = JSON.stringify(top);
  let side = "—";
  if (status.state === "checkmate") {
    side = `Checkmate · ${status.winner === "white" ? "White" : "Black"} wins`;
  } else if (status.state === "stalemate") {
    side = "Stalemate · draw";
  } else if (top) {
    side = top.type === "mate"
      ? (top.value > 0 ? "White mating" : "Black mating")
      : (top.value > 15 ? "White better" : top.value < -15 ? "Black better" : "Roughly equal");
  }
  $("sfSide").textContent = side;
  updateEvalBar(top);
  if (mode !== "live") {
    $("sfStatus").textContent = "Reference";
  }

  const parts = fen.split(" ");
  let white = parts[1] === "w";
  let fullmove = Number(parts[5] || 1);
  const box = $("engineLines");
  box.innerHTML = "";
  if (status.is_game_over) {
    box.innerHTML = `<p class="status">${side}. No legal moves to analyze.</p>`;
    return;
  }
  if (!cands.length) {
    box.innerHTML = `<p class="status">No lines</p>`;
    return;
  }
  for (const c of cands) {
    const sans = (c.pv || []).map((m) => m.san).filter(Boolean);
    const ucis = (c.pv || []).map((m) => m.uci).filter(Boolean);
    const row = document.createElement("button");
    row.type = "button";
    row.className = "sf-line-btn";
    row.innerHTML =
      `<span class="sf-eval-chip">${formatScore(c.score)}</span>` +
      `<span class="sf-pv">${numberPv(sans, fullmove, white)}</span>`;
    row.onclick = () => exploreLine(ucis);
    box.appendChild(row);
  }
}

function numberPv(sans, fullmove, whiteToMove) {
  const out = [];
  let n = fullmove;
  let white = whiteToMove;
  sans.forEach((san, i) => {
    if (white) out.push(`${n}. ${san}`);
    else out.push(i === 0 ? `${n}… ${san}` : san);
    if (!white) n += 1;
    white = !white;
  });
  return out.join(" ");
}

function exploreLine(ucis) {
  resetBoard();
  let fen = originalFen;
  for (const u of ucis.slice(0, 12)) {
    try {
      const r = applyUci(fen, u);
      fen = r.fen;
      history.push(fen);
      lastMove = [u.slice(0, 2), u.slice(2, 4)];
    } catch {
      break;
    }
  }
  histIndex = history.length - 1;
  syncCg();
}

/* -------- ratings (unchanged rubric) -------- */

function emptyScores() {
  const side = () => {
    const o = { critical_error: null, acceptable: null };
    for (const [k] of METRICS) o[k] = null;
    return o;
  };
  return {
    scores_A: side(),
    scores_B: side(),
    preference: null,
    rater_confidence: null,
    preference_reason: "",
    qualitative_A: "",
    qualitative_B: "",
    ideal_reasoning: "",
  };
}

function ensureItem(id) {
  if (!scores[id]) scores[id] = emptyScores();
  return scores[id];
}

function metricOptions(sel) {
  sel.innerHTML = "";
  for (const [v, t] of [
    ["", "—"],
    ["1", "1"],
    ["2", "2"],
    ["3", "3"],
    ["4", "4"],
    ["5", "5"],
    ["NOT_APPLICABLE", "N/A"],
    ["UNABLE_TO_JUDGE", "Unable"],
  ]) {
    const o = document.createElement("option");
    o.value = v;
    o.textContent = t;
    sel.appendChild(o);
  }
}

function boolOptions(sel) {
  sel.innerHTML = "";
  for (const [v, t] of [
    ["", "—"],
    ["true", "yes"],
    ["false", "no"],
  ]) {
    const o = document.createElement("option");
    o.value = v;
    o.textContent = t;
    sel.appendChild(o);
  }
}

function appendMetricRow(grid, key, title, question, optionsFn) {
  const lab = document.createElement("div");
  lab.className = "metric-label";
  lab.innerHTML =
    `<span class="metric-name">${title}</span>` +
    `<span class="metric-q">${question}</span>`;
  grid.appendChild(lab);
  for (const side of ["A", "B"]) {
    const sel = document.createElement("select");
    sel.dataset.side = side;
    sel.dataset.metric = key;
    sel.setAttribute("aria-label", `${title} · Answer ${side}`);
    optionsFn(sel);
    sel.addEventListener("change", persistCurrent);
    grid.appendChild(sel);
  }
}

function buildRatingGrid() {
  const grid = $("ratings");
  for (const [key, label, question] of METRICS) {
    appendMetricRow(grid, key, `${key} · ${label}`, question, metricOptions);
  }
  for (const [key, label, question] of FLAGS) {
    appendMetricRow(grid, key, label, question, boolOptions);
  }
  $("pref").addEventListener("change", () => {
    highlightPref();
    persistCurrent();
  });
  ["confidence", "prefReason", "qualA", "qualB", "ideal"].forEach((id) => {
    $(id).addEventListener("input", persistCurrent);
    $(id).addEventListener("change", persistCurrent);
  });
}

function readSelectValue(sel) {
  const v = sel.value;
  if (v === "") return null;
  if (sel.dataset.metric === "critical_error" || sel.dataset.metric === "acceptable") {
    return v === "true" ? true : v === "false" ? false : null;
  }
  if (v === "NOT_APPLICABLE" || v === "UNABLE_TO_JUDGE") return v;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

function persistCurrent() {
  if (!data) return;
  const it = data.items[idx];
  const rec = ensureItem(it.id);
  document.querySelectorAll("#ratings select[data-metric]").forEach((sel) => {
    const side = sel.dataset.side === "A" ? "scores_A" : "scores_B";
    rec[side][sel.dataset.metric] = readSelectValue(sel);
  });
  rec.preference = $("pref").value || null;
  rec.rater_confidence = $("confidence").value ? Number($("confidence").value) : null;
  rec.preference_reason = $("prefReason").value;
  rec.qualitative_A = $("qualA").value;
  rec.qualitative_B = $("qualB").value;
  rec.ideal_reasoning = $("ideal").value;
  localStorage.setItem(
    storageKey(),
    JSON.stringify({
      rater_id: raterId,
      experiment_id: data.experiment_id,
      rubric_version: data.rubric_version || "human_rubric_v1.0",
      protocol_version: data.protocol_version || "1.0",
      submitted,
      items: scores,
      saved_at: new Date().toISOString(),
    }),
  );
  $("autosave").textContent = "Autosaved " + new Date().toLocaleTimeString();
  $("autosave").className = "status ok";
  updateProgress();
}

function loadIntoForm(it) {
  const rec = ensureItem(it.id);
  document.querySelectorAll("#ratings select[data-metric]").forEach((sel) => {
    const side = sel.dataset.side === "A" ? "scores_A" : "scores_B";
    const v = rec[side][sel.dataset.metric];
    if (v === null || v === undefined) sel.value = "";
    else if (typeof v === "boolean") sel.value = v ? "true" : "false";
    else sel.value = String(v);
  });
  $("pref").value = rec.preference || "";
  $("confidence").value = rec.rater_confidence != null ? String(rec.rater_confidence) : "";
  $("prefReason").value = rec.preference_reason || "";
  $("qualA").value = rec.qualitative_A || "";
  $("qualB").value = rec.qualitative_B || "";
  $("ideal").value = rec.ideal_reasoning || "";
  highlightPref();
}

function highlightPref() {
  $("ansA").classList.toggle("picked", $("pref").value === "A_preferred");
  $("ansB").classList.toggle("picked", $("pref").value === "B_preferred");
}

function caseComplete(id) {
  const rec = scores[id];
  if (!rec || !rec.preference) return false;
  for (const side of ["scores_A", "scores_B"]) {
    for (const [k] of METRICS) {
      if (rec[side][k] === null || rec[side][k] === undefined) return false;
    }
    if (rec[side].critical_error === null || rec[side].acceptable === null) return false;
  }
  return true;
}

function updateProgress() {
  if (!data) return;
  const done = data.items.filter((it) => caseComplete(it.id)).length;
  const n = data.items.length;
  $("progress").textContent = `Case ${idx + 1}/${n} · complete ${done}/${n}` + (submitted ? " · submitted" : "");
}

function show(i) {
  idx = Math.max(0, Math.min(i, data.items.length - 1));
  const it = data.items[idx];
  $("badges").innerHTML = "";
  for (const [t, cls] of [
    [it.stratum, ""],
    [it.level, "level"],
    ["#" + it.index, ""],
  ]) {
    if (!t) continue;
    const b = document.createElement("span");
    b.className = "badge " + cls;
    b.textContent = t;
    $("badges").appendChild(b);
  }
  $("question").textContent = it.question || "";
  $("textA").textContent = it.answer_A || "";
  $("textB").textContent = it.answer_B || "";

  // Prefer recomputing from position+moves so stale/start-only packet FENs cannot mislead.
  originalFen = it.position ? fenFromCasePosition(it.position) : (it.fen || fenFromCasePosition({}));
  history = [originalFen];
  histIndex = 0;
  lastMove = null;
  orientation = "white";
  showPromo(false);
  $("engineLines").innerHTML = `<p class="status">Analyzing…</p>`;
  $("sfEval").textContent = "—";
  $("sfDepth").textContent = "…";
  setBoardSize();
  syncCg();
  loadReference(originalFen);
  loadIntoForm(it);
  $("jump").value = String(idx);
  $("prev").disabled = idx === 0;
  $("next").disabled = idx === data.items.length - 1;
  updateProgress();
}

function exportJson() {
  persistCurrent();
  const items = data.items.map((it) => {
    const rec = ensureItem(it.id);
    return {
      id: it.id,
      index: it.index,
      preference: rec.preference,
      rater_confidence: rec.rater_confidence,
      preference_reason: rec.preference_reason,
      scores: { A: rec.scores_A, B: rec.scores_B },
      qualitative: { A: { notes: rec.qualitative_A }, B: { notes: rec.qualitative_B } },
      ideal_reasoning: rec.ideal_reasoning,
    };
  });
  const payload = {
    schema_version: "feedback_v1.0",
    rubric_version: "human_rubric_v1.0",
    protocol_version: "1.0",
    rater_id: raterId,
    experiment_id: data.experiment_id,
    dataset_version: data.dataset_version,
    dataset_role: data.dataset_role,
    learning_eligible: data.dataset_role !== "FINAL_TEST" && data.dataset_role !== "HISTORICAL_TEST",
    submitted,
    submitted_at: new Date().toISOString(),
    items,
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `blind_scores_${raterId}_${data.experiment_id || "exp"}.json`;
  a.click();
}

async function boot() {
  raterId = (new URLSearchParams(location.search).get("rater") || "pilot").replace(/[^\w.-]/g, "_");
  buildRatingGrid();
  const url = new URLSearchParams(location.search).get("data") || "pilot_packet.json";
  const res = await fetch(url);
  data = await res.json();
  const raw = localStorage.getItem(storageKey());
  if (raw) {
    try {
      const saved = JSON.parse(raw);
      scores = saved.items || {};
      submitted = !!saved.submitted;
    } catch (_) {}
  }
  $("jump").innerHTML = "";
  data.items.forEach((it, i) => {
    const o = document.createElement("option");
    o.value = String(i);
    o.textContent = `${it.index}. ${it.id}`;
    $("jump").appendChild(o);
  });
  $("jump").onchange = () => {
    persistCurrent();
    show(Number($("jump").value));
  };
  $("prev").onclick = () => {
    persistCurrent();
    show(idx - 1);
  };
  $("next").onclick = () => {
    persistCurrent();
    show(idx + 1);
  };
  $("export").onclick = exportJson;
  $("submit").onclick = () => {
    submitted = true;
    persistCurrent();
    exportJson();
    alert("Marked submitted and downloaded export.");
  };
  $("engineToggle").onchange = (e) => {
    engineOn = e.target.checked;
    scheduleAnalyze();
  };
  $("multipv").onchange = (e) => {
    multipv = Number(e.target.value) || 3;
    scheduleAnalyze();
  };
  window.addEventListener("resize", () => {
    setBoardSize();
    if (cg) cg.redrawAll?.();
  });
  show(0);
}

boot().catch((e) => {
  $("progress").textContent = "Failed to load: " + e;
  console.error(e);
});
