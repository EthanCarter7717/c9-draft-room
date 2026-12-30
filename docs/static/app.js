const $ = (s) => document.querySelector(s);
const pct = (x) => (x == null ? "–" : Math.round(x * 100) + "%");
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const state = {
  ourTeam: "Cloud9",
  opponent: "",
  scout: null,
  board: { actions: [], previous: [], game: 1, side: "blue", fearless: true, last: null },
};

async function api(path, opts) {
  const r = await fetch(path, opts);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}

function filters() {
  const p = new URLSearchParams();
  if ($("#since").value) p.set("since", $("#since").value);
  if ($("#patches").value) p.set("patches", $("#patches").value);
  return p;
}

function table(el, rows, cols) {
  if (!rows || !rows.length) { el.innerHTML = '<tr><td class="muted">No data</td></tr>'; return; }
  const head = "<tr>" + cols.map((c) => `<th class="${c.num ? "num" : ""}">${c.label}</th>`).join("") + "</tr>";
  const body = rows.map((r) => "<tr>" + cols.map((c) => `<td class="${c.num ? "num" : ""}">${c.fmt ? c.fmt(r) : esc(r[c.key])}</td>`).join("") + "</tr>").join("");
  el.innerHTML = head + body;
}
const bar = (v) => `<div class="bar"><div style="width:${Math.round((v || 0) * 100)}%"></div></div>`;

async function loadTeams() {
  const teams = await api("/api/teams?limit=2000");
  $("#teamList").innerHTML = teams.map((t) => `<option value="${esc(t.team)}">${t.games} games</option>`).join("");
  const ours = ["Cloud9", ...teams.map((t) => t.team).filter((t) => t !== "Cloud9")];
  $("#ourTeam").innerHTML = ours.map((t) => `<option>${esc(t)}</option>`).join("");
}

async function scout() {
  const opp = $("#oppSearch").value.trim();
  if (!opp) return;
  state.ourTeam = $("#ourTeam").value || "Cloud9";
  const p = filters(); p.set("team", opp);
  let s;
  try { s = await api("/api/scout?" + p.toString()); } catch (e) { alert(e.message); return; }
  state.scout = s; state.opponent = s.team;
  $("#reportLink").href = "/report?opponent=" + encodeURIComponent(s.team) + "&team=" + encodeURIComponent(state.ourTeam) + ($("#since").value ? "&since=" + $("#since").value : "");
  $("#oppSearch").value = s.team;
  document.querySelectorAll(".oppName").forEach((e) => (e.textContent = s.team));
  document.querySelectorAll(".ourName").forEach((e) => (e.textContent = state.ourTeam));
  renderSummary(s);
  renderScout(s);
  renderFearless(s);
  const ip = filters(); ip.set("opponent", s.team); ip.set("team", state.ourTeam);
  const ins = await api("/api/insights?" + ip.toString());
  $("#insights").innerHTML = ins.insights.map((i) => `<div class="insight ${esc(i.kind || "")}"><h4>${esc(i.title)}</h4><div>${esc(i.detail)}</div><div class="muted small">sample: ${i.sample} games</div></div>`).join("");
  const hp = filters(); hp.set("opponent", s.team); hp.set("team", state.ourTeam);
  renderH2H(await api("/api/h2h?" + hp.toString()));
  state.board.actions = [];
  await refreshBoard();
}

function renderSummary(s) {
  $("#summary").innerHTML = [
    ["Opponent", s.team],
    ["Games / series", `${s.games} / ${s.series}`],
    ["Win rate", pct(s.win_rate)],
    ["Blue side", `${pct(s.sides.blue.win_rate)} (${s.sides.blue.games})`],
    ["Red side", `${pct(s.sides.red.win_rate)} (${s.sides.red.games})`],
    ["Date range", `${s.date_range[0] || "–"} → ${s.date_range[1] || "–"}`],
  ].map(([l, v]) => `<div class="kpi"><div class="v">${esc(v)}</div><div class="l">${esc(l)}</div></div>`).join("");
}

