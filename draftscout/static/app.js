const $ = (s) => document.querySelector(s);
const pct = (x) => (x == null ? "–" : Math.round(x * 100) + "%");
const pct1 = (x) => (x == null ? "–" : (x * 100).toFixed(1) + "%");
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
  const cx = c;
  if ($("#contextLine")) {
    const fw = cx.form_window || 10;
    $("#contextLine").innerHTML = "<span>Head-to-head <b>" + (cx.h2h_our_wins ?? "–") + "/" + (cx.h2h_games ?? "–") + "</b></span>" +
      "<span>Last " + fw + " games <b>" + pct(cx.our_recent_form) + "</b> vs <b>" + pct(cx.opp_recent_form) + "</b></span>" +
      "<span>Pre-draft context <b>" + signed(cx.context_logodds, 2) + "</b> log-odds</span>";
  }
  renderIntelligence(r);
  renderRoleState(r);
  const oursTurn = clock && clock.ours;
  if (clock && clock.type === "ban" && oursTurn) {
    $("#recTitle").textContent = "Suggested bans";
    table($("#recs"), r.ban_recommendations, [
      { label: "Champion", key: "champion" }, { label: "Why", fmt: (x) => esc(x.reason) },
      { label: "Targeted bans", num: true, fmt: (x) => pct(x.targeted_ban_rate) },
      { label: "Denial value", num: true, fmt: (x) => deltaSpan(x.denial_value) },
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
  if (x.model_delta != null) parts.push(`<span class="comp delta ${x.model_delta > 0.0005 ? "up" : x.model_delta < -0.0005 ? "down" : ""}">model ${pp(x.model_delta)}</span>`);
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
  const v1 = m.baselines_test.v1_model;
  table($("#modelTable"), [
    { name: `${m.model_version || ""} full model (side + Elo + draft + context + league Elo + SoS)`.trim(), ...tm },
    { name: "Previous v2 model (v1 + head-to-head, recent strength, form, experience)", games: tm.games, accuracy: 0.6105, brier: 0.2254, log_loss: 0.6407 },
    ...(v1 ? [{ name: "Previous v1 model (side + Elo + draft)", ...v1 }] : []),
    { name: "Baseline: side + Elo only", ...elo },
    { name: `Baseline: constant (blue win rate ${pct(base.blue_win_rate)})`, ...base },
    { name: "Training fit (in-sample)", ...m.train_metrics },
  ], [
    { label: "Model", key: "name" }, { label: "Games", key: "games", num: true },
    { label: "Accuracy", num: true, fmt: (x) => pct1(x.accuracy) },
    { label: "Brier", num: true, fmt: (x) => x.brier.toFixed(4) },
    { label: "Log-loss", num: true, fmt: (x) => x.log_loss.toFixed(4) }]);
  const labels = { v1_features_only: "Original v1 features only (same hyper-parameters as v2)", no_draft_features: "Without draft features", no_matchup_synergy: "Without matchup & synergy", no_team_comfort: "Without team comfort", without_head_to_head: "Without head-to-head", without_recent_champ_strength: "Without recent champion strength", without_recent_form: "Without recent form", without_experience: "Without experience", without_league_elo: "Without league Elo (cross-league strength)", without_strength_of_schedule: "Without strength of schedule" };
  table($("#modelAblation"), Object.entries(m.ablations_test).map(([k, v]) => ({ name: labels[k] || k, ...v })), [
    { label: "Variant", key: "name" }, { label: "Accuracy", num: true, fmt: (x) => pct1(x.accuracy) },
    { label: "Brier", num: true, fmt: (x) => x.brier.toFixed(4) }, { label: "Log-loss", num: true, fmt: (x) => x.log_loss.toFixed(4) }]);
  table($("#modelCal"), m.calibration_test, [
    { label: "Quintile", key: "bin" }, { label: "Games", key: "games", num: true },
    { label: "Mean predicted", num: true, fmt: (x) => pct(x.mean_predicted) },
    { label: "Observed blue win rate", num: true, fmt: (x) => pct(x.observed_blue_win_rate) }]);
  table($("#modelWeights"), Object.entries(m.weights).map(([k, v]) => ({ feature: k, weight: v })), [
    { label: "Feature", key: "feature" }, { label: "Weight", num: true, fmt: (x) => x.weight.toFixed(4) }]);
}


// ---------------- v2 draft intelligence ----------------
const signed = (x, d = 1) => (x == null ? "–" : (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x).toFixed(d));
const pp = (x) => (x == null ? "–" : signed(x * 100, 1) + " pp");
const deltaSpan = (x) => '<span class="delta ' + (x > 0.0005 ? "up" : x < -0.0005 ? "down" : "") + '">' + pp(x) + "</span>";

function renderIntelligence(r) {
  if (!document.querySelector("#trajectory")) return;
  renderTrajectory(r);
  renderCompositions(r);
  renderImpacts(r);
  renderThreats(r);
  renderPlanner(r);
}

function renderTrajectory(r) {
  const t = r.trajectory;
  const box = document.querySelector("#trajectory");
  if (!t) { box.innerHTML = ""; return; }
  const W = 860, H = 270, L = 46, R = 16, T = 22, B = 44;
  const xs = (n) => L + (n / 20) * (W - L - R);
  const probs = t.points.map((p) => p.our_win_probability);
  const lo = Math.min(0.3, ...probs) - 0.03, hi = Math.max(0.7, ...probs) + 0.03;
  const ys = (p) => T + ((hi - p) / (hi - lo)) * (H - T - B);
  const pts = t.points;
  let svg = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Win probability trajectory" class="traj-svg">';
  for (let v = 0.1; v < 0.95; v += 0.1) {
    v = Math.round(v * 10) / 10;
    if (v < lo || v > hi) continue;
    svg += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + ys(v) + '" y2="' + ys(v) + '" class="grid ' + (v === 0.5 ? "mid" : "") + '"/>';
    svg += '<text x="' + (L - 6) + '" y="' + (ys(v) + 4) + '" class="axis" text-anchor="end">' + Math.round(v * 100) + "%</text>";
  }
  for (let n = 0; n <= 20; n++) {
    const x = xs(n);
    if (n > pts.length - 1) svg += '<line x1="' + x + '" x2="' + x + '" y1="' + T + '" y2="' + (H - B) + '" class="future"/>';
    if (n % 2 === 0) svg += '<text x="' + x + '" y="' + (H - B + 16) + '" class="axis" text-anchor="middle">' + n + "</text>";
  }
  svg += '<text x="' + ((L + W - R) / 2) + '" y="' + (H - 6) + '" class="axis" text-anchor="middle">Draft action (0 = before draft)</text>';
  const path = pts.map((p, i) => (i ? "L" : "M") + xs(p.n).toFixed(1) + "," + ys(p.our_win_probability).toFixed(1)).join(" ");
  svg += '<path d="' + path + '" class="traj-line"/>';
  const tp = t.turning_point;
  for (const p of pts) {
    const isTurn = tp && p.n === tp.n;
    const cls = p.type === "start" ? "start" : p.type === "ban" ? "ban" : p.ours ? "ours" : "theirs";
    const title = p.type === "start" ? "Before draft: " + pct(p.our_win_probability)
      : p.n + ". " + p.team + " " + p.type + " " + p.champion + ": " + pct(p.our_win_probability) + " (" + pp(p.delta) + ")";
    svg += '<circle cx="' + xs(p.n) + '" cy="' + ys(p.our_win_probability) + '" r="' + (isTurn ? 7 : p.type === "ban" ? 3 : 4.5) + '" class="pt ' + cls + (isTurn ? " turn" : "") + '"><title>' + esc(title) + "</title></circle>";
    if (p.type === "pick") {
      const up = p.delta >= 0;
      svg += '<text x="' + xs(p.n) + '" y="' + (ys(p.our_win_probability) + (up ? -11 : 18)) + '" class="lbl ' + (p.ours ? "ours" : "theirs") + '" text-anchor="middle">' + esc(p.champion) + "</text>";
    }
  }
  svg += "</svg>";
  const legend = '<div class="legend"><span><i class="sw ours"></i>' + esc(r.our_team) + ' pick</span><span><i class="sw theirs"></i>' + esc(r.opponent) + ' pick</span><span><i class="sw ban"></i>ban (model unchanged)</span><span><i class="sw turn"></i>draft turning point</span></div>';
  box.innerHTML = svg + legend;
  const tpBox = document.querySelector("#turningPoint");
  if (tp) {
    tpBox.innerHTML = "<b>Draft turning point:</b> action " + tp.n + ", " + esc(tp.team) + " picked <b>" + esc(tp.champion) + "</b>, moving " + esc(r.our_team) + "'s win probability by " + deltaSpan(tp.delta) + " (" + esc(tp.direction) + ").";
  } else {
    tpBox.innerHTML = '<span class="muted">No picks yet. The turning point appears once picks change the model probability. ' + esc(t.note) + "</span>";
  }
}

function compBlock(side, label) {
  const d = side.damage, c = side.curve, t = side.traits;
  const total = d.AD + d.AP + d.MIX;
  const seg = (n, cls, name) => (n ? '<div class="seg ' + cls + '" style="flex:' + n + '" title="' + name + ": " + n + '">' + name + " " + n + "</div>" : "");
  const dmg = total ? '<div class="stack">' + seg(d.AD, "ad", "AD") + seg(d.MIX, "mix", "Mixed") + seg(d.AP, "ap", "AP") + "</div>" : '<div class="muted small">No picks yet</div>';
  const maxCurve = Math.max(1, c.early, c.mid, c.late);
  const curve = ["early", "mid", "late"].map((k) => '<div class="curve-col"><div class="curve-bar"><div style="height:' + Math.round((c[k] / maxCurve) * 100) + '%"></div></div><span>' + k + " · " + c[k] + "</span></div>").join("");
  const traitChips = Object.entries(t).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1])
    .map(([k, n]) => '<span class="chip">' + esc(k) + " " + n + "</span>").join("") || '<span class="muted small">–</span>';
  const champs = side.champions.map((x) => '<span class="chip pick" title="' + esc((x.traits || []).join(", ")) + '">' + esc(x.champion) + (x.damage ? " <small>" + esc(x.damage) + " · " + esc(x.curve) + "</small>" : ' <small class="muted">unclassified</small>') + "</span>").join("");
  return '<div class="comp-side"><h4>' + esc(label) + ' <span class="muted small">' + esc(side.team) + "</span></h4>" + dmg +
    '<div class="comp-grid"><div><div class="muted small">Power curve</div><div class="curve">' + curve + '</div></div><div><div class="muted small">Draft traits</div>' + traitChips + "</div></div>" +
    '<div class="comp-champs">' + champs + "</div>" + side.notes.map((n) => '<div class="note">' + esc(n) + "</div>").join("") + "</div>";
}

