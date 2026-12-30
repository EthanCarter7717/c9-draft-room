"""Server-rendered, print-friendly pre-match scouting dossier (GET /report)."""
from __future__ import annotations

from html import escape


def _pct(x) -> str:
    return "–" if x is None else f"{round(x * 100)}%"


def _e(x) -> str:
    return escape(str(x if x is not None else ""))


def _champ_list(rows, key="count", wr=False) -> str:
    if not rows:
        return '<span class="muted">–</span>'
    parts = []
    for r in rows:
        extra = f" <small>{r[key]}</small>"
        if wr and r.get("count"):
            extra += f" <small class='muted'>{_pct(r.get('win_rate'))}</small>"
        parts.append(f"<span class='chip'>{_e(r['champion'])}{extra}</span>")
    return " ".join(parts)


CSS = """
@page { size: Letter; margin: 14mm 12mm; }
*{box-sizing:border-box}
body{font:12.5px/1.45 Inter,system-ui,Segoe UI,Roboto,sans-serif;color:#14203a;margin:0;background:#eef1f6}
.page{max-width:980px;margin:18px auto;background:#fff;padding:26px 30px;box-shadow:0 2px 12px rgba(0,0,0,.08)}
header.rh{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:3px solid #00a3e0;padding-bottom:10px;margin-bottom:14px}
h1{margin:0;font-size:24px}h1 .vs{color:#6b7a99;font-weight:400;margin:0 6px}
.sub{color:#5b6a88;font-size:12px}
h2{font-size:15px;margin:18px 0 8px;padding-bottom:3px;border-bottom:1px solid #d6ddea;color:#0b3d66}
h3{font-size:13px;margin:8px 0 4px}
table{width:100%;border-collapse:collapse;margin:4px 0 8px}
th,td{border-bottom:1px solid #e1e6f0;padding:4px 6px;text-align:left;vertical-align:top}
th{font-size:11px;color:#5b6a88;font-weight:600;text-transform:uppercase;letter-spacing:.02em}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:6px 0 4px}
.kpi{border:1px solid #d6ddea;border-radius:6px;padding:6px 9px}.kpi .v{font-size:17px;font-weight:700}.kpi .l{font-size:11px;color:#5b6a88}
.chip{display:inline-block;border:1px solid #cfd8e8;border-radius:10px;padding:0 7px;margin:1px 1px;background:#f5f8fc;white-space:nowrap}
.chip small{color:#3b4a6b}
.muted{color:#6b7a99}.small{font-size:11px}
ol.findings{margin:4px 0 4px 18px;padding:0}ol.findings li{margin:3px 0}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.cols3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px}
@media print{.cols3{grid-template-columns:1fr 1fr 1fr}}
.toolbar{max-width:980px;margin:12px auto 0;display:flex;gap:8px;justify-content:flex-end}
.toolbar button,.toolbar a{font:inherit;padding:6px 12px;border-radius:6px;border:1px solid #00a3e0;background:#00a3e0;color:#fff;text-decoration:none;cursor:pointer}
.toolbar a{background:#fff;color:#0b3d66}
.note{font-size:11px;color:#5b6a88;margin-top:4px}
.tag{display:inline-block;font-size:10.5px;border-radius:4px;padding:0 5px;background:#e6f4fb;color:#0b3d66;margin-left:4px}
@media print{
  html,body,.page{width:auto;max-width:100%}
  table{table-layout:fixed}
  td,th{overflow-wrap:anywhere}
  .chip{white-space:normal}
  ol.findings li{overflow-wrap:anywhere}
  body{background:#fff}.page{box-shadow:none;margin:0;max-width:none;padding:0}
  .toolbar{display:none}
  h2{break-after:avoid}table,ol.findings,.kpis{break-inside:avoid}
  tr{break-inside:avoid}
}
"""