const champCols = (withWr) => [
  { label: "Champion", key: "champion" },
  ...(withWr ? [{ label: "Role", key: "role" }] : []),
  { label: "Games", key: "count", num: true },
  { label: "Rate", num: true, fmt: (r) => pct(r.rate) },
  { label: "", fmt: (r) => bar(r.rate) },
  ...(withWr ? [{ label: "Win%", num: true, fmt: (r) => `${pct(r.win_rate)} (${r.wins}/${r.count})` }] : []),
];

function renderScout(s) {
  table($("#picks"), s.picks.slice(0, 15), champCols(true));
  table($("#tbans"), s.targeted_bans.slice(0, 10), champCols(false));
  table($("#obans"), s.own_bans.slice(0, 10), champCols(false));
  table($("#first"), s.blue_side_picks, champCols(false));
  $("#roles").innerHTML = Object.entries(s.role_pools).map(([role, list]) =>
    `<div class="role"><h4>${role}</h4>${list.map((c) => `<div>${esc(c.champion)} <span class="muted">${c.count}</span></div>`).join("")}</div>`).join("");
  $("#recent").innerHTML = s.recent_series.map((se) => `<div class="series"><b>${esc(se.date)}</b> vs ${esc(se.opponent)} · ${esc(se.score)} <span class="muted small">${esc(se.tournament)}</span>` +
    se.games.map((g) => `<div class="g">G${g.game_number} <span class="${g.won ? "win" : "loss"}">${g.won ? "W" : "L"}</span> ${g.side || ""}: ${g.picks.map(esc).join(", ")} <span class="muted">| bans: ${g.bans.map(esc).join(", ")}</span></div>`).join("") + "</div>").join("");
}

function renderFearless(s) {
  const f = s.fearless;
  $("#fearlessStats").innerHTML = ["1", "2", "3+"].map((b) => `<div class="kpi"><div class="v">${pct(f[b].win_rate)}</div><div class="l">Game ${b} win rate · ${f[b].games} games</div></div>`).join("");
  $("#byGame").innerHTML = ["1", "2", "3+"].map((b) => {
    const d = s.picks_by_game_number[b];
    return `<div class="card"><h3>Game ${b} picks <span class="muted">${d.games} games</span></h3><table>${d.top.map((r) => `<tr><td>${esc(r.champion)}</td><td class="num">${r.count}</td><td class="num">${pct(r.rate)}</td><td>${bar(r.rate)}</td></tr>`).join("") || '<tr><td class="muted">No games</td></tr>'}</table></div>`;
  }).join("");
  table($("#laterPicks"), f.later_game_top_picks, [{ label: "Champion", key: "champion" }, { label: "Picks", key: "count", num: true }]);
}

function renderH2H(h) {
  if (!h.games) { $("#h2h").innerHTML = `<p class="muted">No games between ${esc(h.team)} and ${esc(h.opponent)} in this window.</p>`; return; }
  $("#h2h").innerHTML = `<div class="kpis"><div class="kpi"><div class="v">${h.wins}-${h.games - h.wins}</div><div class="l">${esc(h.team)} game record</div></div></div>
    <p>${esc(h.opponent)} picks in these games: ${h.opponent_picks.map((c) => `<span class="chip">${esc(c.champion)} ${c.count}</span>`).join("")}</p>
    <p>${esc(h.team)} bans in these games: ${h.our_bans.map((c) => `<span class="chip ban">${esc(c.champion)} ${c.count}</span>`).join("")}</p>` +
    h.series.map((se) => `<div class="series"><b>${esc(se.date)}</b> · ${esc(se.score)} <span class="muted small">${esc(se.tournament)}</span>` +
      se.games.map((g) => `<div class="g">G${g.game_number} <span class="${g.won ? "win" : "loss"}">${g.won ? "W" : "L"}</span>: ${esc(h.team)} ${g.picks.map(esc).join(", ")} vs ${g.opp_picks.map(esc).join(", ")}</div>`).join("") + "</div>").join("");
}

