/* Nihai koşular paneli: yayımlanmış paretiz_core koşularını salt-okunur gösterir.
 * Platform nihai sonuç hesaplamaz; research_result_ready=false olan her koşu
 * "Nihai sonuç değil" rozetiyle gösterilir. Eksik değerler "Veri yok" olur.
 * Tüm görünen dizgiler static/i18n.json tablosundan (TR varsayılan, EN seçimli). */
(function () {
  "use strict";
  const config = window.PARKOPT_CONFIG;
  const ui = window.PARETIZ;
  const t = ui.t;
  const $ = selector => document.querySelector(selector);
  const OBJECTIVE_KEYS = { U: "obj.U", C: "obj.C", R: "obj.R", Q: "obj.Q" };
  let currentRunId = null;

  async function getJson(path) {
    const response = await window.fetch(config.apiBaseUrl + path, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  }

  const methodLabel = family => t(`method.${family}`, { fallback: family || "—" });
  const solutionLabel = label => t(`sollabel.${label}`, { fallback: label || "—" });
  const reasonsText = readiness => ui.itemsText(readiness?.reason_items, readiness?.reasons || []).join(" · ");
  function objectiveLabel(objective) {
    if (objective.key === "C" && objective.name === "mean_network_cost_per_served_person") return t("obj.C_mean");
    return t(OBJECTIVE_KEYS[objective.key] || "", { fallback: objective.key });
  }
  const unitLabel = unit => t(`unit.${String(unit || "").replace(/[\s-]+/g, "_")}`, { fallback: unit || "" });

  function readinessBadge(readiness) {
    const ready = Boolean(readiness?.research_result_ready);
    const badge = document.createElement("span");
    badge.className = ready ? "final-badge final-badge-ready" : "final-badge final-badge-not-final";
    badge.textContent = t(ready ? "ready.final" : "ready.not_final");
    if (!ready && (readiness?.reason_items?.length || readiness?.reasons?.length)) badge.title = reasonsText(readiness);
    return badge;
  }

  function setHeaderBadge(state) {
    const badge = $("#finalRunHeaderBadge");
    if (!badge) return;
    badge.dataset.state = state.kind;
    badge.querySelector(".lbl").textContent = state.text;
    badge.title = state.title || state.text;
  }

  function renderEmpty(container, published) {
    container.innerHTML = `
      <div class="final-empty" role="status">
        <strong>${ui.th("fr.empty.title")}</strong>
        <p>${ui.th("fr.empty.body")}</p>
        <p class="final-empty-meta">${ui.th("fr.empty.store", { state: published?.state || t("fr.store_empty") })}</p>
      </div>`;
  }

  function objectiveTable(contract) {
    const objectives = contract.objectives || [];
    const keys = objectives.map(o => o.key);
    const rows = (contract.pareto_front?.solutions || []).slice(0, 200).map(solution => {
      const values = solution.objective_values || {};
      const picks = (solution.selected_interventions || []);
      const creates = picks.filter(p => p.kind === "create").length;
      const upgrades = picks.filter(p => p.kind === "upgrade").length;
      return `<tr>
        <th scope="row"><code>${ui.escapeHtml(solution.solution_id)}</code></th>
        ${keys.map(key => `<td class="num">${ui.valueHtml(values[key])}</td>`).join("")}
        <td>${solution.feasible ? ui.th("fr.feasible") : `<span class='infeasible'>${ui.th("fr.infeasible")}</span>`}</td>
        <td class="num">${creates} / ${upgrades}</td>
      </tr>`;
    }).join("");
    return `<div class="table-scroll" tabindex="0" role="region" aria-label="${ui.th("fr.table.aria")}">
      <table class="final-table">
        <caption>${ui.th("fr.table.caption")}</caption>
        <thead><tr><th scope="col">${ui.th("fr.col.solution")}</th>${objectives.map(o => `<th scope="col" title="${ui.escapeHtml(objectiveLabel(o))}">${ui.escapeHtml(o.key)}<small>${ui.escapeHtml(unitLabel(o.unit))}</small></th>`).join("")}<th scope="col">${ui.th("fr.col.status")}</th><th scope="col">create / upgrade</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="${keys.length + 3}">${ui.missingHtml(t("fr.empty_front"))}</td></tr>`}</tbody>
      </table></div>`;
  }

  function gateList(readiness) {
    return `<ol class="final-gates">${(readiness.gates || []).map(gate => {
      const state = gate.passed === true ? "pass" : gate.passed === false ? "fail" : "missing";
      return `<li data-state="${state}"><span class="gate-dot" aria-hidden="true"></span><span>${ui.escapeHtml(t(`gate.${gate.gate}`, { fallback: gate.label }))}</span><b>${ui.th(`gate.state.${state}`)}</b>${gate.detail ? `<small>${ui.escapeHtml(gate.detail)}</small>` : ""}</li>`;
    }).join("")}</ol>`;
  }

  function qualityList(contract) {
    const q = contract.quality || {};
    const rows = [
      ["q.feasible_rate", q.feasible_solution_rate],
      ["q.hv", q.hypervolume],
      ["q.hv_ratio", q.hv_ratio_vs_exact],
      ["q.igd", q.igd_plus],
      ["q.eps", q.epsilon_indicator]
    ];
    return `<dl class="final-quality">${rows.map(([key, value]) => `<div><dt>${ui.th(key)}</dt><dd>${ui.valueHtml(value, 4)}</dd></div>`).join("")}
      <div><dt>${ui.th("q.seeds")}</dt><dd>${(contract.seeds || []).length || ui.missingHtml()}</dd></div></dl>`;
  }

  function baselineTable(contract) {
    const rows = contract.baselines || [];
    if (!rows.length) return `<p class="final-empty-meta">${ui.missingHtml(t("fr.baseline.none"))}</p>`;
    const keys = ["U", "C", "R", "Q"];
    const within = value => (value === true ? ui.th("common.yes") : value === false ? `<span class='infeasible'>${ui.th("common.no")}</span>` : ui.missingHtml());
    return `<div class="table-scroll" tabindex="0" role="region" aria-label="${ui.th("fr.baseline.aria")}"><table class="final-table">
      <thead><tr><th scope="col">${ui.th("fr.col.model")}</th><th scope="col">p</th><th scope="col">${ui.th("fr.col.status")}</th>${keys.map(k => `<th scope="col">${k}</th>`).join("")}<th scope="col">${ui.th("fr.col.within_budget")}</th></tr></thead>
      <tbody>${rows.map(row => `<tr><th scope="row">${ui.escapeHtml(methodLabel(row.family))}</th><td class="num">${row.p ?? ui.missingHtml()}</td><td>${ui.escapeHtml(row.status ?? "—")}</td>${keys.map(k => `<td class="num">${ui.valueHtml(row.objective_values?.[k])}</td>`).join("")}<td>${within(row.within_budget)}</td></tr>`).join("")}</tbody></table></div>`;
  }

  function frequencyList(contract) {
    const rows = (contract.selection_frequency || []).slice(0, 12);
    if (!rows.length) return `<p class="final-empty-meta">${ui.missingHtml(t("fr.freq.none"))}</p>`;
    return `<ol class="final-frequency">${rows.map(row => {
      const pct = Math.round(Number(row.frequency) * 100);
      return `<li><code>${ui.escapeHtml(row.candidate_id)}</code><span class="freq-kind">${row.kind === "upgrade" ? "upgrade" : row.kind === "create" ? "create" : "?"}</span><span class="freq-bar" aria-hidden="true"><i style="width:${pct}%"></i></span><b>${ui.escapeHtml(ui.pct(row.frequency))}</b></li>`;
    }).join("")}</ol>`;
  }

  async function renderDetail(runId, target) {
    currentRunId = runId;
    target.setAttribute("aria-busy", "true");
    try {
      const data = await getJson(`/final-runs/${encodeURIComponent(runId)}`);
      const contract = data.contract;
      const method = contract.method || {};
      target.innerHTML = `
        <header class="final-detail-head">
          <div><p class="eyebrow">${ui.th("fr.detail.eyebrow")}</p><h4>${ui.escapeHtml(contract.title || data.run_id)}</h4>
          <p class="final-method">${ui.escapeHtml(methodLabel(method.family))} · ${ui.escapeHtml(solutionLabel(method.solution_label))} · ${ui.th("fr.detail.cost")}</p></div>
        </header>
        <div class="final-detail-badges"></div>
        <p><button type="button" class="primary" data-explore-run="${ui.escapeHtml(data.run_id)}">${ui.th("fr.open_explorer")}</button></p>
        ${data.readiness.research_result_ready ? "" : `<p class="final-warning" role="note"><b>${ui.th("fr.not_final_lead")}</b> ${ui.escapeHtml(reasonsText(data.readiness))}</p>`}
        <h5>${ui.th("fr.h.gates")}</h5>${gateList(data.readiness)}
        <h5>${ui.th("fr.h.quality")}</h5>${qualityList(contract)}
        <h5>${ui.th("fr.h.solutions")}</h5>${objectiveTable(contract)}
        <h5>${ui.th("fr.h.baselines")}</h5>${baselineTable(contract)}
        <h5>${ui.th("fr.h.frequency")}</h5>${frequencyList(contract)}`;
      target.querySelector(".final-detail-badges").append(readinessBadge(data.readiness));
      target.querySelector("[data-explore-run]")?.addEventListener("click", event => window.PARETIZ_EXPLORER?.open(data.run_id, event.currentTarget));
      target.append(ui.renderProvenance(data.provenance));
    } catch (error) {
      target.innerHTML = `<p class="final-warning" role="alert">${ui.th("fr.read_error", { error: error.message })}</p>`;
    } finally {
      target.removeAttribute("aria-busy");
    }
  }

  async function loadFinalRuns() {
    const list = $("#finalRunsList");
    const detail = $("#finalRunDetail");
    if (!list) return;
    await ui.i18nReady;
    list.setAttribute("aria-busy", "true");
    try {
      const data = await getJson("/final-runs");
      const all = data.runs || [];
      let showOld = Boolean($("#finalShowSuperseded")?.checked);
      if (!showOld && all.length && all.every(run => run.superseded)) {
        showOld = true;
        if ($("#finalShowSuperseded")) $("#finalShowSuperseded").checked = true;
      }
      const runs = all.filter(run => showOld || !run.superseded);
      if (!runs.length) {
        renderEmpty(list, data.published);
        if (detail) detail.hidden = true;
        setHeaderBadge({ kind: "none", text: t("fr.badge.none"), title: t("fr.badge.none_title") });
        return;
      }
      list.innerHTML = "";
      const ul = document.createElement("ul");
      ul.className = "final-run-list";
      runs.forEach(run => {
        const li = document.createElement("li");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "final-run-item";
        button.innerHTML = `<span class="final-run-id"><code>${ui.escapeHtml(run.run_id)}</code>${run.superseded ? ` <small class="final-superseded">${ui.th("fr.superseded")}</small>` : ""}</span>
          <span class="final-run-meta">${ui.th("fr.run_meta", { method: methodLabel(run.method?.family), solutions: run.solution_count ?? "—", seeds: (run.seeds || []).length })}</span>`;
        button.append(readinessBadge(run.readiness));
        button.addEventListener("click", () => {
          ul.querySelectorAll(".final-run-item").forEach(item => item.setAttribute("aria-pressed", "false"));
          button.setAttribute("aria-pressed", "true");
          if (detail) { detail.hidden = false; renderDetail(run.run_id, detail); }
        });
        button.setAttribute("aria-pressed", String(run.run_id === currentRunId && Boolean(detail && !detail.hidden)));
        li.append(button);
        ul.append(li);
      });
      list.append(ul);
      if (detail && !detail.hidden && currentRunId && runs.some(run => run.run_id === currentRunId)) renderDetail(currentRunId, detail);
      const ready = runs.filter(run => run.readiness?.research_result_ready).length;
      setHeaderBadge(ready
        ? { kind: "ready", text: t("fr.badge.ready", { n: ready }), title: t("fr.badge.ready_title") }
        : { kind: "not-final", text: t("fr.badge.not_final", { n: runs.length }), title: t("fr.badge.not_final_title") });
    } catch (error) {
      list.innerHTML = `<p class="final-warning" role="alert">${ui.th("fr.store_error", { error: error.message })}</p>`;
      setHeaderBadge({ kind: "error", text: t("fr.badge.error") });
    } finally {
      list.removeAttribute("aria-busy");
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("#btnReloadFinalRuns")?.addEventListener("click", loadFinalRuns);
    $("#finalShowSuperseded")?.addEventListener("change", loadFinalRuns);
    document.querySelectorAll(".top-nav button[data-module]").forEach(button => {
      button.addEventListener("click", () => { if (["gates", "compare"].includes(button.dataset.module)) loadFinalRuns(); });
    });
    document.addEventListener("paretiz:lang", loadFinalRuns);
    loadFinalRuns();
  });
  window.PARETIZ_FINAL_RUNS = { load: loadFinalRuns };
})();