def render_report(rep: dict) -> str:
    us, opp = rep["our_team"], rep["opponent"]
    o, t = rep["opponent_summary"], rep["ours"]
    mv = rep["model_validation"]
    tm, sp = mv["test_metrics"], mv["split"]
    base = mv["baselines_test"]["constant_train_blue_win_rate"]
    elo = mv["baselines_test"]["side_plus_elo_only"]
    gen = rep["generated_from"]

    findings = "".join(
        f"<li><b>{_e(i['title'])}.</b> {_e(i['detail'])} <span class='muted small'>(sample: {i['sample']} games)</span></li>"
        for i in rep["insights"])

    bans = "".join(
        f"<tr><td>{n}</td><td><b>{_e(b['champion'])}</b></td><td>{_e(b['reason'])}</td>"
        f"<td class='num'>{b['opp_picks']}/{b['opp_games']}</td><td class='num'>{_pct(b['opp_win_rate']) if b['opp_picks'] else '–'}</td>"
        f"<td class='num'>{_pct(b['targeted_ban_rate'])}</td></tr>"
        for n, b in enumerate(rep["priority_bans"], 1))

    fp = "".join(
        f"<tr><td><b>{_e(r['champion'])}</b></td><td>{_e(r['role'])}</td><td class='num'>{r['our_picks']}/{r['team_games']}</td>"
        f"<td class='num'>{_pct(r['our_win_rate']) if r['our_picks'] else '–'}</td><td class='num'>{r['meta_picks']}</td>"
        f"<td class='num'>{_pct(r['meta_win_rate']) if r['meta_picks'] else '–'}</td></tr>"
        for r in rep["first_pick_ideas"][:6])

    fl = rep["fearless"]
    fo, fopp = fl["ours"], fl["opponent"]
    fl_rows = "".join(
        f"<tr><td>Game {_e(b)}</td><td class='num'>{fopp[b]['games']}</td><td class='num'>{_pct(fopp[b]['win_rate'])}</td>"
        f"<td class='num'>{fo[b]['games']}</td><td class='num'>{_pct(fo[b]['win_rate'])}</td>"
        f"<td>{_champ_list(fl['opponent_picks_by_game_number'][b]['top'][:5])}</td></tr>"
        for b in ("1", "2", "3+"))

    press = ""
    for row in fl["pressure"]:
        a, b = row["ours"], row["opponent"]
        def av(x):
            return " / ".join(_pct(x["availability"][k]["share_available"]) for k in ("2", "3", "4+"))
        press += (f"<tr><td><b>{_e(row['role'])}</b></td>"
                  f"<td class='num'>{b['pool_size']}</td><td class='num'>{av(b)}</td><td>{_champ_list(b['later_game_picks'])}</td>"
                  f"<td class='num'>{a['pool_size']}</td><td class='num'>{av(a)}</td><td>{_champ_list(a['later_game_picks'])}</td></tr>")

    roles = ""
    for row in rep["role_comparison"]:
        roles += (f"<tr><td><b>{_e(row['role'])}</b></td>"
                  f"<td>{_champ_list(row['ours'], wr=True)}<div class='muted small'>{row['ours_pool_size']} distinct champions</div></td>"
                  f"<td>{_champ_list(row['opponent'], wr=True)}<div class='muted small'>{row['opponent_pool_size']} distinct champions</div></td></tr>")

    h = rep["h2h"]
    if h["games"]:
        series = ""
        for se in h["series"][:6]:
            games = "; ".join(
                f"G{g['game_number']} <span class='{'win' if g['won'] else 'loss'}'>{'W' if g['won'] else 'L'}</span> "
                f"{_e(', '.join(g['picks']))} vs {_e(', '.join(g['opp_picks']))}" for g in se["games"])
            series += f"<div class='small' style='margin:3px 0'><b>{_e(se['date'])}</b> {_e(se['score'])} <span class='muted'>{_e(se['tournament'])}</span><br>{games}</div>"
        h2h = (f"<p><b>{_e(us)}</b> won <b>{h['wins']} of {h['games']}</b> games against <b>{_e(opp)}</b> in the sample.</p>"
               f"<div class='cols'><div><h3>{_e(opp)} picks in these games</h3>{_champ_list(h['opponent_picks'][:8])}</div>"
               f"<div><h3>{_e(us)} bans in these games</h3>{_champ_list(h['our_bans'][:8])}</div></div>{series}")
    else:
        h2h = f"<p class='muted'>No recorded games between {_e(us)} and {_e(opp)} in this window.</p>"

    pre = rep["pre_draft_win_probability"]
    window = f"since {_e(rep['since'])}" if rep.get("since") else "full sample"
    tm_data = rep.get("threat_matrix") or {"blue_side": [], "red_side": [], "flex_picks": [], "side_games": {"blue": 0, "red": 0}}

    def _threat_table(title, rows, sub):
        body = "".join(
            f"<tr><td>{_e(x['champion'])} <small class='muted'>{_e(x['role'])}</small></td><td class='num'>{x['picks']}/{x['side_games']}</td>"
            f"<td class='num'>{_pct(x['win_rate'])}</td><td class='num'>{x['banned_against']}</td></tr>" for x in rows[:6])
        return (f"<div><h3>{_e(title)} <small class='muted'>{_e(sub)}</small></h3><table><tr><th>Champion</th><th class='num'>Picks</th>"
                f"<th class='num'>Win%</th><th class='num'>Banned vs</th></tr>{body or '<tr><td colspan=4>–</td></tr>'}</table></div>")

    flex_body = "".join(
        f"<tr><td>{_e(x['champion'])}</td><td>{' '.join(_e(q['role']) + ' ' + str(q['games']) for q in x['roles'])}</td>"
        f"<td class='num'>{x['picks']}</td><td class='num'>{_pct(x['win_rate'])}</td></tr>" for x in tm_data["flex_picks"][:6])
    threat_html = (_threat_table(f"{opp} on blue side", tm_data["blue_side"], f"{tm_data['side_games']['blue']} games")
                   + _threat_table(f"{opp} on red side", tm_data["red_side"], f"{tm_data['side_games']['red']} games")
                   + f"<div><h3>Flex picks <small class='muted'>played in 2+ roles</small></h3><table><tr><th>Champion</th><th>Roles</th>"
                     f"<th class='num'>Picks</th><th class='num'>Win%</th></tr>{flex_body or '<tr><td colspan=4>–</td></tr>'}</table></div>")
    v1 = mv.get("baselines_test", {}).get("v1_model")
    v1_row = (f"<tr><td>Previous v1 model (side + Elo + draft)</td><td class='num'>{v1['games']}</td><td class='num'>{v1['accuracy'] * 100:.1f}%</td>"
              f"<td class='num'>{v1['brier']:.4f}</td><td class='num'>{v1['log_loss']:.4f}</td></tr>") if v1 else ""

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" type="image/svg+xml" href="/static/favicon.svg"><title>Pre-Match Scouting Report · {_e(us)} vs {_e(opp)}</title>
<style>{CSS}</style></head>
<body>
<div class="toolbar"><a href="/?opponent={_e(opp)}&team={_e(us)}">← Back to Draft Room</a><button onclick="window.print()">Print / Save as PDF</button></div>
<div class="page">
<header class="rh">
  <div><div class="sub">C9 Draft Room · Pre-Match Scouting Report</div><h1>{_e(us)} <span class="vs">vs</span> {_e(opp)}</h1></div>
  <div class="sub" style="text-align:right">Data: {_e(gen['source'])}<br>{gen['games']:,} pro games, {_e(gen['date_min'])} → {_e(gen['date_max'])} · window: {window}</div>