// ---------------- draft board ----------------
const ORDER = [["B","ban"],["R","ban"],["B","ban"],["R","ban"],["B","ban"],["R","ban"],["B","pick"],["R","pick"],["R","pick"],["B","pick"],["B","pick"],["R","pick"],["R","ban"],["B","ban"],["R","ban"],["B","ban"],["R","pick"],["B","pick"],["B","pick"],["R","pick"]];

function previousGames() {
  const out = [];
  document.querySelectorAll("#prevGames .prev-row").forEach((row) => {
    const our = row.querySelector(".pg-our").value.split(",").map((s) => s.trim()).filter(Boolean);
    const opp = row.querySelector(".pg-opp").value.split(",").map((s) => s.trim()).filter(Boolean);
    out.push({ our, opp });
  });
  return out;
}

function renderPrevInputs() {
  const n = state.board.game - 1;
  const box = $("#prevGames");
  if (n <= 0) { box.innerHTML = '<span class="muted">Game 1: no Fearless locks yet. For later games, enter the picks from earlier games of the series.</span>'; return; }
  let html = "<b>Earlier games in this series</b> <span class=\"muted small\">(comma-separated champions; used for Fearless locks)</span>";
  for (let i = 1; i <= n; i++) {
    const prev = state.board.previous[i - 1] || { our: [], opp: [] };
    html += `<div class="prev-row"><span>Game ${i}</span><input class="pg-our" placeholder="${esc(state.ourTeam)} picks" value="${esc(prev.our.join(", "))}"><input class="pg-opp" placeholder="${esc(state.opponent)} picks" value="${esc(prev.opp.join(", "))}"></div>`;
  }
  box.innerHTML = html;
  box.querySelectorAll("input").forEach((inp) => inp.addEventListener("change", () => { state.board.previous = previousGames(); refreshBoard(); }));
}

async function refreshBoard() {
  if (!state.opponent) return;
  const b = state.board;
  const res = await api("/api/draft", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
    opponent: state.opponent, our_team: state.ourTeam, our_side: b.side, game_number: b.game,
    previous_games: b.previous.slice(0, b.game - 1), actions: b.actions, fearless: b.fearless, since: $("#since").value || null,
  })});
  b.last = res;
  renderBoard(res);
}