function renderCompositions(r) {
  const c = r.compositions;
  if (!c) return;
  document.querySelector("#compositions").innerHTML = '<div class="comp-wrap">' + compBlock(c.ours, "Our side") + compBlock(c.opponent, "Opponent") + '</div><p class="muted small">' + esc(c.source) + "</p>";
}

function renderImpacts(r) {
  const m = r.model_impacts;
  const el = document.querySelector("#impacts");
  if (!m || !m.action) {
    el.innerHTML = '<tr><td class="muted">Draft complete.</td></tr>';
    document.querySelector("#impactNote").textContent = "";
    return;
  }
  document.querySelector("#impactSub").textContent = m.team + " to " + m.action;
  if (m.action === "pick") {
    table(el, m.candidates, [
      { label: "Champion", key: "champion" },
      { label: "Change in " + r.our_team + " win prob.", num: true, fmt: (x) => deltaSpan(x.delta_our_win_probability) },
    ]);
  } else {
    table(el, m.candidates, [
      { label: "Champion", key: "champion" },
      { label: "Value denied to " + m.denies, num: true, fmt: (x) => deltaSpan(x.denied_value) },
    ]);
  }
  document.querySelector("#impactNote").textContent = m.meaning + " Ranked by model impact only; the recommendations above also weigh comfort, meta, counters and synergy.";
}