</header>

<h2>1 · Executive summary</h2>
<div class="kpis">
  <div class="kpi"><div class="v">{_pct(o['win_rate'])}</div><div class="l">{_e(opp)} win rate · {o['games']} games / {o['series']} series</div></div>
  <div class="kpi"><div class="v">{_pct(t['win_rate'])}</div><div class="l">{_e(us)} win rate · {t['games']} games / {t['series']} series</div></div>
  <div class="kpi"><div class="v">{_pct(o['sides']['blue']['win_rate'])} / {_pct(o['sides']['red']['win_rate'])}</div><div class="l">{_e(opp)} blue / red side win rate</div></div>
  <div class="kpi"><div class="v">{_pct(pre['blue'])} / {_pct(pre['red'])}</div><div class="l">Model win prob. for {_e(us)} on blue / red, before draft</div></div>
</div>
<ol class="findings">{findings}</ol>

<h2>2 · Priority bans against {_e(opp)}</h2>
<table><tr><th>#</th><th>Champion</th><th>Why</th><th class="num">{_e(opp)} picks</th><th class="num">Their win%</th><th class="num">Banned vs them</th></tr>{bans}</table>
<div class="cols">
<div><h3>Champions opponents ban against {_e(opp)}</h3>{_champ_list(rep['opponent_targeted_bans'])}</div>
<div><h3>{_e(opp)}'s own bans</h3>{_champ_list(rep['opponent_own_bans'])}</div>
</div>