function renderBoard(r) {
  const clock = r.on_clock;
  $("#clock").textContent = clock ? `Action ${clock.n}/20 · ${clock.team} to ${clock.type}${clock.ours ? " (us)" : ""}` : "Draft complete";
  const ourIsBlue = r.our_side === "blue";
  $("#timeline").innerHTML = ORDER.map(([side, kind], i) => {
    const a = r.timeline[i];
    const team = (side === "B") === ourIsBlue ? r.our_team : r.opponent;
    return `<div class="tl ${side === "B" ? "blue" : "red"} ${clock && clock.n === i + 1 ? "next" : ""}"><span class="muted">${i + 1}. ${esc(team)} ${kind}</span><span class="${a ? "" : "empty"}">${a ? esc(a.champion) : "—"}</span></div>`;
  }).join("");
  $("#champList").innerHTML = r.available_champions.map((c) => `<option value="${esc(c)}">`).join("");
  $("#locked").innerHTML = r.fearless_locked.length ? `<span class="muted">Fearless locked (${r.fearless_locked.length}):</span> ` + r.fearless_locked.map((c) => `<span class="chip locked">${esc(c)}</span>`).join("") : "";
  const wp = r.win_probability.our_win_probability;
  $("#wpFill").style.width = Math.round(wp * 100) + "%";
  $("#wpText").textContent = `${r.our_team} ${pct(wp)} · ${r.opponent} ${pct(1 - wp)}`;
  const c = r.win_probability.components;
  $("#wpParts").textContent = `log-odds: Elo/team strength ${c.team_strength_logodds}, side ${c.side_logodds}, draft ${c.draft_logodds} (Elo ${r.our_team} ${c.our_elo} vs ${r.opponent} ${c.opp_elo}).`;
  $("#wpModel").textContent = r.win_probability.note || "";
  renderRoleState(r);
  const oursTurn = clock && clock.ours;
  if (clock && clock.type === "ban" && oursTurn) {
    $("#recTitle").textContent = "Suggested bans";
    table($("#recs"), r.ban_recommendations, [
      { label: "Champion", key: "champion" }, { label: "Why", fmt: (x) => esc(x.reason) },
      { label: "Targeted bans", num: true, fmt: (x) => pct(x.targeted_ban_rate) },
      { label: "", fmt: (x) => `<button data-champ="${esc(x.champion)}" class="use">Use</button>` }]);
  } else if (clock && clock.type === "pick" && oursTurn) {
    const rr = r.role_recommendations || { recommendations: [], open_roles: [] };
    $("#recTitle").textContent = `Suggested picks for open roles: ${rr.open_roles.join(", ") || "none"}`;
    renderRoleRecs($("#recs"), rr, true);
  } else if (clock && clock.type === "pick" && !oursTurn) {
    const rr = r.opponent_role_recommendations || { recommendations: [], open_roles: [] };
    $("#recTitle").textContent = `${r.opponent} likely picks for their open roles: ${rr.open_roles.join(", ") || "none"}`;
    renderRoleRecs($("#recs"), rr, false);
  } else if (!clock) {
    $("#recTitle").textContent = "Draft complete";
    $("#recs").innerHTML = `<tr><td class="muted">All 20 actions are in. ${esc(r.our_team)} win probability: ${pct(wp)}.</td></tr>`;
  } else {
    $("#recTitle").textContent = "Opponent threats still available (likely targets)";
    table($("#recs"), r.ban_recommendations, [
      { label: "Champion", key: "champion" }, { label: "Why", fmt: (x) => esc(x.reason) },
      { label: "Pick rate", num: true, fmt: (x) => pct(x.opp_pick_rate) }]);
  }
  document.querySelectorAll("#recs .use").forEach((btn) => btn.addEventListener("click", () => addChampion(btn.dataset.champ)));
}

function addChampion(name) {
  name = (name || "").trim();
  if (!name || !state.board.last) return;
  const avail = state.board.last.available_champions;
  const match = avail.find((c) => c.toLowerCase() === name.toLowerCase());
  if (!match) {
    const locked = state.board.last.fearless_locked.find((c) => c.toLowerCase() === name.toLowerCase());
    alert(locked ? `${locked} is locked by Fearless rules (picked earlier in the series).` : `${name} is not available (already picked/banned or unknown).`);
    return;
  }
  if (state.board.actions.length >= 20) return;
  state.board.actions.push({ champion: match });
  $("#champInput").value = "";
  refreshBoard();
}


const ROLE_LIST = ["Top", "Jungle", "Mid", "Bot", "Support"];

function renderRoleState(r) {
  const rs = r.roles;
  if (!rs) { $("#roleState").innerHTML = ""; return; }
  const side = (label, st) => `<div class="side"><b>${esc(label)}</b>` + ROLE_LIST.map((role) => {
    const champ = st.by_role[role];
    return champ ? `<span class="role-pill filled" title="${esc(champ)}">${role}: ${esc(champ)}</span>` : `<span class="role-pill open">${role}: open</span>`;
  }).join("") + "</div>";
  $("#roleState").innerHTML = side(r.our_team, rs.ours) + side(r.opponent, rs.opponent);
}

function evidence(x) {
  const parts = [];
  parts.push(`<span class="comp">comfort ${x.our_picks}/${x.team_games}${x.our_picks ? ` · ${pct(x.our_win_rate)}` : ""}</span>`);
  parts.push(`<span class="comp">meta ${x.meta_picks} picks${x.meta_picks ? ` · ${pct(x.meta_win_rate)}` : ""}</span>`);
  const lane = (x.matchups || []).filter((m) => m.same_role && m.lane_games);
  if (lane.length) {
    const m = lane.sort((a, b) => b.lane_games - a.lane_games)[0];
    parts.push(`<span class="comp">lane vs ${esc(m.enemy)} ${m.lane_wins}/${m.lane_games} wins</span>`);
  } else if ((x.matchups || []).length) {
    const n = x.matchups.reduce((a, m) => a + m.games, 0), w = x.matchups.reduce((a, m) => a + m.wins, 0);
    parts.push(`<span class="comp">vs enemy picks ${w}/${n}</span>`);
  }
  if ((x.synergies || []).length) {
    const n = x.synergies.reduce((a, m) => a + m.games, 0), w = x.synergies.reduce((a, m) => a + m.wins, 0);
    parts.push(`<span class="comp">with allies ${w}/${n}</span>`);
  }
  return parts.join("");
}

