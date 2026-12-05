/* PARETİZ ext module: cockpit — Karar Panosu / Decision Cockpit.
 *
 * Full-screen executive dashboard over the map area (close with × or Esc). For the
 * chosen mode it reads the assembled run and summarises the status quo, the front,
 * robustness and the gündelik/afet dual role; when a portfolio is announced with
 * ext.emit("portfolio", …) it adds the portfolio's position on the front, equity and
 * standards before/after and its phases. Every tile links to the tool that explains it.
 * Nothing is ranked or recommended. Backend: /api/v1/ext/cockpit/* (api/extensions/cockpit.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/cockpit";
  const ID = "cockpit";
  const NARROW = window.matchMedia ? window.matchMedia("(max-width: 720px)") : { matches: false };

  ext.strings({
    tr: {
      "cockpit.title": "Karar Panosu",
      "cockpit.subtitle": "Mevcut durum, cephe, sağlamlık ve seçili portföy tek ekranda",
      "cockpit.close": "Panoyu kapat",
      "cockpit.mode": "Kip",
      "cockpit.mode.gundelik": "Gündelik",
      "cockpit.mode.afet": "Afet",
      "cockpit.portfolio": "Portföy",
      "cockpit.no_portfolio": "Portföy seçilmedi",
      "cockpit.portfolio_hint": "Karar Odası ya da Pareto gezgininde bir portföy seçildiğinde burada özetlenir.",
      "cockpit.clear_portfolio": "Portföyü kaldır",
      "cockpit.xlsx": "Excel indir",
      "cockpit.refresh": "Yenile",
      "cockpit.loading": "Pano hazırlanıyor… İlk açılışta yaya ağı yüklendiği için yarım dakikayı bulabilir.",
      "cockpit.badge": "Keşifsel · tez sonucu yalnız paretiz_core koşusudur",
      "cockpit.run": "Koşu {run}",
      "cockpit.no_data": "Veri yok",
      "cockpit.reason": "Neden: {r}",
      "cockpit.open_tool": "{tool} aracında aç",
      "cockpit.sec.sq": "Mevcut durum (FUR)",
      "cockpit.sec.front": "Pareto cephesi",
      "cockpit.sec.robust": "Sağlamlık",
      "cockpit.sec.dual": "Gündelik ve afet ikili rolü",
      "cockpit.sec.districts": "İlçelere göre kişi başı park alanı",
      "cockpit.sec.portfolio": "Seçili portföy · {sid}",
      "cockpit.k.pop": "Nüfus",
      "cockpit.k.m2pp": "Kişi başı park alanı",
      "cockpit.k.m2pp_sub": "Plan standardı {s} m²/kişi",
      "cockpit.k.mahalle": "Standardı karşılayan mahalle",
      "cockpit.k.mahalle_sub": "{n} / {N} mahalle · {nd} mahallede veri yok",
      "cockpit.k.walk5": "5 dk yürüme yakınlığı",
      "cockpit.k.walk10": "10 dk yürüme yakınlığı",
      "cockpit.k.walk_sub": "Nüfus payı · yaya ağı",
      "cockpit.k.served": "Hizmet alan nüfus payı",
      "cockpit.k.served_sub": "S0000 kapasite kısıtlı tahsis",
      "cockpit.k.rule": "5 dk kuralı vekili",
      "cockpit.k.rule_sub": "Tahsis edilen parka ≤ {s} sn",
      "cockpit.k.nsol": "Cephedeki çözüm",
      "cockpit.k.nsol_sub": "{f} çözüm kısıtlara uygun · {s} tohum",
      "cockpit.k.size": "Portföy büyüklüğü",
      "cockpit.k.size_sub": "en az – en çok müdahale",
      "cockpit.front_note": "Cephe birbirine baskın olmayan seçeneklerden oluşur; tek bir kazanan yoktur. Aralıklar tüm çözümlerin en düşük ve en yüksek amaç değerleridir.",
      "cockpit.k.range": "{min} – {max}",
      "cockpit.cls.kararli": "Her senaryoda",
      "cockpit.cls.kosullu": "Koşullu",
      "cockpit.cls.nadir": "Nadir",
      "cockpit.robust_sub": "Eşik {thr} · {k} senaryo · {total} aday",
      "cockpit.top10": "En kalıcı 10 aday (ortalama seçim payı)",
      "cockpit.minimap": "En kalıcı 10 adayın konumu",
      "cockpit.dual.g": "Gündelik cephede seçilen",
      "cockpit.dual.a": "Afet cephesinde seçilen",
      "cockpit.dual.both": "İkisinde de seçilen",
      "cockpit.dual.both50": "İkisinde de pay ≥ 0,5",
      "cockpit.dual_top": "Her iki kipte en yüksek paylı adaylar",
      "cockpit.dist_before": "Mevcut",
      "cockpit.dist_after": "Portföy sonrası",
      "cockpit.dist_std": "Standart {s} m²/kişi",
      "cockpit.radar": "Cephedeki yüzdelik konum",
      "cockpit.radar_note": "Her eksen: cephedeki çözümlerin bu değere eşit ya da daha düşük olanlarının payı. Tüm amaçlar modelde küçültülür.",
      "cockpit.p.counts": "{c} yeni park · {u} iyileştirme",
      "cockpit.p.equity": "Hakkaniyet (S0000'a göre)",
      "cockpit.p.equity_none": "Bu çözüm için tahsis dosyası yok.",
      "cockpit.p.standards": "Standartlar önce → sonra",
      "cockpit.p.phasing": "Etaplama (sağlamlık kuralı)",
      "cockpit.p.phases": "{n} etap",
      "cockpit.p.phases_sub": "{o} etapta bütçe aşımı · toplam bağıl maliyet {c}",
      "cockpit.p.newly": "Yeni hizmet alan kişi",
      "cockpit.quintile": "Kırılganlık beşlisine göre fayda payı",
      "cockpit.q.pop": "Nüfus payı",
      "cockpit.q.new": "Yeni hizmet alanların payı",
      "cockpit.q.axis": "B{q}",
      "cockpit.m.served_share": "Hizmet payı",
      "cockpit.m.rule_share": "5 dk kuralı",
      "cockpit.m.mean_time_s": "Ort. süre (sn)",
      "cockpit.m.gini_share": "Gini · hizmet",
      "cockpit.m.served": "Hizmet alan kişi",
      "cockpit.m.gini_time": "Gini · süre",
      "cockpit.m.m2_per_person": "m²/kişi",
      "cockpit.m.walk_5m_share": "5 dk yakınlık",
      "cockpit.m.walk_10m_share": "10 dk yakınlık",
      "cockpit.m.euclid_300m_share": "300 m Öklid",
      "cockpit.m.park_area_m2": "Park alanı (m²)",
      "cockpit.m.park_count": "Park sayısı",
      "cockpit.m.mahalle_meeting_mpyy10": "Standardı karşılayan mahalle",
      "cockpit.err": "Pano alınamadı: {msg}",
      "cockpit.xlsx_done": "Çalışma kitabı indirildi.",
      "cockpit.mode_switched": "Kip değişti; portföy kaldırıldı (çözümler koşuya özgüdür).",
      "cockpit.tabs": "Pano görünümleri",
      "cockpit.tab.board": "Pano",
      "cockpit.tab.sens": "Duyarlılık",
      "cockpit.sens.loading": "Duyarlılık koşularının cepheleri okunuyor…",
      "cockpit.sens.intro": "{mode} kipinin birleşik koşusu ({run}) ile yayımlanmış duyarlılık koşularının Pareto cepheleri. Değerler yalnız yayımlanmış sözleşmelerden okunur; yeniden hesaplama yapılmaz.",
      "cockpit.sens.table": "Senaryolara göre cephe",
      "cockpit.sens.col.scen": "Senaryo",
      "cockpit.sens.col.n": "Çözüm",
      "cockpit.sens.col.core": "Çekirdek",
      "cockpit.sens.col.jac": "Çekirdek Jaccard (temele göre)",
      "cockpit.sens.col.overlap": "Temel cephe adaylarının bu cephedeki payı",
      "cockpit.sens.base": "temel",
      "cockpit.sens.boxes": "Amaç değerlerinin dağılımı (en düşük · çeyrekler · ortanca · en yüksek)",
      "cockpit.sens.box_note": "Temel koşu vurgulanır. Erişim eşiği (τ) ve kırılganlık ağırlığı (β) senaryolarında U ve R'nin tanımı değişir; bu kutular temel ile aynı ölçekte doğrudan kıyaslanmaz.",
      "cockpit.sens.changes": "Seçim payı temele göre en çok değişen {n} aday",
      "cockpit.sens.pick": "Senaryo",
      "cockpit.sens.changes_note": "Pay: adayın o senaryonun cephesindeki çözümlerde yer alma oranı. Havuzda olmayan aday listelenmez (Veri yok, 0 sayılmaz).",
      "cockpit.sens.none": "Bu senaryoda temele göre değişen aday yok.",
      "cockpit.sens.up": "artış",
      "cockpit.sens.down": "azalış",
      "cockpit.sens.tooltip": "en düşük {a} · Ç1 {b} · ortanca {c} · Ç3 {d} · en yüksek {e}"
    },
    en: {
      "cockpit.title": "Decision Cockpit",
      "cockpit.subtitle": "Status quo, front, robustness and the selected portfolio on one screen",
      "cockpit.close": "Close the cockpit",
      "cockpit.mode": "Mode",
      "cockpit.mode.gundelik": "Daily",
      "cockpit.mode.afet": "Disaster",
      "cockpit.portfolio": "Portfolio",
      "cockpit.no_portfolio": "No portfolio selected",
      "cockpit.portfolio_hint": "A portfolio selected in the Decision Room or the Pareto explorer is summarised here.",
      "cockpit.clear_portfolio": "Remove the portfolio",
      "cockpit.xlsx": "Download Excel",
      "cockpit.refresh": "Refresh",
      "cockpit.loading": "Preparing the cockpit… The first opening loads the walking network and can take up to half a minute.",
      "cockpit.badge": "Exploratory · the thesis result is the paretiz_core run only",
      "cockpit.run": "Run {run}",
      "cockpit.no_data": "No data",
      "cockpit.reason": "Reason: {r}",
      "cockpit.open_tool": "Open in {tool}",
      "cockpit.sec.sq": "Status quo (FUR)",
      "cockpit.sec.front": "Pareto front",
      "cockpit.sec.robust": "Robustness",
      "cockpit.sec.dual": "Daily and disaster dual role",
      "cockpit.sec.districts": "Park area per person by district",
      "cockpit.sec.portfolio": "Selected portfolio · {sid}",
      "cockpit.k.pop": "Population",
      "cockpit.k.m2pp": "Park area per person",
      "cockpit.k.m2pp_sub": "Plan standard {s} m²/person",
      "cockpit.k.mahalle": "Neighbourhoods meeting the standard",
      "cockpit.k.mahalle_sub": "{n} / {N} neighbourhoods · no data in {nd}",
      "cockpit.k.walk5": "5-min walk proximity",
      "cockpit.k.walk10": "10-min walk proximity",
      "cockpit.k.walk_sub": "Population share · walking network",
      "cockpit.k.served": "Share of population served",
      "cockpit.k.served_sub": "S0000 capacitated allocation",
      "cockpit.k.rule": "5-min rule proxy",
      "cockpit.k.rule_sub": "≤ {s} s to the allocated park",
      "cockpit.k.nsol": "Solutions on the front",
      "cockpit.k.nsol_sub": "{f} feasible · {s} seeds",
      "cockpit.k.size": "Portfolio size",
      "cockpit.k.size_sub": "fewest – most interventions",
      "cockpit.front_note": "The front is a set of mutually non-dominated options; there is no single winner. Ranges are the lowest and highest objective values across all solutions.",
      "cockpit.k.range": "{min} – {max}",
      "cockpit.cls.kararli": "Every scenario",
      "cockpit.cls.kosullu": "Conditional",
      "cockpit.cls.nadir": "Rare",
      "cockpit.robust_sub": "Threshold {thr} · {k} scenarios · {total} candidates",
      "cockpit.top10": "Ten most persistent candidates (mean selection share)",
      "cockpit.minimap": "Location of the ten most persistent candidates",
      "cockpit.dual.g": "Selected on the daily front",
      "cockpit.dual.a": "Selected on the disaster front",
      "cockpit.dual.both": "Selected in both",
      "cockpit.dual.both50": "Share ≥ 0.5 in both",
      "cockpit.dual_top": "Candidates with the highest share in both modes",
      "cockpit.dist_before": "Current",
      "cockpit.dist_after": "After portfolio",
      "cockpit.dist_std": "Standard {s} m²/person",
      "cockpit.radar": "Percentile position on the front",
      "cockpit.radar_note": "Each axis: share of front solutions at or below this value. All objectives are minimised by the model.",
      "cockpit.p.counts": "{c} new parks · {u} upgrades",
      "cockpit.p.equity": "Equity (against S0000)",
      "cockpit.p.equity_none": "No allocation file for this solution.",
      "cockpit.p.standards": "Standards before → after",
      "cockpit.p.phasing": "Phasing (robustness rule)",
      "cockpit.p.phases": "{n} phases",
      "cockpit.p.phases_sub": "{o} phases over budget · total relative cost {c}",
      "cockpit.p.newly": "Newly served persons",
      "cockpit.quintile": "Benefit share by vulnerability quintile",
      "cockpit.q.pop": "Population share",
      "cockpit.q.new": "Share of newly served",
      "cockpit.q.axis": "Q{q}",
      "cockpit.m.served_share": "Served share",
      "cockpit.m.rule_share": "5-min rule",
      "cockpit.m.mean_time_s": "Mean time (s)",
      "cockpit.m.gini_share": "Gini · served",
      "cockpit.m.served": "Persons served",
      "cockpit.m.gini_time": "Gini · time",
      "cockpit.m.m2_per_person": "m²/person",
      "cockpit.m.walk_5m_share": "5-min proximity",
      "cockpit.m.walk_10m_share": "10-min proximity",
      "cockpit.m.euclid_300m_share": "300 m Euclidean",
      "cockpit.m.park_area_m2": "Park area (m²)",
      "cockpit.m.park_count": "Parks",
      "cockpit.m.mahalle_meeting_mpyy10": "Neighbourhoods meeting the standard",
      "cockpit.err": "Cockpit unavailable: {msg}",
      "cockpit.xlsx_done": "Workbook downloaded.",
      "cockpit.mode_switched": "Mode changed; the portfolio was removed (solutions belong to one run).",
      "cockpit.tabs": "Cockpit views",
      "cockpit.tab.board": "Board",
      "cockpit.tab.sens": "Sensitivity",
      "cockpit.sens.loading": "Reading the fronts of the sensitivity runs…",
      "cockpit.sens.intro": "Pareto fronts of the {mode} assembled run ({run}) and its published sensitivity runs. Values are read from published contracts only; nothing is recomputed.",
      "cockpit.sens.table": "Front by scenario",
      "cockpit.sens.col.scen": "Scenario",
      "cockpit.sens.col.n": "Solutions",
      "cockpit.sens.col.core": "Core",
      "cockpit.sens.col.jac": "Core Jaccard (vs base)",
      "cockpit.sens.col.overlap": "Share of base-front candidates on this front",
      "cockpit.sens.base": "base",
      "cockpit.sens.boxes": "Distribution of objective values (lowest · quartiles · median · highest)",
      "cockpit.sens.box_note": "The base run is highlighted. In the access-threshold (τ) and vulnerability-weight (β) scenarios the definitions of U and R change; those boxes are not on the same scale as the base.",
      "cockpit.sens.changes": "{n} candidates whose selection share changes most against the base",
      "cockpit.sens.pick": "Scenario",
      "cockpit.sens.changes_note": "Share: proportion of that scenario's front solutions that include the candidate. Candidates outside the pool are not listed (No data, not counted as 0).",
      "cockpit.sens.none": "No candidate changes against the base in this scenario.",
      "cockpit.sens.up": "increase",
      "cockpit.sens.down": "decrease",
      "cockpit.sens.tooltip": "lowest {a} · Q1 {b} · median {c} · Q3 {d} · highest {e}"
    }
  });

  const S = { open: false, mode: "gundelik", runId: null, solutionId: null, data: null, err: "", loading: false, seq: 0, root: null, ret: null,
    tab: "board", sens: {}, sensLoading: false, sensErr: "", sensScen: null, sensSeq: 0 };
  const SHARE_KEYS = new Set(["served_share", "rule_share", "walk_5m_share", "walk_10m_share", "euclid_300m_share"]);

  /* ---------- formatting ---------- */
  const nd = () => t("cockpit.no_data");
  const num = (v, d = 0) => (v === null || v === undefined || !Number.isFinite(+v)) ? nd() : (+v).toLocaleString(P.locale(), { maximumFractionDigits: d, minimumFractionDigits: 0 });
  const pct = (v, d = 0) => {
    if (v === null || v === undefined || !Number.isFinite(+v)) return nd();
    const s = (100 * v).toLocaleString(P.locale(), { maximumFractionDigits: d });
    return ext.lang() === "en" ? `${s}%` : `%${s}`;
  };
  const metric = (key, v) => SHARE_KEYS.has(key) ? pct(v, 1) : key.startsWith("gini") ? num(v, 3) : key === "mean_time_s" ? num(v, 1) : key === "m2_per_person" ? num(v, 2) : num(v, 0);
  const signed = (key, v) => {
    if (v === null || v === undefined || !Number.isFinite(+v)) return nd();
    const sgn = v > 0 ? "+" : v < 0 ? "−" : "±";
    if (SHARE_KEYS.has(key)) return `${sgn}${Math.abs(100 * v).toLocaleString(P.locale(), { maximumFractionDigits: 2 })} ${ext.lang() === "en" ? "pp" : "yp"}`;
    return sgn + metric(key, Math.abs(v));
  };
  const district = k => k ? (ext.districtName ? ext.districtName(k) : k) : nd();
  const toolTitle = id => { const x = ext.listTools().find(d => d.id === id); return x ? x.title : null; };
  const objLabel = o => (o.label_key && P.t(o.label_key) !== o.label_key) ? P.t(o.label_key) : (o.label || o.key);
  // Labels from the shared table already start with the symbol ("U · …"); add it only when missing.
  const objName = o => { const l = objLabel(o); return l.charAt(0) === String(o.symbol || "").charAt(0) ? l : `${o.symbol} · ${l}`; };
  const unitLabel = o => (o.unit_key && P.t(o.unit_key) !== o.unit_key) ? P.t(o.unit_key) : (o.unit || "");

  /* ---------- tiles ---------- */
  function link(tool) {
    const title = tool && toolTitle(tool);
    return title ? `<button type="button" class="ck-link" data-ck="tool" data-tool="${esc(tool)}">${esc(t("cockpit.open_tool", { tool: title }))} →</button>` : "";
  }
  function kpi(label, value, sub, extra = "") {
    return `<div class="ck-kpi${extra}"><span class="ck-kpi-l">${esc(label)}</span><b class="ck-kpi-v">${esc(value)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</div>`;
  }
  function section(title, tile, inner, cls = "") {
    const body = !tile || tile.status !== "ok"
      ? `<p class="ck-nd"><span class="ck-nd-b">${esc(nd())}</span> ${tile && tile.reason ? esc(t("cockpit.reason", { r: tile.reason })) : ""}</p>`
      : inner(tile.data);
    return `<section class="ck-card ${cls}"><header class="ck-card-h"><h3>${esc(title)}</h3>${link(tile && tile.tool)}</header>${body}</section>`;
  }

  function sqCard(tiles) {
    const a = tiles.sq_standards, b = tiles.sq_service;
    const left = a && a.status === "ok" ? (d => kpi(t("cockpit.k.pop"), num(d.pop), "") +
      kpi(t("cockpit.k.m2pp"), `${num(d.m2_per_person, 2)} m²`, t("cockpit.k.m2pp_sub", { s: num(d.standard_m2) }), d.m2_per_person !== null && d.m2_per_person < d.standard_m2 ? " ck-warn" : "") +
      kpi(t("cockpit.k.mahalle"), num(d.mahalle_meeting), t("cockpit.k.mahalle_sub", { n: num(d.mahalle_meeting), N: num((d.mahalle_meeting || 0) + (d.mahalle_failing || 0)), nd: num(d.mahalle_no_data) })) +
      kpi(t("cockpit.k.walk5"), pct(d.walk_5m_share, 1), t("cockpit.k.walk_sub")) +
      kpi(t("cockpit.k.walk10"), pct(d.walk_10m_share, 1), t("cockpit.k.walk_sub")))(a.data)
      : kpi(t("cockpit.k.m2pp"), nd(), a && a.reason ? t("cockpit.reason", { r: a.reason }) : "", " ck-kpi-nd");
    const right = b && b.status === "ok" ? (d => kpi(t("cockpit.k.served"), pct(d.served_share, 1), t("cockpit.k.served_sub")) +
      kpi(t("cockpit.k.rule"), pct(d.rule_share, 1), t("cockpit.k.rule_sub", { s: num(d.rule_s) })))(b.data)
      : kpi(t("cockpit.k.served"), nd(), b && b.reason ? t("cockpit.reason", { r: b.reason }) : "", " ck-kpi-nd");
    return `<section class="ck-card ck-wide"><header class="ck-card-h"><h3>${esc(t("cockpit.sec.sq"))}</h3>${link("standards")}${link("equity")}</header>
      <div class="ck-kpis">${left}${right}</div></section>`;
  }

  function frontCard(tile) {
    return section(t("cockpit.sec.front"), tile, d => `<div class="ck-kpis">
        ${kpi(t("cockpit.k.nsol"), num(d.n_solutions), t("cockpit.k.nsol_sub", { f: num(d.n_feasible), s: num(d.seeds) }))}
        ${kpi(t("cockpit.k.size"), `${num(d.size_min)} – ${num(d.size_max)}`, t("cockpit.k.size_sub"))}</div>
      <ul class="ck-objs">${d.objectives.map(o => `<li><span class="ck-obj-n">${esc(objName(o))}</span>
        <span class="ck-obj-r">${esc(t("cockpit.k.range", { min: num(o.min, 2), max: num(o.max, 2) }))} <small>${esc(unitLabel(o))}</small></span></li>`).join("")}</ul>
      <p class="ck-note">${esc(t("cockpit.front_note"))}</p>`);
  }

  function robustCard(tile, outline) {
    return section(t("cockpit.sec.robust"), tile, d => `<div class="ck-kpis ck-kpis-3">
        ${["kararli", "kosullu", "nadir"].map(c => kpi(t(`cockpit.cls.${c}`), num(d.counts[c]), "", ` ck-cls-${c}`)).join("")}</div>
      <p class="ck-note">${esc(t("cockpit.robust_sub", { thr: num(d.threshold, 2), k: num(d.n_scenarios), total: num(d.counts.total) }))}</p>
      <div class="ck-split"><div><h4>${esc(t("cockpit.top10"))}</h4><ol class="ck-top">${d.top.map((c, i) => `<li>
          <span class="ck-rank" aria-hidden="true">${i + 1}</span><code>${esc(c.candidate_id)}</code>
          <span class="ck-place">${esc(district(c.district))}</span><b>${esc(pct(c.mean_share))}</b></li>`).join("")}</ol></div>
        <figure class="ck-mini"><figcaption>${esc(t("cockpit.minimap"))}</figcaption>${miniMap(outline, d.top)}</figure></div>`);
  }

  function dualCard(tile) {
    return section(t("cockpit.sec.dual"), tile, d => {
      const c = d.counts || {};
      return `<div class="ck-kpis">${kpi(t("cockpit.dual.g"), num(c.gundelik_selected), "")}${kpi(t("cockpit.dual.a"), num(c.afet_selected), "")}
        ${kpi(t("cockpit.dual.both"), num(c.both_selected), "")}${kpi(t("cockpit.dual.both50"), num(c.both_ge_50), "")}</div>
        <h4>${esc(t("cockpit.dual_top"))}</h4>
        <table class="ck-table"><thead><tr><th scope="col">ID</th><th scope="col">${esc(t("cockpit.mode.gundelik"))}</th><th scope="col">${esc(t("cockpit.mode.afet"))}</th></tr></thead>
        <tbody>${(d.top || []).map(x => `<tr><td><code>${esc(x.candidate_id)}</code> <small>${esc(district(x.district))}</small></td><td>${esc(pct(x.gundelik_share))}</td><td>${esc(pct(x.afet_share))}</td></tr>`).join("")}</tbody></table>`;
    });
  }

  function districtCard(tile) {
    return section(t("cockpit.sec.districts"), tile, () => `<div class="ck-chart ck-chart-tall" data-chart="districts" role="img" aria-label="${esc(t("cockpit.sec.districts"))}"></div>`, "ck-wide");
  }

  function portfolioCards(tiles, sid) {
    if (!sid) return `<section class="ck-card ck-wide ck-empty"><h3>${esc(t("cockpit.portfolio"))}</h3><p class="ck-note">${esc(t("cockpit.portfolio_hint"))}</p></section>`;
    const pos = section(t("cockpit.radar"), tiles.p_position, d => `<p class="ck-note">${esc(t("cockpit.p.counts", { c: num(d.n_create), u: num(d.n_upgrade) }))}</p>
      <div class="ck-chart" data-chart="radar" role="img" aria-label="${esc(t("cockpit.radar"))}"></div>
      <table class="ck-table"><tbody>${d.objectives.map(o => `<tr><th scope="row">${esc(objName(o))}</th><td>${esc(num(o.value, 2))}</td><td><b>${esc(pct(o.share_at_or_below))}</b></td></tr>`).join("")}</tbody></table>
      <p class="ck-note">${esc(t("cockpit.radar_note"))}</p>`);
    const eqTile = tiles.p_equity;
    const eq = section(t("cockpit.p.equity"), eqTile, d => `<table class="ck-table"><thead><tr><th scope="col"></th><th scope="col">S0000</th><th scope="col">${esc(sid)}</th><th scope="col">Δ</th></tr></thead>
      <tbody>${d.metrics.map(m => `<tr><th scope="row">${esc(t(`cockpit.m.${m.key}`))}</th><td>${esc(metric(m.key, m.before))}</td><td>${esc(metric(m.key, m.after))}</td><td>${esc(signed(m.key, m.diff))}</td></tr>`).join("")}</tbody></table>
      <div class="ck-kpis">${kpi(t("cockpit.p.newly"), num(d.newly_served), "")}</div>
      <div class="ck-chart" data-chart="quintile" role="img" aria-label="${esc(t("cockpit.quintile"))}"></div>`);
    const st = section(t("cockpit.p.standards"), tiles.p_standards, d => `<table class="ck-table"><thead><tr><th scope="col"></th><th scope="col">${esc(t("cockpit.dist_before"))}</th><th scope="col">${esc(t("cockpit.dist_after"))}</th><th scope="col">Δ</th></tr></thead>
      <tbody>${d.rows.map(r => `<tr><th scope="row">${esc(t(`cockpit.m.${r.key}`))}</th><td>${esc(metric(r.key, r.before))}</td><td>${esc(metric(r.key, r.after))}</td><td>${esc(signed(r.key, r.diff))}</td></tr>`).join("")}</tbody></table>`);
    const ph = section(t("cockpit.p.phasing"), tiles.p_phasing, d => `<div class="ck-kpis">${kpi("", t("cockpit.p.phases", { n: num(d.n_phases) }),
        t("cockpit.p.phases_sub", { o: num(d.n_overrun_phases), c: num(d.total_cost_proxy) }))}</div>
      <ol class="ck-phases">${d.phases.map(p => `<li${p.overrun ? ' class="ck-over"' : ""}><b>${esc(ext.lang() === "en" ? p.label_en : p.label_tr)}</b>
        <span>${esc(num(p.n_candidates))} · ${esc(num(p.phase_cost))}</span></li>`).join("")}</ol>`);
    return `<h2 class="ck-sec-title">${esc(t("cockpit.sec.portfolio", { sid }))}</h2><div class="ck-grid">${pos}${eq}${st}${ph}</div>`;
  }

  /* ---------- mini map (inline SVG, EPSG:4326 with cos-lat scaling) ---------- */
  function miniMap(outline, pts) {
    const feats = (outline && outline.features) || [];
    const coords = [];
    const walk = c => { if (typeof c[0] === "number") coords.push(c); else c.forEach(walk); };
    feats.forEach(f => walk(f.geometry.coordinates));
    pts.forEach(p => { if (Number.isFinite(p.lon) && Number.isFinite(p.lat)) coords.push([p.lon, p.lat]); });
    if (!coords.length) return `<p class="ck-nd"><span class="ck-nd-b">${esc(nd())}</span></p>`;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    coords.forEach(([x, y]) => { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); });
    const k = Math.cos(((y0 + y1) / 2) * Math.PI / 180), W = 320, pad = 8;
    const sx = (W - 2 * pad) / ((x1 - x0) * k || 1), H = Math.round((y1 - y0) * sx + 2 * pad);
    const X = x => (pad + (x - x0) * k * sx).toFixed(1), Y = y => (pad + (y1 - y) * sx).toFixed(1);
    const ring = r => "M" + r.map(([x, y]) => `${X(x)},${Y(y)}`).join("L") + "Z";
    const paths = feats.map(f => {
      const g = f.geometry, polys = g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
      return `<path d="${polys.map(p => p.map(ring).join("")).join("")}"><title>${esc(district(f.properties.ilce_key))}</title></path>`;
    }).join("");
    const dots = pts.map((p, i) => Number.isFinite(p.lon) && Number.isFinite(p.lat)
      ? `<g class="ck-dot"><circle cx="${X(p.lon)}" cy="${Y(p.lat)}" r="7"/><text x="${X(p.lon)}" y="${Y(p.lat)}" dy="3.4">${i + 1}</text><title>${esc(p.candidate_id)}</title></g>` : "").join("");
    return `<svg class="ck-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t("cockpit.minimap"))}"><g class="ck-dist">${paths}</g>${dots}</svg>`;
  }

  /* ---------- charts ---------- */
  function drawCharts() {
    if (!S.root || !S.data) return;
    const tiles = S.data.tiles;
    const dEl = S.root.querySelector("[data-chart=districts]");
    if (dEl && tiles.districts && tiles.districts.status === "ok") {
      const d = tiles.districts.data, rows = d.rows;
      const names = rows.map(r => district(r.ilce_key));
      const series = [{ name: t("cockpit.dist_before"), type: "bar", data: rows.map(r => r.m2_per_person_before), barMaxWidth: 18,
        markLine: { symbol: "none", silent: true, data: [{ yAxis: d.standard_m2, name: t("cockpit.dist_std", { s: num(d.standard_m2) }) }],
          label: { formatter: t("cockpit.dist_std", { s: num(d.standard_m2) }), position: "insideStartTop", fontSize: 11 }, lineStyle: { type: "dashed", color: "#c96e52", width: 1.5 } } }];
      if (d.portfolio_applied) series.push({ name: t("cockpit.dist_after"), type: "bar", data: rows.map(r => r.m2_per_person_after), barMaxWidth: 18 });
      ext.chart(dEl, th => ({
        grid: { left: 44, right: 12, top: 30, bottom: 58 }, tooltip: { trigger: "axis", valueFormatter: v => v === null || v === undefined ? nd() : `${num(v, 2)} m²` },
        legend: { top: 0, textStyle: { color: th.text, fontSize: 11 } },
        xAxis: { type: "category", data: names, axisLabel: { color: th.muted, rotate: 35, fontSize: 11, interval: 0 }, axisLine: { lineStyle: { color: th.grid } } },
        yAxis: { type: "value", name: "m²/" + (ext.lang() === "en" ? "person" : "kişi"), nameTextStyle: { color: th.muted, fontSize: 11 }, axisLabel: { color: th.muted, fontSize: 11 }, splitLine: { lineStyle: { color: th.grid } } },
        series
      }));
    }
    const rEl = S.root.querySelector("[data-chart=radar]");
    if (rEl && tiles.p_position && tiles.p_position.status === "ok") {
      const objs = tiles.p_position.data.objectives;
      ext.chart(rEl, th => ({
        tooltip: { trigger: "item" },
        radar: { indicator: objs.map(o => ({ name: o.symbol, max: 100 })), radius: "66%", splitNumber: 4,
          axisName: { color: th.text, fontSize: 12, fontWeight: 600 }, splitLine: { lineStyle: { color: th.grid } }, splitArea: { show: false }, axisLine: { lineStyle: { color: th.grid } } },
        series: [{ type: "radar", name: S.data.solution_id, data: [{ value: objs.map(o => o.share_at_or_below === null ? null : Math.round(100 * o.share_at_or_below)), name: S.data.solution_id }],
          areaStyle: { opacity: 0.25 }, symbolSize: 5, lineStyle: { width: 2 } }]
      }));
    }
    const qEl = S.root.querySelector("[data-chart=quintile]");
    if (qEl && tiles.p_equity && tiles.p_equity.status === "ok") {
      const q = tiles.p_equity.data.quintiles;
      ext.chart(qEl, th => ({
        grid: { left: 40, right: 10, top: 34, bottom: 26 }, legend: { top: 0, textStyle: { color: th.text, fontSize: 11 } },
        tooltip: { trigger: "axis", valueFormatter: v => v === null || v === undefined ? nd() : `${num(v, 1)}%` },
        xAxis: { type: "category", data: q.map(x => t("cockpit.q.axis", { q: x.quintile })), axisLabel: { color: th.muted, fontSize: 11 } },
        yAxis: { type: "value", axisLabel: { color: th.muted, fontSize: 11, formatter: "{value}%" }, splitLine: { lineStyle: { color: th.grid } } },
        series: [{ name: t("cockpit.q.pop"), type: "bar", data: q.map(x => x.pop_share === null ? null : 100 * x.pop_share), itemStyle: { color: th.muted }, barMaxWidth: 16 },
          { name: t("cockpit.q.new"), type: "bar", data: q.map(x => x.share_of_newly_served === null ? null : 100 * x.share_of_newly_served), barMaxWidth: 16 }]
      }));
    }
  }
  function disposeCharts() {
    if (!S.root || !window.echarts) return;
    S.root.querySelectorAll("[data-chart]").forEach(el => { const c = window.echarts.getInstanceByDom(el); if (c) c.dispose(); });
  }

  /* ---------- render ---------- */
  function paintBar() {
    const bar = S.root.querySelector(".ck-bar");
    // keep keyboard focus on the same control when the bar is repainted (tab switch, loading state)
    const active = document.activeElement && bar.contains(document.activeElement) ? document.activeElement : null;
    const focusKey = active ? (active.id ? `#${active.id}` : active.dataset.ck ? `[data-ck="${active.dataset.ck}"]${active.dataset.mode ? `[data-mode="${active.dataset.mode}"]` : ""}` : null) : null;
    requestAnimationFrame(() => { if (focusKey && S.root) { const el = S.root.querySelector(`.ck-bar ${focusKey}`); if (el && document.activeElement !== el) el.focus({ preventScroll: true }); } });
    const sid = S.solutionId;
    bar.innerHTML = `<h2 class="ck-title" id="ckTitle">${esc(t("cockpit.title"))}</h2>
      <span class="ck-badge">${esc(t("cockpit.badge"))}</span>
      <div class="ck-seg" role="group" aria-label="${esc(t("cockpit.mode"))}">${["gundelik", "afet"].map(m =>
        `<button type="button" data-ck="mode" data-mode="${m}" aria-pressed="${S.mode === m}">${esc(t(`cockpit.mode.${m}`))}</button>`).join("")}</div>
      <span class="ck-pf">${esc(t("cockpit.portfolio"))}: <b>${esc(sid || t("cockpit.no_portfolio"))}</b>
        ${sid ? `<button type="button" class="ck-iconbtn" data-ck="clear" aria-label="${esc(t("cockpit.clear_portfolio"))}" title="${esc(t("cockpit.clear_portfolio"))}">×</button>` : ""}</span>
      <span class="ck-spacer"></span>
      <button type="button" class="ck-btn" data-ck="refresh"${S.loading ? " disabled" : ""}>${esc(t("cockpit.refresh"))}</button>
      <button type="button" class="ck-btn ck-primary" data-ck="xlsx"${S.loading || !S.data ? " disabled" : ""}>${esc(t("cockpit.xlsx"))}</button>
      <button type="button" class="ck-close" data-ck="close" aria-label="${esc(t("cockpit.close"))}" title="${esc(t("cockpit.close"))}">×</button>
      <div class="ck-tabs" role="tablist" aria-label="${esc(t("cockpit.tabs"))}">${["board", "sens"].map(k =>
        `<button type="button" role="tab" id="ck-tab-${k}" data-ck="tab" data-tab="${k}" aria-selected="${S.tab === k}" aria-controls="ck-panel" tabindex="${S.tab === k ? 0 : -1}">${esc(t(`cockpit.tab.${k}`))}</button>`).join("")}</div>`;
  }
  function paintBody() {
    disposeCharts();
    const body = S.root.querySelector(".ck-body");
    body.setAttribute("aria-labelledby", `ck-tab-${S.tab}`);
    if (S.tab === "sens") { paintSens(body); return; }
    if (S.loading && !S.data) { body.innerHTML = `<p class="ck-loading" role="status">${esc(t("cockpit.loading"))}</p>`; return; }
    if (S.err && !S.data) { body.innerHTML = `<p class="ck-err" role="alert">${esc(t("cockpit.err", { msg: S.err }))}</p>`; return; }
    if (!S.data) { body.innerHTML = ""; return; }
    const d = S.data, tl = d.tiles;
    body.innerHTML = `${S.loading ? `<p class="ck-loading" role="status">${esc(t("cockpit.loading"))}</p>` : ""}
      ${S.err ? `<p class="ck-err" role="alert">${esc(t("cockpit.err", { msg: S.err }))}</p>` : ""}
      <p class="ck-run">${esc(t("cockpit.run", { run: d.run_id }))}</p>
      <div class="ck-grid">${sqCard(tl)}${frontCard(tl.front)}${robustCard(tl.robustness, d.outline)}${dualCard(tl.dual_role)}${districtCard(tl.districts)}</div>
      ${portfolioCards(tl, d.solution_id)}`;
    requestAnimationFrame(drawCharts);
  }
  function paint() { if (!S.root) return; paintBar(); paintBody(); }

  async function load() {
    const seq = ++S.seq;
    S.loading = true; S.err = ""; paint();
    const q = new URLSearchParams();
    if (S.runId) q.set("run_id", S.runId); else q.set("mode", S.mode);
    if (S.solutionId) q.set("solution_id", S.solutionId);
    try {
      const res = await ext.api(`${API}/summary?${q}`);
      if (seq !== S.seq) return;
      S.data = res; S.mode = res.mode || S.mode; S.runId = res.run_id;
    } catch (e) {
      if (seq !== S.seq) return;
      S.err = e.message;
    }
    S.loading = false;
    paint();
  }

  async function downloadXlsx() {
    if (!S.data) return;
    const q = new URLSearchParams({ run_id: S.data.run_id, lang: ext.lang() === "en" ? "en" : "tr" });
    if (S.data.solution_id) q.set("solution_id", S.data.solution_id);
    try {
      const res = await fetch(`${API}/summary.xlsx?${q}`);
      if (!res.ok) { let m = res.statusText; try { m = (await res.json()).detail || m; } catch (_) { /* keep */ } throw new Error(m); }
      const blob = await res.blob();
      const mm = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "");
      ext.download(mm ? mm[1] : "paretiz-karar-panosu.xlsx", blob);
      ext.toast(t("cockpit.xlsx_done"));
    } catch (e) { ext.toast(t("cockpit.err", { msg: e.message })); }
  }

  /* ---------- sensitivity tab ---------- */
  function setTab(tab) {
    if (tab === S.tab) return;
    S.tab = tab;
    paint();
    if (tab === "sens" && !S.sens[S.mode]) loadSens();
    if (tab === "board" && !S.data && !S.loading) load();
  }
  async function loadSens() {
    const mode = S.mode, seq = ++S.sensSeq;
    S.sensLoading = true; S.sensErr = ""; if (S.root) paintBody();
    try {
      const res = await ext.api(`${API}/sensitivity?mode=${encodeURIComponent(mode)}`);
      if (seq !== S.sensSeq) return;
      S.sens[mode] = res;
      if (!S.sensScen || !res.scenarios.some(x => x.key === S.sensScen && !x.is_base)) {
        const first = res.scenarios.find(x => !x.is_base && x.status === "ok");
        S.sensScen = first ? first.key : null;
      }
    } catch (e) {
      if (seq !== S.sensSeq) return;
      S.sensErr = e.message;
    }
    S.sensLoading = false;
    if (S.root) paint();
  }
  const scenLabel = x => (ext.lang() === "en" ? x.label_en : x.label_tr) || x.key;
  const objTitle = k => { const key = k === "C" ? "obj.C_mean" : `obj.${k}`; const v = P.t(key); return v !== key ? v : k; };
  function paintSens(body) {
    const d = S.sens[S.mode];
    if (!d) {
      body.innerHTML = S.sensErr ? `<p class="ck-err" role="alert">${esc(t("cockpit.err", { msg: S.sensErr }))}</p>`
        : `<p class="ck-loading" role="status">${esc(t("cockpit.sens.loading"))}</p>`;
      return;
    }
    const rows = d.scenarios.map(x => {
      const nd_ = x.status !== "ok";
      return `<tr class="${x.is_base ? "ck-base" : ""}"><th scope="row">${esc(scenLabel(x))}${x.is_base ? ` <small>(${esc(t("cockpit.sens.base"))})</small>` : ""}
          ${nd_ ? `<br><small class="ck-nd-b" title="${esc(x.reason || "")}">${esc(nd())}</small>` : ""}</th>
        <td>${esc(num(x.n_solutions))}</td><td>${esc(num(x.core_size))}</td><td>${esc(num(x.jaccard_core_vs_base, 2))}</td>
        <td>${esc(pct(x.base_overlap_share))}</td></tr>`;
    }).join("");
    body.innerHTML = `${S.sensLoading ? `<p class="ck-loading" role="status">${esc(t("cockpit.sens.loading"))}</p>` : ""}
      <p class="ck-note ck-sens-intro">${esc(t("cockpit.sens.intro", { mode: t(`cockpit.mode.${d.mode}`), run: d.assembled_run_id }))}</p>
      <div class="ck-grid">
        <section class="ck-card ck-wide"><header class="ck-card-h"><h3>${esc(t("cockpit.sens.table"))}</h3>${link("robust")}</header>
          <div class="ck-tw"><table class="ck-table ck-sens-table"><thead><tr><th scope="col">${esc(t("cockpit.sens.col.scen"))}</th>
            <th scope="col">${esc(t("cockpit.sens.col.n"))}</th><th scope="col">${esc(t("cockpit.sens.col.core"))}</th>
            <th scope="col">${esc(t("cockpit.sens.col.jac"))}</th><th scope="col">${esc(t("cockpit.sens.col.overlap"))}</th></tr></thead>
            <tbody>${rows}</tbody></table></div></section>
        <section class="ck-card ck-wide"><header class="ck-card-h"><h3>${esc(t("cockpit.sens.boxes"))}</h3></header>
          <div class="ck-box-grid">${d.objective_keys.map(k => `<figure class="ck-box"><figcaption>${esc(objTitle(k))}</figcaption>
            <div class="ck-chart ck-chart-box" data-chart="box-${esc(k)}" role="img" aria-label="${esc(objTitle(k))}"></div></figure>`).join("")}</div>
          <p class="ck-note">${esc(t("cockpit.sens.box_note"))}</p></section>
        <section class="ck-card ck-wide" data-role="changes"></section>
      </div>`;
    paintChanges();
    requestAnimationFrame(drawSensCharts);
  }
  function paintChanges() {
    const d = S.sens[S.mode];
    const host = S.root && S.root.querySelector("[data-role=changes]");
    if (!d || !host) return;
    const scen = d.scenarios.filter(x => !x.is_base);
    const cur = scen.find(x => x.key === S.sensScen) || scen[0];
    const list = (cur && cur.top_changes) || [];
    host.innerHTML = `<header class="ck-card-h"><h3>${esc(t("cockpit.sens.changes", { n: 10 }))}</h3>${link("robust")}</header>
      <label class="ck-inline"><span>${esc(t("cockpit.sens.pick"))}</span>
        <select data-ck="sens-scen">${scen.map(x => `<option value="${esc(x.key)}"${cur && x.key === cur.key ? " selected" : ""}>${esc(scenLabel(x))}</option>`).join("")}</select></label>
      ${list.length ? `<ol class="ck-changes">${list.map(c => {
        const up = c.delta > 0;
        return `<li class="${up ? "ck-up" : "ck-down"}"><span class="ck-arrow" aria-label="${esc(t(up ? "cockpit.sens.up" : "cockpit.sens.down"))}">${up ? "↑" : "↓"}</span>
          <code>${esc(c.candidate_id)}</code><span class="ck-place">${esc(district(c.district))}</span>
          <span class="ck-shares">${esc(pct(c.base_share))} → ${esc(pct(c.scenario_share))}</span>
          <b>${esc((up ? "+" : "−") + num(Math.abs(100 * c.delta), 0))} ${ext.lang() === "en" ? "pp" : "yp"}</b></li>`;
      }).join("")}</ol>` : `<p class="ck-nd"><span class="ck-nd-b">${esc(nd())}</span> ${esc(t("cockpit.sens.none"))}</p>`}
      <p class="ck-note">${esc(t("cockpit.sens.changes_note"))}</p>`;
  }
  function drawSensCharts() {
    const d = S.sens[S.mode];
    if (!S.root || !d || S.tab !== "sens") return;
    const scen = d.scenarios;
    d.objective_keys.forEach(k => {
      const el = S.root.querySelector(`[data-chart="box-${k}"]`);
      if (!el) return;
      const cats = scen.map(scenLabel);
      ext.chart(el, th => ({
        grid: { left: 118, right: 14, top: 8, bottom: 26 },
        tooltip: { trigger: "item", formatter: p => {
          const v = Array.isArray(p.value) ? p.value.slice(-5) : null;
          return `${esc(p.name)}<br>${v ? esc(t("cockpit.sens.tooltip", { a: num(v[0], 2), b: num(v[1], 2), c: num(v[2], 2), d: num(v[3], 2), e: num(v[4], 2) })) : esc(nd())}`;
        } },
        yAxis: { type: "category", data: cats, inverse: true, axisLabel: { color: th.text, fontSize: 11, width: 110, overflow: "truncate" }, axisLine: { lineStyle: { color: th.grid } } },
        xAxis: { type: "value", scale: true, axisLabel: { color: th.muted, fontSize: 10, hideOverlap: true, formatter: v => num(v, Math.abs(v) < 10 ? 2 : 0) },
          splitLine: { lineStyle: { color: th.grid } } },
        series: [{ type: "boxplot", boxWidth: [6, 14], data: scen.map((x, i) => {
          const o = x.objectives && x.objectives[k];
          const val = o && o.min !== null ? [o.min, o.q1, o.median, o.q3, o.max] : [];
          return x.is_base ? { name: cats[i], value: val, itemStyle: { color: "rgba(201,110,82,.35)", borderColor: "#c96e52", borderWidth: 2 } }
            : { name: cats[i], value: val, itemStyle: { color: th.bg, borderColor: th.palette[0], borderWidth: 1.3 } };
        }) }]
      }));
    });
  }

  /* ---------- overlay ---------- */
  function onClick(ev) {
    const el = ev.target.closest("[data-ck]");
    if (!el) return;
    const act = el.dataset.ck;
    if (act === "close") close();
    else if (act === "refresh") { if (S.tab === "sens") { delete S.sens[S.mode]; loadSens(); } else load(); }
    else if (act === "tab") setTab(el.dataset.tab);
    else if (act === "xlsx") downloadXlsx();
    else if (act === "clear") { S.solutionId = null; load(); }
    else if (act === "mode") {
      const m = el.dataset.mode;
      if (m === S.mode && !S.runId) return;
      const had = !!S.solutionId;
      S.mode = m; S.runId = null; S.solutionId = null; S.data = null;
      if (had) ext.toast(t("cockpit.mode_switched"));
      if (S.tab === "sens") { S.sensScen = null; paint(); loadSens(); } else load();
    } else if (act === "tool") {
      const id = el.dataset.tool;
      close();
      ext.open(id);
    }
  }
  function build() {
    const host = document.getElementById("scene") || document.body;
    const root = document.createElement("div");
    root.className = "ck-overlay" + (NARROW.matches ? " ck-narrow" : "");
    root.id = "cockpitOverlay";
    root.setAttribute("role", "dialog"); root.setAttribute("aria-modal", "true"); root.setAttribute("aria-labelledby", "ckTitle"); root.tabIndex = -1;
    root.innerHTML = `<div class="ck-bar"></div><div class="ck-body" id="ck-panel" role="tabpanel"></div>`;
    root.addEventListener("change", ev => { if (ev.target.dataset.ck === "sens-scen") { S.sensScen = ev.target.value; paintChanges(); } });
    root.addEventListener("click", onClick);
    root.addEventListener("keydown", ev => {
      if (ev.key === "Escape") { ev.stopPropagation(); close(); return; }
      const tab = ev.target.closest && ev.target.closest("[role=tab]");
      if (tab && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) {
        ev.preventDefault();
        tab.blur();
        setTab(S.tab === "board" ? "sens" : "board");
        const nt = S.root.querySelector(`#ck-tab-${S.tab}`);
        if (nt) nt.focus();
      }
    });
    host.appendChild(root);
    S.root = root;
  }
  function open(args) {
    if (args && args.solution_id) { S.solutionId = String(args.solution_id); if (args.run_id) S.runId = String(args.run_id); }
    if (S.open) { S.root.focus({ preventScroll: true }); return; }
    S.ret = document.activeElement;
    S.open = true;
    build();
    S.root.focus({ preventScroll: true });
    if (S.data && S.data.run_id === S.runId && (S.data.solution_id || null) === S.solutionId) paint();
    else load();
  }
  function close() {
    if (!S.open) return;
    disposeCharts();
    S.open = false;
    if (S.root) S.root.remove();
    S.root = null;
    if (S.ret && S.ret.isConnected && S.ret.getClientRects().length) S.ret.focus({ preventScroll: true });
  }

  document.addEventListener("keydown", ev => { if (ev.key === "Escape" && S.open && S.root && !S.root.contains(ev.target)) { ev.stopPropagation(); close(); } }, true);
  if (NARROW.addEventListener) NARROW.addEventListener("change", () => { if (S.root) S.root.classList.toggle("ck-narrow", NARROW.matches); });
  ext.on("portfolio", d => {
    if (!d || !d.solution_id) return;
    S.solutionId = String(d.solution_id);
    if (d.run_id) S.runId = String(d.run_id);
    if (S.open) load();
  });
  ext.on("lang", () => { if (S.open) paint(); });
  ext.on("theme", () => { if (S.open) { disposeCharts(); requestAnimationFrame(S.tab === "sens" ? drawSensCharts : drawCharts); } });

  ext.register({
    id: ID, icon: "▣", titleKey: "cockpit.title", subtitleKey: "cockpit.subtitle",
    keywords: ["pano", "karar panosu", "gösterge", "dashboard", "cockpit", "özet", "kpi", "excel"],
    open
  });
})();