function threatTable(title, rows, sub) {
  const body = rows.map((x) => '<tr class="' + (x.available ? "" : "gone") + '"><td>' + esc(x.champion) + ' <span class="muted small">' + esc(x.role) + '</span></td><td class="num">' + x.picks + "/" + x.side_games + '</td><td class="num">' + pct(x.win_rate) + '</td><td class="num">' + x.banned_against + "</td><td>" + (x.available ? '<span class="ok">available</span>' : '<span class="muted">gone</span>') + "</td></tr>").join("");
  return "<div><h4>" + esc(title) + ' <span class="muted small">' + esc(sub) + '</span></h4><table><tr><th>Champion</th><th class="num">Picks</th><th class="num">Win%</th><th class="num">Banned vs</th><th>Now</th></tr>' + (body || '<tr><td colspan="5" class="muted">No data</td></tr>') + "</table></div>";
}

function renderThreats(r) {
  const t = r.threat_matrix;
  if (!t) return;
  const flex = t.flex_picks.map((x) => '<tr class="' + (x.available ? "" : "gone") + '"><td>' + esc(x.champion) + "</td><td>" + x.roles.map((q) => '<span class="chip">' + esc(q.role) + " " + q.games + "</span>").join("") + '</td><td class="num">' + x.picks + '</td><td class="num">' + pct(x.win_rate) + "</td><td>" + (x.available ? '<span class="ok">available</span>' : '<span class="muted">gone</span>') + "</td></tr>").join("");
  document.querySelector("#threats").innerHTML = threatTable(t.opponent + " on blue side", t.blue_side, t.side_games.blue + " games")
    + threatTable(t.opponent + " on red side", t.red_side, t.side_games.red + " games")
    + '<div><h4>Flex picks <span class="muted small">played in 2+ roles</span></h4><table><tr><th>Champion</th><th>Roles</th><th class="num">Picks</th><th class="num">Win%</th><th>Now</th></tr>' + (flex || '<tr><td colspan="5" class="muted">No multi-role picks in the sample</td></tr>') + "</table></div>";
}