function renderRoleRecs(el, rr, ours) {
  const roles = rr.open_roles || [];
  if (!roles.length) { el.innerHTML = '<tr><td class="muted">All five roles are filled.</td></tr>'; return; }
  let html = `<tr><th>Champion</th><th>Role</th><th class="num">Score</th><th>Evidence (sample sizes)</th>${ours ? "<th></th>" : ""}</tr>`;
  for (const role of roles) {
    const rows = (rr.by_role && rr.by_role[role]) || [];
    html += `<tr class="role-group"><td colspan="${ours ? 5 : 4}">${esc(role)}</td></tr>`;
    if (!rows.length) { html += `<tr><td colspan="5" class="muted">No candidates</td></tr>`; continue; }
    for (const x of rows.slice(0, 3)) {
      const counterHere = (x.matchups || []).some((m) => m.same_role && m.lane_games && m.enemy_role === role);
      html += `<tr><td>${esc(x.champion)}${counterHere ? ' <span class="chip">counter</span>' : ""}</td><td>${esc(role)}${x.fits_open_roles.length > 1 ? ` <span class="muted small">flex: ${esc(x.fits_open_roles.join("/"))}</span>` : ""}</td><td class="num">${x.score.toFixed(3)}</td><td class="ev">${evidence(x)}</td>${ours ? `<td><button data-champ="${esc(x.champion)}" class="use">Use</button></td>` : ""}</tr>`;
    }
  }
  el.innerHTML = html;
}

async function loadModel() {
  const m = await api("/api/model");
  const sp = m.split, tm = m.test_metrics;
  $("#modelSummary").textContent = `${m.model_type}. Trained on ${sp.train.games.toLocaleString()} games (${sp.train.from} → ${sp.train.to}); tested out-of-sample on ${sp.test.games.toLocaleString()} games (${sp.test.from} → ${sp.test.to}). Elo K=${m.hyperparameters.elo_k}, L2=${m.hyperparameters.l2}, chosen on validation games ${sp.validation_for_tuning.from} → ${sp.validation_for_tuning.to}.`;
  const base = m.baselines_test.constant_train_blue_win_rate, elo = m.baselines_test.side_plus_elo_only;
  table($("#modelTable"), [
    { name: "Full model (side + Elo + draft)", ...tm },
    { name: "Baseline: side + Elo only", ...elo },
    { name: `Baseline: constant (blue win rate ${pct(base.blue_win_rate)})`, ...base },
    { name: "Training fit (in-sample)", ...m.train_metrics },
  ], [
    { label: "Model", key: "name" }, { label: "Games", key: "games", num: true },
    { label: "Accuracy", num: true, fmt: (x) => pct(x.accuracy) },
    { label: "Brier", num: true, fmt: (x) => x.brier.toFixed(4) },
    { label: "Log-loss", num: true, fmt: (x) => x.log_loss.toFixed(4) }]);
  const labels = { no_draft_features: "Without draft features", no_matchup_synergy: "Without matchup & synergy", no_team_comfort: "Without team comfort" };
  table($("#modelAblation"), Object.entries(m.ablations_test).map(([k, v]) => ({ name: labels[k] || k, ...v })), [
    { label: "Variant", key: "name" }, { label: "Accuracy", num: true, fmt: (x) => pct(x.accuracy) },
    { label: "Brier", num: true, fmt: (x) => x.brier.toFixed(4) }, { label: "Log-loss", num: true, fmt: (x) => x.log_loss.toFixed(4) }]);
  table($("#modelCal"), m.calibration_test, [
    { label: "Quintile", key: "bin" }, { label: "Games", key: "games", num: true },
    { label: "Mean predicted", num: true, fmt: (x) => pct(x.mean_predicted) },
    { label: "Observed blue win rate", num: true, fmt: (x) => pct(x.observed_blue_win_rate) }]);
  table($("#modelWeights"), Object.entries(m.weights).map(([k, v]) => ({ feature: k, weight: v })), [
    { label: "Feature", key: "feature" }, { label: "Weight", num: true, fmt: (x) => x.weight.toFixed(4) }]);
}