<h2>3 · Fearless series: games 2–5 pool pressure</h2>
<table><tr><th>Stage</th><th class="num">{_e(opp)} games</th><th class="num">{_e(opp)} win%</th><th class="num">{_e(us)} games</th><th class="num">{_e(us)} win%</th><th>{_e(opp)} most picked</th></tr>{fl_rows}</table>
<h3>Role pool depth as Fearless locks accumulate</h3>
<table><tr><th>Role</th><th class="num">{_e(opp)} pool</th><th class="num">{_e(opp)} pool left<br>G2 / G3 / G4+</th><th>{_e(opp)} picks in games 2–5</th><th class="num">{_e(us)} pool</th><th class="num">{_e(us)} pool left<br>G2 / G3 / G4+</th><th>{_e(us)} picks in games 2–5</th></tr>{press}</table>
<p class="note">"Still available" = average share of the team's distinct champions in that role not yet picked by either side earlier in the same series, measured at the start of that game. Pool = distinct champions the team played in that role in the window.</p>

<h2>4 · Role-by-role champion pools</h2>
<table><tr><th>Role</th><th>{_e(us)} (games, win%)</th><th>{_e(opp)} (games, win%)</th></tr>{roles}</table>

<h2>5 · Game 1 opening pick ideas for {_e(us)}</h2>
<table><tr><th>Champion</th><th>Role</th><th class="num">{_e(us)} picks</th><th class="num">Win%</th><th class="num">Recent-patch picks</th><th class="num">Recent win%</th></tr>{fp}</table>
<p class="note">Ranked by team comfort, recent-patch meta strength, and (once the draft starts) matchup and synergy evidence. Use the Draft board for live, role-aware recommendations.</p>

<h2>6 · Target-ban &amp; flex-pick threat matrix</h2>
<div class="cols3">{threat_html}</div>
<p class="note">Signature picks of {_e(opp)} split by side, plus champions they have played in two or more roles (flex picks). Counts are from the selected window.</p>

<h2>7 · Head-to-head</h2>
{h2h}

<h2>8 · Win-probability model validation</h2>
<table>
<tr><th>Model</th><th class="num">Test games</th><th class="num">Accuracy</th><th class="num">Brier</th><th class="num">Log-loss</th></tr>
<tr><td>{_e(mv['model_type'])} ({_e(mv.get('model_version', 'v1'))})</td><td class="num">{tm['games']}</td><td class='num'>{tm['accuracy'] * 100:.1f}%</td><td class="num">{tm['brier']:.4f}</td><td class="num">{tm['log_loss']:.4f}</td></tr>
{v1_row}<tr><td>Baseline: side + Elo only</td><td class="num">{elo['games']}</td><td class='num'>{elo['accuracy'] * 100:.1f}%</td><td class="num">{elo['brier']:.4f}</td><td class="num">{elo['log_loss']:.4f}</td></tr>
<tr><td>Baseline: constant (train blue win rate {_pct(base['blue_win_rate'])})</td><td class="num">{base['games']}</td><td class='num'>{base['accuracy'] * 100:.1f}%</td><td class="num">{base['brier']:.4f}</td><td class="num">{base['log_loss']:.4f}</td></tr>
</table>
<p class="note">Chronological split: trained on {sp['train']['games']:,} games ({_e(sp['train']['from'])} → {_e(sp['train']['to'])}), evaluated out-of-sample on {sp['test']['games']:,} games ({_e(sp['test']['from'])} → {_e(sp['test']['to'])}). Lower Brier and log-loss are better. Draft outcomes are inherently noisy; treat probabilities as a guide, not a guarantee.</p>
</div>
</body></html>"""