function renderPlanner(r) {
  const p = r.fearless_planner;
  const el = document.querySelector("#planner");
  if (!p) return;
  if (!r.fearless) { el.innerHTML = '<span class="muted">Fearless rules are off for this draft.</span>'; return; }
  const side = (s) => {
    const rows = s.roles.map((x) => "<tr><td>" + esc(x.role) + '</td><td class="num">' + x.remaining + "/" + x.pool_size + "</td><td>" + x.top_champions.map((c) => '<span class="chip ' + (c.locked ? "locked" : "") + '" title="' + (c.locked ? "locked (used by " + esc(c.used_by || "?") + ")" : "available") + '">' + esc(c.champion) + " " + c.games + "</span>").join("") + '</td><td class="num">' + x.top_locked + "/5</td></tr>").join("");
    const share = s.remaining_share == null ? "–" : pct(s.remaining_share);
    return "<div><h4>" + esc(s.team) + ' <span class="pressure ' + esc(s.pressure) + '">' + esc(s.pressure) + ' pool pressure</span></h4><div class="muted small">Champion-role slots still available: ' + s.remaining_slots + "/" + s.pool_slots + " (" + share + ')</div><table><tr><th>Role</th><th class="num">Remaining</th><th>Top 5 pool (games)</th><th class="num">Top locked</th></tr>' + rows + "</table></div>";
  };
  const head = p.games_played ? '<p class="muted small">' + p.games_played + " earlier game(s) entered · " + p.locked.length + " champions locked: " + p.locked.map((c) => '<span class="chip locked">' + esc(c) + "</span>").join("") + "</p>"
    : '<p class="muted small">Game 1 or no earlier games entered: nothing is locked yet. Set the game number and enter earlier picks to see series exhaustion.</p>';
  el.innerHTML = head + '<div class="grid2">' + side(p.ours) + side(p.opponent) + '</div><p class="muted small">' + esc(p.note) + " Pressure: high if under 60% of pool slots remain, medium under 80%.</p>";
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