// ---------------- wiring ----------------
function showTab(name) {
  const t = document.querySelector(`.tab[data-tab="${name}"]`);
  if (!t) return;
  document.querySelectorAll(".tab").forEach((x) => x.classList.remove("active"));
  document.querySelectorAll(".panel").forEach((x) => x.classList.remove("active"));
  t.classList.add("active");
  $("#tab-" + name).classList.add("active");
}
document.querySelectorAll(".tab[data-tab]").forEach((t) => t.addEventListener("click", () => showTab(t.dataset.tab)));

// Deep links for demos/screenshots: ?tab=board&actions=A,B,C&game=2&side=red&prev1=a|b;c|d
async function applyDeepLink(qp) {
  const b = state.board;
  if (qp.get("side")) { b.side = qp.get("side"); $("#ourSide").value = b.side; }
  if (qp.get("game")) {
    b.game = Math.min(5, Math.max(1, +qp.get("game")));
    $("#gameNo").value = String(b.game);
    const prev = [];
    for (let i = 1; i < b.game; i++) {
      const raw = qp.get("prev" + i) || "";
      const [our, opp] = raw.split(";");
      prev.push({ our: (our || "").split("|").filter(Boolean), opp: (opp || "").split("|").filter(Boolean) });
    }
    b.previous = prev;
    renderPrevInputs();
  }
  if (qp.get("actions")) b.actions = qp.get("actions").split(",").map((c) => ({ champion: c.trim() })).filter((a) => a.champion);
  await refreshBoard();
  if (qp.get("tab")) showTab(qp.get("tab"));
}
$("#loadBtn").addEventListener("click", scout);
$("#oppSearch").addEventListener("keydown", (e) => { if (e.key === "Enter") scout(); });
$("#ourTeam").addEventListener("change", scout);
$("#gameNo").addEventListener("change", (e) => { state.board.previous = previousGames(); state.board.game = +e.target.value; renderPrevInputs(); refreshBoard(); });
$("#ourSide").addEventListener("change", (e) => { state.board.side = e.target.value; refreshBoard(); });
$("#fearlessOn").addEventListener("change", (e) => { state.board.fearless = e.target.checked; refreshBoard(); });
$("#undoBtn").addEventListener("click", () => { state.board.actions.pop(); refreshBoard(); });
$("#resetBtn").addEventListener("click", () => { state.board.actions = []; refreshBoard(); });
$("#addChamp").addEventListener("click", () => addChampion($("#champInput").value));
$("#champInput").addEventListener("keydown", (e) => { if (e.key === "Enter") addChampion($("#champInput").value); });

(async function init() {
  const meta = await api("/api/meta");
  $("#footer").textContent = `Data: ${meta.source} · ${meta.games.toLocaleString()} pro games, ${meta.date_min} → ${meta.date_max}`;
  $("#since").min = meta.date_min; $("#since").max = meta.date_max;
  await loadTeams();
  loadModel().catch(() => {});
  const qp = new URLSearchParams(location.search);
  $("#oppSearch").value = qp.get("opponent") || "Team Liquid";
  if (qp.get("team")) { $("#ourTeam").value = qp.get("team"); state.ourTeam = qp.get("team"); }
  state.board.game = 1;
  renderPrevInputs();
  await scout();
  await applyDeepLink(qp);
  document.body.dataset.ready = "1";
})();
