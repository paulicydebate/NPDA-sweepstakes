// NPDA Season Sweepstakes viewer. Reads data/standings-<season>.json built by build.py.
(function () {
  "use strict";
  const main = document.getElementById("main");
  const seasonSel = document.getElementById("season");
  let data = null;
  let view = "overall";
  let filter = "";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (x) => Number(x).toFixed(2);
  const placeLabel = (p) => p === 1 ? "1st" : p === 2 ? "2nd" : p === 3 ? "3rd" : p === "shared_final" ? "Finalist (winner not posted)" : "";

  async function load(season) {
    const res = await fetch(`data/standings-${season}.json`);
    data = await res.json();
    render();
  }

  async function init() {
    const idx = await (await fetch("data/index.json")).json();
    seasonSel.innerHTML = idx.seasons.map((s) => `<option${s === idx.default ? " selected" : ""}>${esc(s)}</option>`).join("");
    seasonSel.addEventListener("change", () => load(seasonSel.value));
    document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => {
      view = b.dataset.view;
      document.querySelectorAll("#tabs button").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
      render();
    }));
    await load(idx.default);
  }

  function render() {
    const counted = data.tournaments.filter((t) => t.divisions.some((d) => d.counted)).length;
    document.getElementById("asof").textContent =
      `${data.tournaments.length} tournaments in the data, ${counted} earning points`;
    if (view === "tournaments") return renderTournaments();
    if (view === "rules") return renderRules();
    renderStandings(view);
  }

  function renderStandings(key) {
    const rows = data.standings[key] || [];
    const isOverall = key === "overall";
    const tbLabel = isOverall ? "Tiebreak (III.D)" : "Tournaments won";
    let html = `<h2>${isOverall ? "Overall standings" : esc(key) + " division"}</h2>
      <p class="meta">${isOverall
        ? "Each school's four best teams at each tournament (all divisions together, III.F), summed over its four best tournaments (III.C)."
        : `Each school's four best ${esc(key)} teams at each tournament, summed over its four best tournaments in this division (III.N.2). Ties are broken by tournaments won in the division (III.N.2.c).`}
        Click a school to see its breakdown.</p>
      <input type="search" id="q" placeholder="Filter schools" value="${esc(filter)}" aria-label="Filter schools">`;
    if (!rows.length) {
      main.innerHTML = html + `<p class="dim">No points in this division yet.</p>`;
      return bindFilter();
    }
    html += `<table><thead><tr><th>#</th><th>School</th><th class="num">Points</th><th class="num">${tbLabel}</th>
      <th class="num">Tournaments</th></tr></thead><tbody>`;
    for (const r of rows) {
      if (filter && !r.school.toLowerCase().includes(filter.toLowerCase())) continue;
      html += `<tr class="school" tabindex="0"><td>${r.rank}</td><td>${esc(r.school)}</td><td class="num"><b>${num(r.total)}</b></td>
        <td class="num">${r.tiebreak}</td><td class="num">${r.tournaments_attended}</td></tr>
        <tr class="detail" hidden><td colspan="5">${schoolDetail(r)}</td></tr>`;
    }
    main.innerHTML = html + "</tbody></table>";
    main.querySelectorAll("tr.school").forEach((tr) => {
      const toggle = () => { tr.classList.toggle("open"); tr.nextElementSibling.hidden = !tr.classList.contains("open"); };
      tr.addEventListener("click", toggle);
      tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } });
    });
    bindFilter();
  }

  function bindFilter() {
    const q = document.getElementById("q");
    if (!q) return;
    q.addEventListener("input", () => { filter = q.value; const pos = q.selectionStart; render(); const n = document.getElementById("q"); n.focus(); n.setSelectionRange(pos, pos); });
  }

  function schoolDetail(r) {
    let h = `<table><thead><tr><th>Tournament</th><th class="num">Points</th><th>Teams (counted teams in bold)</th></tr></thead><tbody>`;
    for (const t of r.tournaments) {
      const teams = t.teams.map((x) => {
        const s = `${esc(x.team)} <span class="dim">(${esc(x.division)}, ${num(x.points)})</span>`;
        return x.counted ? `<b>${s}</b>` : `<span class="dim">${s}</span>`;
      }).join("<br>");
      h += `<tr class="${t.counted ? "" : "dim"}"><td>${esc(t.tournament)}${t.counted ? ' <span class="tag yes">counted</span>' : ' <span class="tag">not in best 4</span>'}</td>
        <td class="num">${num(t.points)}</td><td>${teams}</td></tr>`;
    }
    return h + "</tbody></table>";
  }

  function renderTournaments() {
    let html = `<h2>Tournaments</h2><p class="meta">Every division in the data, whether it earns points, and each team's points.
      Team points = prelim % &times; 5 (III.B.1) + 2 per win or bye in elimination rounds that meet III.L, minimum 1 (III.B.2).</p>`;
    for (const t of data.tournaments) {
      html += `<div class="card"><h3>${esc(t.tournament)} <span class="dim">${esc(t.start_date || "")}${t.end_date && t.end_date !== t.start_date ? " to " + esc(t.end_date) : ""}</span></h3>`;
      if (t.notes) html += `<div class="meta">${esc(t.notes)}</div>`;
      for (const d of t.divisions) {
        html += `<h3>${esc(d.division)} <span class="tag ${d.counted ? "yes" : ""}">${d.counted ? "earns points" : "no points"}</span></h3>
          <div class="meta">${d.num_teams} teams, ${d.num_schools} schools, ${d.num_prelims} prelims. Field for III.L: ${d.field_size} teams.
          ${d.first_counting_round ? `Elim points from: ${esc(d.first_counting_round)}.` : "No elim round meets III.L."}</div>`;
        if (!d.counted) html += `<div class="note">Excluded: ${esc(d.excluded_reason)}</div>`;
        html += `<table><thead><tr><th>Team</th><th>School</th><th class="num">Prelims</th><th class="num">Prelim pts</th>
          <th class="num">Elim pts</th><th class="num">Total</th><th>Place</th></tr></thead><tbody>`;
        for (const x of d.teams) {
          const detail = [...x.elim_detail, ...x.notes].map(esc).join("<br>");
          html += `<tr><td>${esc(x.team)}${detail ? `<div class="meta">${detail}</div>` : ""}</td><td>${esc(x.schools.join(" / "))}${x.hybrid ? ' <span class="tag">hybrid</span>' : ""}</td>
            <td class="num">${esc(x.prelim_record)}</td><td class="num">${num(x.prelim_points)}</td><td class="num">${num(x.elim_points)}</td>
            <td class="num"><b>${num(x.total)}</b></td><td>${placeLabel(x.place)}</td></tr>`;
        }
        html += "</tbody></table>";
      }
      html += "</div>";
    }
    main.innerHTML = html;
  }

  function renderRules() {
    const s = data.settings;
    const labels = {
      prelim_bye: ["Prelim bye", { win: "Counts as a win", exclude: "Left out of the prelim %" }],
      prelim_rounding: ["Prelim points rounding", { half_up: "Rounded half up to 2 decimals", truncate: "Truncated to 2 decimals" }],
      one_point_floor: ["One-point minimum (III.B.2)", { all_below_one: "Every counted team below 1.00 is raised to 1.00", winless_only: "Only winless teams get 1 point" }],
      double_win: ["Double win (both teams credited)", { win_both: "A win for both teams", none: "No win for either team" }],
      forfeit: ["Prelim forfeit", { loss: "Counts as a loss", exclude: "Left out of the prelim %" }],
      overall_best_teams_scope: ["Four best teams, overall award", { across_divisions: "Best four across all divisions combined", per_division: "Best four per division, summed" }],
    };
    let html = `<h2>How points work</h2>
      <p>Points follow NPDA Bylaws Article III. In short:</p>
      <ul>
        <li><b>Prelims:</b> share of prelim rounds won &times; ${s.prelim_multiplier}, to two decimals (III.B.1).</li>
        <li><b>Elims:</b> ${s.elim_win_points} points per win in elimination rounds that meet III.L. A bye (III.I) and a same-school meeting (III.G) each count as a win.</li>
        <li><b>Which elim rounds count (III.L):</b> the first round where either every team has a winning prelim record, or the round has no more than half the field (III.M) and every team is .500 or better. Every later round counts too.</li>
        <li><b>Minimum:</b> each counted team gets at least 1 point (III.B.2).</li>
        <li><b>Division threshold (III.J):</b> at least ${s.min_teams} teams from ${s.min_schools} schools competing in at least ${s.min_prelims} prelims.</li>
        <li><b>Per tournament:</b> a school's ${s.teams_counted_per_tournament} best teams count (III.F). Hybrid teams split their points ${s.hybrid_share * 100}/${s.hybrid_share * 100} (III.E).</li>
        <li><b>Season:</b> a school's ${s.tournaments_counted} best tournaments count (III.C, III.N.2.a).</li>
        <li><b>Ties:</b> ${esc(data.tiebreak_rules.overall)}; divisions: ${esc(data.tiebreak_rules.division)}.</li>
      </ul>
      <h3>Choices where the bylaws are silent</h3><dl class="settings">`;
    for (const [k, [label, vals]] of Object.entries(labels)) html += `<dt>${esc(label)}</dt><dd>${esc(vals[s[k]] || s[k])}</dd>`;
    html += `</dl>`;
    if (data.warnings.length) html += `<h3>Data warnings</h3><ul>${data.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>`;
    main.innerHTML = html;
  }

  init().catch((e) => { main.innerHTML = `<p class="note">Could not load standings: ${esc(e.message)}</p>`; });
})();
