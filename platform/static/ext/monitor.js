/* PARETİZ ext module: monitor — Uygulama İzleme / Implementation Monitoring.
 *
 * After a portfolio is adopted, planners track each intervention: status, planned and
 * actual dates, responsible unit, realised cost (entered; kept apart from the model's
 * relative cost proxy), notes and attachment links. Plans are built from a published
 * portfolio (optionally with its phasing) and every change is written to an
 * append-only SHA-256 chained log. Map geometry comes from the published portfolio
 * endpoint. Backend: /api/v1/ext/monitor/* (api/extensions/monitor.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = s => ext.esc(s == null ? "" : String(s));
  const API = "/api/v1/ext/monitor";
  const SRC = "ext-monitor-src";
  const STATUSES = ["planlandi", "proje", "ihale", "yapimda", "tamamlandi", "askida", "iptal"];
  const COLORS = { planlandi: "#7a8b99", proje: "#5b7fb8", ihale: "#9a6fb0", yapimda: "#cf9836", tamamlandi: "#1f9b8e", askida: "#c96e52", iptal: "#5c544c" };
  const RULES = ["saglamlik", "erisim_maliyet", "ilce_dengesi"];
  const PHASE_COLORS = ["#5ec4b6", "#1f9b8e", "#197387", "#2e5984", "#4c4b8f", "#6a3d82"];
  const TABS = ["summary", "timeline", "table", "new"];

  ext.strings({
    tr: {
      "mon.title": "Uygulama İzleme",
      "mon.subtitle": "Kabul edilen portföyde her müdahalenin durumu, takvimi ve gerçekleşen maliyeti",
      "mon.plan": "İzleme planı",
      "mon.no_plans": "Henüz izleme planı yok. Yeni plan sekmesinden yayımlanmış bir portföyle başlayın.",
      "mon.tab.summary": "İlerleme",
      "mon.tab.timeline": "Takvim",
      "mon.tab.table": "Müdahaleler",
      "mon.tab.new": "Yeni plan",
      "mon.st.planlandi": "Planlandı",
      "mon.st.proje": "Proje",
      "mon.st.ihale": "İhale",
      "mon.st.yapimda": "Yapımda",
      "mon.st.tamamlandi": "Tamamlandı",
      "mon.st.askida": "Askıya alındı",
      "mon.st.iptal": "İptal",
      "mon.rule.saglamlik": "Sağlamlık (seçim sıklığı)",
      "mon.rule.erisim_maliyet": "Erişim kazancı / bağıl maliyet",
      "mon.rule.ilce_dengesi": "İlçe dengesi",
      "mon.run": "Yayımlanmış koşu",
      "mon.solution": "Çözüm",
      "mon.n_sel": "{n} müdahale",
      "mon.name": "Plan adı",
      "mon.name_ph": "ör. 2027–2029 park yatırımları",
      "mon.use_phasing": "Etaplama ile kur",
      "mon.rule": "Etaplama kuralı",
      "mon.n_phases": "Etap sayısı",
      "mon.start": "Başlangıç tarihi",
      "mon.months": "Etap süresi (ay)",
      "mon.dates_note": "Başlangıç tarihi girilirse her müdahalenin planlanan tarihleri etap pencerelerinden doldurulur; sonradan tek tek değiştirilebilir.",
      "mon.create": "Planı oluştur",
      "mon.creating": "Plan kuruluyor…",
      "mon.created": "İzleme planı oluşturuldu: {name}",
      "mon.from_event": "{sid} portföyü yeni plan formuna aktarıldı.",
      "mon.limit_note": "En çok {plans} etkin plan, plan başına en çok {items} müdahale tutulur.",
      "mon.k.items": "Müdahale",
      "mon.k.done": "Tamamlanan",
      "mon.k.overdue": "Geciken",
      "mon.k.area_done": "Tamamlanan alan payı",
      "mon.k.realised": "Gerçekleşen maliyet (girilen tutar)",
      "mon.k.realised_n": "{n}/{total} müdahalede girildi",
      "mon.k.proxy": "Model bağıl maliyet vekili (birimsiz)",
      "mon.k.proxy_sub": "tamamlanan {done} · plan {plan}",
      "mon.cost_note": "Gerçekleşen maliyet planlamacının girdiği tutardır; modelin bağıl maliyet vekili q_j ise birimsizdir. İkisi toplanmaz, oranlanmaz ve karşılaştırılmaz.",
      "mon.overdue_rule": "Geciken: planlanan bitiş tarihi bugünden önce olan, tamamlanmamış ve iptal edilmemiş müdahale.",
      "mon.by_status_n": "Durumlara göre müdahale sayısı",
      "mon.by_status_area": "Durumlara göre alan",
      "mon.phases": "Etap ilerlemesi",
      "mon.phase": "Etap",
      "mon.phase_n": "{n}. etap",
      "mon.no_phase": "Etapsız",
      "mon.col.n": "Müdahale",
      "mon.col.done": "Tamamlanan",
      "mon.col.share": "Tamamlanma",
      "mon.col.area": "Alan payı",
      "mon.col.overdue": "Geciken",
      "mon.col.window": "Planlanan pencere",
      "mon.pva": "Plan ile gerçekleşen",
      "mon.pva.planned": "Plandaki tüm müdahaleler",
      "mon.pva.done": "Tamamlananlar",
      "mon.pva.share": "Ulaşılan pay",
      "mon.pva.min": "{m} dk",
      "mon.pva.note": "Keşifsel beklenti: yayımlanmış yaya OD'sine göre yeni erişmesi beklenen kişi sayısıdır; ölçülmüş kullanım değildir. İptal edilenler plana katılmaz.",
      "mon.pva.none": "Tamamlanan müdahale yok; beklenti hesabı tamamlanan müdahale girildiğinde görünür.",
      "mon.overdue_list": "Geciken müdahaleler",
      "mon.days_late": "{d} gün",
      "mon.tl.all": "Tüm etaplar",
      "mon.tl.planned": "Planlanan",
      "mon.tl.actual": "Gerçekleşen",
      "mon.tl.today": "Bugün",
      "mon.tl.no_dates": "Bu görünümde planlanan tarih yok. Müdahaleler sekmesinden tarih girin ya da planı başlangıç tarihiyle kurun.",
      "mon.tl.note": "Açık çubuk planlanan pencereyi, koyu çubuk gerçekleşen süreyi gösterir; bitişi girilmemiş süren işler bugüne kadar çizilir.",
      "mon.f.status": "Durum",
      "mon.f.all": "Tüm durumlar",
      "mon.f.search": "Aday, ilçe, mahalle ya da sorumlu ara",
      "mon.f.overdue": "Yalnız gecikenler",
      "mon.c.id": "Aday",
      "mon.c.place": "Yer",
      "mon.c.status": "Durum",
      "mon.c.pend": "Plan. bitiş",
      "mon.c.aend": "Gerç. bitiş",
      "mon.c.resp": "Sorumlu",
      "mon.shown": "{n}/{total} müdahale gösteriliyor",
      "mon.d.kind": "Tür",
      "mon.kind.create": "Yeni park",
      "mon.kind.upgrade": "Kapasite artırımı",
      "mon.kind.protect": "Koruma",
      "mon.kind.connect": "Bağlantı",
      "mon.d.area": "Alan",
      "mon.d.instr": "Uygulama aracı",
      "mon.d.proxy": "Model maliyet vekili (birimsiz)",
      "mon.d.pstart": "Planlanan başlangıç",
      "mon.d.pend": "Planlanan bitiş",
      "mon.d.astart": "Gerçekleşen başlangıç",
      "mon.d.aend": "Gerçekleşen bitiş",
      "mon.d.resp": "Sorumlu birim",
      "mon.d.cost": "Gerçekleşen maliyet (girilen tutar)",
      "mon.d.notes": "Notlar",
      "mon.d.links": "Bağlantılar",
      "mon.d.link_url": "Bağlantı adresi (https://…)",
      "mon.d.link_label": "Bağlantı adı",
      "mon.d.add_link": "Bağlantı ekle",
      "mon.d.remove": "Kaldır",
      "mon.d.links_note": "Bağlantılar yalnız adres olarak saklanır; platform bu adresleri açmaz ya da indirmez.",
      "mon.d.save": "Kaydet",
      "mon.d.saved": "{id} güncellendi.",
      "mon.d.unchanged": "Değişiklik yok.",
      "mon.d.close": "Kapat",
      "mon.d.history": "Değişiklik geçmişi",
      "mon.d.created": "Plan oluşturuldu",
      "mon.d.no_history": "Bu müdahalede henüz değişiklik yok.",
      "mon.field.status": "durum",
      "mon.field.planned_start": "planlanan başlangıç",
      "mon.field.planned_end": "planlanan bitiş",
      "mon.field.actual_start": "gerçekleşen başlangıç",
      "mon.field.actual_end": "gerçekleşen bitiş",
      "mon.field.responsible": "sorumlu",
      "mon.field.realised_cost": "gerçekleşen maliyet",
      "mon.field.notes": "not",
      "mon.field.attachments": "bağlantılar",
      "mon.empty": "boş",
      "mon.dl_csv": "CSV",
      "mon.dl_xlsx": "Excel",
      "mon.dl_geojson": "GeoJSON",
      "mon.verify": "Zinciri doğrula",
      "mon.verify_ok": "Olay zinciri doğrulandı ({n} olay).",
      "mon.verify_bad": "Olay zinciri {at}. olayda bozuk ({reason}).",
      "mon.delete": "Planı sil",
      "mon.delete_confirm": "“{name}” planı silinsin mi? Plan listeden kalkar; geçmişi olay günlüğünde kalır.",
      "mon.deleted": "Plan silindi.",
      "mon.map_note": "Harita adayları duruma göre renklendirir; geometri yayımlanmış portföyden okunur.",
      "mon.map_missing": "{n} müdahalenin geometrisi yayımlanmış portföyde yok.",
      "mon.conflict": "Müdahale bu arada güncellenmiş; görünüm yenilendi. Kaydedilmemiş değerleriniz formda duruyor, kontrol edip yeniden kaydedin.",
      "mon.d.draft_kept": "{id} durumu güncellendi; açık karttaki kaydedilmemiş değişiklikler korundu."
    },
    en: {
      "mon.title": "Implementation Monitoring",
      "mon.subtitle": "Status, schedule and realised cost of each intervention in an adopted portfolio",
      "mon.plan": "Monitoring plan",
      "mon.no_plans": "No monitoring plan yet. Start from a published portfolio in the New plan tab.",
      "mon.tab.summary": "Progress",
      "mon.tab.timeline": "Timeline",
      "mon.tab.table": "Interventions",
      "mon.tab.new": "New plan",
      "mon.st.planlandi": "Planned",
      "mon.st.proje": "Design",
      "mon.st.ihale": "Tender",
      "mon.st.yapimda": "Under construction",
      "mon.st.tamamlandi": "Completed",
      "mon.st.askida": "Suspended",
      "mon.st.iptal": "Cancelled",
      "mon.rule.saglamlik": "Robustness (selection frequency)",
      "mon.rule.erisim_maliyet": "Access gain / relative cost",
      "mon.rule.ilce_dengesi": "District balance",
      "mon.run": "Published run",
      "mon.solution": "Solution",
      "mon.n_sel": "{n} interventions",
      "mon.name": "Plan name",
      "mon.name_ph": "e.g. 2027–2029 park investments",
      "mon.use_phasing": "Build with phasing",
      "mon.rule": "Phasing rule",
      "mon.n_phases": "Number of phases",
      "mon.start": "Start date",
      "mon.months": "Phase length (months)",
      "mon.dates_note": "With a start date, each intervention's planned dates are filled from its phase window; they can be changed one by one later.",
      "mon.create": "Create plan",
      "mon.creating": "Building the plan…",
      "mon.created": "Monitoring plan created: {name}",
      "mon.from_event": "Portfolio {sid} was copied into the new plan form.",
      "mon.limit_note": "At most {plans} active plans and {items} interventions per plan are kept.",
      "mon.k.items": "Interventions",
      "mon.k.done": "Completed",
      "mon.k.overdue": "Overdue",
      "mon.k.area_done": "Completed area share",
      "mon.k.realised": "Realised cost (entered amount)",
      "mon.k.realised_n": "entered for {n}/{total} interventions",
      "mon.k.proxy": "Model relative cost proxy (unitless)",
      "mon.k.proxy_sub": "completed {done} · plan {plan}",
      "mon.cost_note": "The realised cost is the amount the planner enters; the model's relative cost proxy q_j is unitless. The two are never added, divided or compared.",
      "mon.overdue_rule": "Overdue: planned end before today, not completed and not cancelled.",
      "mon.by_status_n": "Interventions by status",
      "mon.by_status_area": "Area by status",
      "mon.phases": "Phase progress",
      "mon.phase": "Phase",
      "mon.phase_n": "Phase {n}",
      "mon.no_phase": "No phase",
      "mon.col.n": "Interventions",
      "mon.col.done": "Completed",
      "mon.col.share": "Completion",
      "mon.col.area": "Area share",
      "mon.col.overdue": "Overdue",
      "mon.col.window": "Planned window",
      "mon.pva": "Plan vs actual",
      "mon.pva.planned": "All planned interventions",
      "mon.pva.done": "Completed ones",
      "mon.pva.share": "Share reached",
      "mon.pva.min": "{m} min",
      "mon.pva.note": "Exploratory expectation: persons expected to newly reach a park on the published walking OD; not measured use. Cancelled interventions are left out of the plan.",
      "mon.pva.none": "No completed intervention yet; the expectation appears once an intervention is marked completed.",
      "mon.overdue_list": "Overdue interventions",
      "mon.days_late": "{d} days",
      "mon.tl.all": "All phases",
      "mon.tl.planned": "Planned",
      "mon.tl.actual": "Actual",
      "mon.tl.today": "Today",
      "mon.tl.no_dates": "No planned dates in this view. Enter dates in the Interventions tab or build the plan with a start date.",
      "mon.tl.note": "The light bar is the planned window and the dark bar the actual duration; ongoing work without an end date is drawn up to today.",
      "mon.f.status": "Status",
      "mon.f.all": "All statuses",
      "mon.f.search": "Search candidate, district, neighbourhood or unit",
      "mon.f.overdue": "Overdue only",
      "mon.c.id": "Candidate",
      "mon.c.place": "Place",
      "mon.c.status": "Status",
      "mon.c.pend": "Planned end",
      "mon.c.aend": "Actual end",
      "mon.c.resp": "Unit",
      "mon.shown": "Showing {n}/{total} interventions",
      "mon.d.kind": "Type",
      "mon.kind.create": "New park",
      "mon.kind.upgrade": "Capacity upgrade",
      "mon.kind.protect": "Protection",
      "mon.kind.connect": "Connection",
      "mon.d.area": "Area",
      "mon.d.instr": "Implementation instrument",
      "mon.d.proxy": "Model cost proxy (unitless)",
      "mon.d.pstart": "Planned start",
      "mon.d.pend": "Planned end",
      "mon.d.astart": "Actual start",
      "mon.d.aend": "Actual end",
      "mon.d.resp": "Responsible unit",
      "mon.d.cost": "Realised cost (entered amount)",
      "mon.d.notes": "Notes",
      "mon.d.links": "Links",
      "mon.d.link_url": "Link address (https://…)",
      "mon.d.link_label": "Link name",
      "mon.d.add_link": "Add link",
      "mon.d.remove": "Remove",
      "mon.d.links_note": "Links are stored as addresses only; the platform never opens or downloads them.",
      "mon.d.save": "Save",
      "mon.d.saved": "{id} updated.",
      "mon.d.unchanged": "Nothing changed.",
      "mon.d.close": "Close",
      "mon.d.history": "Change history",
      "mon.d.created": "Plan created",
      "mon.d.no_history": "No changes for this intervention yet.",
      "mon.field.status": "status",
      "mon.field.planned_start": "planned start",
      "mon.field.planned_end": "planned end",
      "mon.field.actual_start": "actual start",
      "mon.field.actual_end": "actual end",
      "mon.field.responsible": "unit",
      "mon.field.realised_cost": "realised cost",
      "mon.field.notes": "note",
      "mon.field.attachments": "links",
      "mon.empty": "empty",
      "mon.dl_csv": "CSV",
      "mon.dl_xlsx": "Excel",
      "mon.dl_geojson": "GeoJSON",
      "mon.verify": "Verify chain",
      "mon.verify_ok": "Event chain verified ({n} events).",
      "mon.verify_bad": "Event chain broken at event {at} ({reason}).",
      "mon.delete": "Delete plan",
      "mon.delete_confirm": "Delete the plan “{name}”? It leaves the list; its history stays in the event log.",
      "mon.deleted": "Plan deleted.",
      "mon.map_note": "The map colours candidates by status; geometry is read from the published portfolio.",
      "mon.map_missing": "{n} interventions have no geometry in the published portfolio.",
      "mon.conflict": "The intervention changed in the meantime; the view was refreshed. Your unsaved values are still in the form; check them and save again.",
      "mon.d.draft_kept": "{id} status updated; unsaved changes in the open card were kept."
    }
  });

  const S = {
    ready: false, error: null, msg: null, busy: false, status: null, plans: [], planId: "", plan: null, prog: null,
    tab: "summary", sel: null, hist: null, links: [], draft: null, geom: null, geomKey: "", missingGeom: 0, tlPhase: "all",
    fStatus: "", fText: "", fOverdue: false,
    form: { runId: "", solId: "", sols: null, phasing: true, rule: "saglamlik", nPhases: 3, start: "", months: 12, name: "" }
  };
  let panelApi = null, bound = false, mapBound = false, seq = 0, solSeq = 0;

  const isOpen = () => !!(panelApi && !panelApi.el.hidden);
  const num = v => (v === null || v === undefined || v === "" || !Number.isFinite(+v)) ? null : +v;
  const nd = () => `<span class="mon-nd">${esc(t("ext.no_data"))}</span>`;
  const f0 = v => num(v) === null ? nd() : esc(ext.fmt(v, 0));
  const pctText = v => num(v) === null ? t("ext.no_data") : `${(v * 100).toLocaleString(P.locale(), { maximumFractionDigits: 1 })}%`;
  const pct = v => num(v) === null ? nd() : esc(pctText(v));
  const stName = s => t(`mon.st.${s}`);
  const phaseName = p => p === null || p === undefined ? t("mon.no_phase") : t("mon.phase_n", { n: p });
  const dateText = d => { if (!d) return ""; const x = new Date(`${d}T00:00:00`); return Number.isNaN(x.getTime()) ? d : x.toLocaleDateString(P.locale(), { year: "numeric", month: "short", day: "numeric" }); };
  const dateCell = d => d ? esc(dateText(d)) : nd();
  /** Local calendar date (the UTC ISO string would shift a day back in Europe/Istanbul). */
  const localIso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const todayIso = () => localIso(new Date());
  const isOverdue = it => !!it.planned_end && it.planned_end < todayIso() && it.status !== "tamamlandi" && it.status !== "iptal";
  const opt = (v, label, sel) => `<option value="${esc(v)}"${sel ? " selected" : ""}>${esc(label)}</option>`;
  const placeOf = it => ext.placeName(it.ilce, it.mahalle_ad || it.mahalle) || t("ext.no_data");
  const item = cid => S.plan && S.plan.items.find(i => i.candidate_id === cid);

  /* ---------------- data ---------------- */
  async function init() {
    S.error = null; render();
    try {
      const st = await ext.api(`${API}/status`);
      S.status = st; S.ready = true;
      panelApi && panelApi.setProvenance(st.provenance);
      if (!S.form.runId && st.runs && st.runs.length) S.form.runId = st.runs[0].run_id;
      await loadPlans();
    } catch (e) { S.error = e.message; render(); }
  }
  async function loadPlans(preferId) {
    const res = await ext.api(`${API}/plans`);
    S.plans = res.plans || [];
    const ids = S.plans.map(p => p.plan_id);
    if (preferId && ids.includes(preferId)) S.planId = preferId;
    else if (!ids.includes(S.planId)) S.planId = ids[0] || "";
    if (!S.planId) { S.plan = null; S.prog = null; if (S.tab !== "new") S.tab = "new"; render(); clearMap(); loadSolutions(); return; }
    await loadPlan();
  }
  async function loadPlan(keepSel) {
    const my = ++seq, pid = S.planId;
    S.busy = true; panelApi && panelApi.busy(true); rerender();
    try {
      const [pl, pr] = await Promise.all([ext.api(`${API}/plans/${encodeURIComponent(pid)}`), ext.api(`${API}/plans/${encodeURIComponent(pid)}/progress`)]);
      if (my !== seq) return;
      S.plan = pl.plan; S.prog = pr; S.error = null;
      if (!keepSel) { S.sel = null; S.hist = null; }
      panelApi && panelApi.setProvenance(pr.provenance);
    } catch (e) { if (my === seq) { S.error = e.message; S.plan = null; S.prog = null; } }
    finally {
      if (my === seq) { S.busy = false; panelApi && panelApi.busy(false); rerender(); await loadGeometry(); drawMap(); }
    }
  }
  async function refreshProgress() {
    if (!S.planId) return;
    try { S.prog = await ext.api(`${API}/plans/${encodeURIComponent(S.planId)}/progress`); } catch (e) { S.error = e.message; }
  }
  async function loadGeometry() {
    if (!S.plan) return;
    const key = `${S.plan.run_id}|${S.plan.solution_id}`;
    if (key === S.geomKey && S.geom) return;
    try {
      const res = await ext.api(`/api/v1/final-runs/${encodeURIComponent(S.plan.run_id)}/portfolios/${encodeURIComponent(S.plan.solution_id)}`);
      S.geom = res.sites || { type: "FeatureCollection", features: [] }; S.geomKey = key;
    } catch (e) { S.geom = { type: "FeatureCollection", features: [] }; S.geomKey = key; ext.toast(t("ext.error", { msg: e.message })); }
  }
  async function loadSolutions() {
    const my = ++solSeq, rid = S.form.runId; if (!rid) return;
    S.form.sols = null; render();
    try {
      const st = await ext.api(`${API}/status?run_id=${encodeURIComponent(rid)}`);
      if (my !== solSeq) return;
      S.form.sols = st.solutions || [];
      const ids = S.form.sols.map(s => s.solution_id);
      if (!ids.includes(S.form.solId)) S.form.solId = (S.form.sols.find(s => s.n_selected > 0) || S.form.sols[0] || {}).solution_id || "";
    } catch (e) { if (my === solSeq) { S.form.sols = []; S.error = e.message; } }
    render();
  }
  async function loadHistory(cid) {
    S.hist = null;
    try {
      const res = await ext.api(`${API}/plans/${encodeURIComponent(S.planId)}/history?candidate_id=${encodeURIComponent(cid)}`);
      if (S.sel === cid) S.hist = res.history || [];
    } catch (e) { S.hist = []; }
    if (S.sel === cid) rerender();
  }

  /* ---------------- map ---------------- */
  function mapData() {
    const fc = { type: "FeatureCollection", features: [] };
    if (!S.plan || !S.geom) return fc;
    const byId = new Map(S.plan.items.map(i => [i.candidate_id, i]));
    let found = 0;
    (S.geom.features || []).forEach(f => {
      const cid = f.properties && f.properties.candidate_id; const it = byId.get(cid); if (!it) return;
      found++;
      fc.features.push({ type: "Feature", geometry: f.geometry, properties: { candidate_id: cid, status: it.status, overdue: isOverdue(it) ? 1 : 0 } });
    });
    S.missingGeom = byId.size - found;
    return fc;
  }
  function bindMap(m) {
    if (mapBound) return; mapBound = true;
    [`${SRC}-fill`, `${SRC}-pt`].forEach(layer => {
      m.on("click", layer, e => {
        if (ext.isDrawing() || !isOpen()) return;
        const f = e.features && e.features[0]; if (!f) return;
        select(String(f.properties.candidate_id || ""));
      });
      m.on("mouseenter", layer, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = "pointer"; });
      m.on("mouseleave", layer, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = ""; });
    });
  }
  function drawMap(fit) {
    if (!isOpen() || !S.plan) return;
    ext.whenMap(m => {
      if (!isOpen()) return;
      const fc = mapData();
      ext.setGeoJSON(SRC, fc);
      const color = ["match", ["get", "status"], ...STATUSES.flatMap(s => [s, COLORS[s]]), "#9a9389"];
      const halo = ext.isDark() ? "#171513" : "#ffffff";
      ext.addLayerOnce({ id: `${SRC}-fill`, type: "fill", source: SRC, filter: ["==", "$type", "Polygon"], paint: { "fill-color": color, "fill-opacity": 0.55 } });
      ext.addLayerOnce({ id: `${SRC}-line`, type: "line", source: SRC, filter: ["==", "$type", "Polygon"], paint: { "line-color": ["case", ["==", ["get", "overdue"], 1], "#b23b2a", color], "line-width": ["case", ["==", ["get", "overdue"], 1], 2.4, 1.2] } });
      ext.addLayerOnce({ id: `${SRC}-pt`, type: "circle", source: SRC, filter: ["!=", "$type", "Polygon"], paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 4, 14, 8], "circle-color": color, "circle-stroke-color": halo, "circle-stroke-width": 1.4 } });
      ext.addLayerOnce({ id: `${SRC}-sel`, type: "line", source: SRC, filter: ["==", ["get", "candidate_id"], ""], paint: { "line-color": ext.isDark() ? "#f2efe8" : "#2d2925", "line-width": 3 } });
      if (m.getLayer(`${SRC}-sel`)) m.setFilter(`${SRC}-sel`, ["==", ["get", "candidate_id"], S.sel || ""]);
      bindMap(m);
      if (fit && fc.features.length) ext.fitGeoJSON(fc);
    });
  }
  function clearMap() { ext.removeByPrefix(SRC); }

  /* ---------------- render ---------------- */
  function render() {
    if (!panelApi) return;
    const body = panelApi.body;
    if (!S.ready) {
      body.innerHTML = S.error ? `<p class="mon-err" role="alert">${esc(t("ext.error", { msg: S.error }))}</p>` : `<p class="mon-loading">${esc(t("ext.loading"))}</p>`;
      return;
    }
    const plans = S.plans.map(p => opt(p.plan_id, `${p.name} · ${p.solution_id} · ${t("mon.n_sel", { n: p.n_items })}`, p.plan_id === S.planId)).join("");
    const tabs = TABS.filter(k => k === "new" || S.plan);
    body.innerHTML = `<div class="mon-root">
      ${S.plans.length ? `<div class="mon-top">
        <label class="ext-field">${esc(t("mon.plan"))}<select data-bind="plan">${plans}</select></label>
        <div class="mon-actions">
          <button type="button" class="ext-btn" data-act="csv">${esc(t("mon.dl_csv"))}</button>
          <button type="button" class="ext-btn" data-act="xlsx">${esc(t("mon.dl_xlsx"))}</button>
          <button type="button" class="ext-btn" data-act="geojson">${esc(t("mon.dl_geojson"))}</button>
          <button type="button" class="ext-btn" data-act="verify">${esc(t("mon.verify"))}</button>
          <button type="button" class="ext-btn mon-danger" data-act="delete">${esc(t("mon.delete"))}</button>
        </div></div>` : `<p class="ext-note">${esc(t("mon.no_plans"))}</p>`}
      ${S.msg ? `<p class="mon-warn" role="status">${esc(S.msg)}</p>` : ""}
      ${S.error ? `<p class="mon-err" role="alert">${esc(t("ext.error", { msg: S.error }))}</p>` : ""}
      <div class="ext-tabs" role="tablist">${tabs.map(k => `<button type="button" role="tab" data-tab="${k}" aria-selected="${S.tab === k}">${esc(t(`mon.tab.${k}`))}</button>`).join("")}</div>
      <div class="mon-pane" role="tabpanel">${pane()}</div>
    </div>`;
    drawCharts();
  }
  function pane() {
    if (S.tab === "new") return paneNew();
    if (!S.plan || !S.prog) return S.busy ? `<p class="mon-loading">${esc(t("ext.loading"))}</p>` : "";
    if (S.tab === "timeline") return paneTimeline();
    if (S.tab === "table") return paneTable();
    return paneSummary();
  }
  function stackBar(rows, key, label) {
    const total = rows.reduce((a, r) => a + (num(r[key]) || 0), 0);
    return `<div class="mon-bar-wrap"><span class="mon-bar-label">${esc(label)}</span><div class="mon-bar" role="img" aria-label="${esc(label)}">${rows.map(r => {
      const v = num(r[key]) || 0; return v > 0 && total > 0 ? `<span style="flex:${v / total};background:${COLORS[r.status]}" title="${esc(stName(r.status))}: ${esc(key === "n" ? ext.fmt(v, 0) : `${ext.fmt(v / 10000, 2)} ha`)}"></span>` : "";
    }).join("")}</div></div>`;
  }
  function paneSummary() {
    const p = S.prog, done = p.by_status.find(r => r.status === "tamamlandi") || {};
    const rc = p.realised_cost, mc = p.model_cost_proxy;
    const kpis = `<div class="ext-kpis mon-kpis">
      <div class="ext-kpi"><b>${f0(p.n_items)}</b><span>${esc(t("mon.k.items"))}</span></div>
      <div class="ext-kpi"><b>${f0(p.n_done)} · ${pct(p.share_done)}</b><span>${esc(t("mon.k.done"))}</span></div>
      <div class="ext-kpi"><b class="${p.overdue_count ? "mon-late" : ""}">${f0(p.overdue_count)}</b><span>${esc(t("mon.k.overdue"))}</span></div>
      <div class="ext-kpi"><b>${pct(done.share_area)}</b><span>${esc(t("mon.k.area_done"))}</span></div>
    </div>
    <div class="mon-ledgers">
      <div class="mon-ledger"><span>${esc(t("mon.k.realised"))}</span><b>${f0(rc.sum)}</b><small>${esc(t("mon.k.realised_n", { n: rc.n_entered, total: p.n_items }))}</small></div>
      <div class="mon-ledger proxy"><span>${esc(t("mon.k.proxy"))}</span><b>${f0(mc.sum_completed)}</b><small>${esc(t("mon.k.proxy_sub", { done: num(mc.sum_completed) === null ? t("ext.no_data") : ext.fmt(mc.sum_completed, 0), plan: num(mc.sum_plan) === null ? t("ext.no_data") : ext.fmt(mc.sum_plan, 0) }))}</small></div>
    </div>
    <p class="ext-note">${esc(t("mon.cost_note"))}</p>`;
    const legend = `<div class="ext-legend mon-legend">${STATUSES.map(s => `<span><i style="background:${COLORS[s]}"></i>${esc(stName(s))} (${esc(ext.fmt((p.by_status.find(r => r.status === s) || {}).n, 0))})</span>`).join("")}</div>`;
    const phases = p.phases.map(ph => `<tr><td>${esc(phaseName(ph.phase))}</td><td class="num">${f0(ph.n)}</td><td class="num">${f0(ph.n_done)}</td>
      <td><div class="mon-prog" title="${esc(pctText(ph.share_done))}"><span style="width:${Math.round((num(ph.share_done) || 0) * 100)}%"></span></div>${pct(ph.share_done)}</td>
      <td class="num">${pct(ph.share_done_area)}</td><td class="num${ph.overdue ? " mon-late" : ""}">${f0(ph.overdue)}</td>
      <td class="mon-window">${ph.planned_start ? `${esc(dateText(ph.planned_start))} – ${esc(dateText(ph.planned_end))}` : nd()}</td></tr>`).join("");
    const od = p.overdue.slice(0, 12).map(r => `<tr data-cid="${esc(r.candidate_id)}"><td>${esc(r.candidate_id)}</td><td>${esc(phaseName(r.phase))}</td><td><span class="mon-st" style="--c:${COLORS[r.status]}">${esc(stName(r.status))}</span></td><td>${dateCell(r.planned_end)}</td><td class="num mon-late">${esc(t("mon.days_late", { d: r.days_late }))}</td></tr>`).join("");
    return `${kpis}${stackBar(p.by_status, "n", t("mon.by_status_n"))}${stackBar(p.by_status, "area_m2", t("mon.by_status_area"))}${legend}
      <p class="ext-note">${esc(t("mon.map_note"))}${S.missingGeom ? " " + esc(t("mon.map_missing", { n: S.missingGeom })) : ""}</p>
      <h5>${esc(t("mon.phases"))}${S.plan.phasing ? ` <small>${esc(t(`mon.rule.${S.plan.phasing.rule}`, { fallback: S.plan.phasing.rule }))}</small>` : ""}</h5>
      <div class="ext-table-wrap"><table class="ext-table mon-phase-table"><thead><tr><th>${esc(t("mon.phase"))}</th><th>${esc(t("mon.col.n"))}</th><th>${esc(t("mon.col.done"))}</th><th>${esc(t("mon.col.share"))}</th><th>${esc(t("mon.col.area"))}</th><th>${esc(t("mon.col.overdue"))}</th><th>${esc(t("mon.col.window"))}</th></tr></thead><tbody>${phases}</tbody></table></div>
      ${pvaBlock()}
      ${p.overdue_count ? `<h5>${esc(t("mon.overdue_list"))} (${esc(ext.fmt(p.overdue_count, 0))})</h5><div class="ext-table-wrap mon-click"><table class="ext-table"><tbody>${od}</tbody></table></div>` : ""}
      <p class="ext-note">${esc(t("mon.overdue_rule"))}</p>`;
  }
  function pvaBlock() {
    const pva = S.prog.plan_vs_actual;
    if (!pva) return "";
    const rows = pva.rows.map(r => `<tr><td>${esc(t("mon.pva.min", { m: r.minutes }))}</td><td class="num">${f0(r.planned_pop_new)}</td><td class="num">${f0(r.completed_pop_new)}</td><td class="num">${pct(r.share_reached)}</td></tr>`).join("");
    return `<h5>${esc(t("mon.pva"))}</h5>
      <div class="ext-table-wrap"><table class="ext-table"><thead><tr><th></th><th>${esc(t("mon.pva.planned"))}</th><th>${esc(t("mon.pva.done"))}</th><th>${esc(t("mon.pva.share"))}</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="ext-note">${esc(t(pva.n_completed ? "mon.pva.note" : "mon.pva.none"))}</p>`;
  }
  function paneTimeline() {
    const phases = [...new Set(S.plan.items.map(i => i.phase))].sort((a, b) => (a === null) - (b === null) || (a || 0) - (b || 0));
    const sel = `<label class="ext-field mon-tl-sel">${esc(t("mon.phase"))}<select data-bind="tlphase">${opt("all", t("mon.tl.all"), S.tlPhase === "all")}${phases.map(p => opt(String(p), phaseName(p), S.tlPhase === String(p))).join("")}</select></label>`;
    const rows = timelineRows();
    if (!rows.length) return `${sel}<p class="ext-note">${esc(t("mon.tl.no_dates"))}</p>`;
    const h = Math.max(200, rows.length * 26 + 70);
    return `${sel}<div class="ext-chart mon-gantt" data-slot="gantt" style="height:${h}px" role="img" aria-label="${esc(t("mon.tab.timeline"))}"></div><p class="ext-note">${esc(t("mon.tl.note"))}</p>`;
  }
  function timelineRows() {
    const today = todayIso();
    if (S.tlPhase === "all") {
      return S.prog.phases.filter(ph => ph.planned_start).map((ph, i) => {
        const items = S.plan.items.filter(it => it.phase === ph.phase);
        const aStarts = items.map(it => it.actual_start || it.actual_end).filter(Boolean).sort();
        const open = items.some(it => it.actual_start && !it.actual_end && it.status !== "iptal");
        const aEnds = items.map(it => it.actual_end).filter(Boolean).sort();
        const aEnd = open ? today : (aEnds.length ? aEnds[aEnds.length - 1] : null);
        return { label: phaseName(ph.phase), cid: null, ps: ph.planned_start, pe: ph.planned_end, as: aStarts[0] || null, ae: aStarts.length ? aEnd : null,
                 color: PHASE_COLORS[((ph.phase || 1) - 1) % PHASE_COLORS.length], acolor: ph.n_done === ph.n - ph.n_cancelled ? COLORS.tamamlandi : COLORS.yapimda };
      });
    }
    const ph = S.tlPhase === "null" ? null : +S.tlPhase;
    return S.plan.items.filter(it => it.phase === ph && (it.planned_start || it.actual_start)).map(it => ({
      label: it.candidate_id, cid: it.candidate_id, ps: it.planned_start, pe: it.planned_end || it.planned_start,
      as: it.actual_start || (it.actual_end ? it.actual_end : null), ae: it.actual_end || (it.actual_start && it.status !== "iptal" ? today : null),
      color: PHASE_COLORS[((ph || 1) - 1) % PHASE_COLORS.length], acolor: COLORS[it.status]
    }));
  }
  function paneTable() {
    const q = S.fText.trim().toLocaleLowerCase(P.locale());
    const rows = S.plan.items.filter(it => (!S.fStatus || it.status === S.fStatus) && (!S.fOverdue || isOverdue(it)) &&
      (!q || [it.candidate_id, it.ilce_ad, it.mahalle_ad, it.mahalle, it.responsible].some(v => v && String(v).toLocaleLowerCase(P.locale()).includes(q))));
    const body = rows.map(it => `<tr data-cid="${esc(it.candidate_id)}"${it.candidate_id === S.sel ? ' class="sel"' : ""}>
      <td class="mon-id">${esc(it.candidate_id)}${isOverdue(it) ? ` <span class="mon-late-dot" title="${esc(t("mon.k.overdue"))}">●</span>` : ""}</td>
      <td>${esc(it.phase === null ? "–" : it.phase)}</td><td class="mon-place">${esc(placeOf(it))}</td>
      <td><select class="mon-inline" data-status="${esc(it.candidate_id)}" aria-label="${esc(t("mon.c.status"))} ${esc(it.candidate_id)}" style="--c:${COLORS[it.status]}">${STATUSES.map(s => opt(s, stName(s), s === it.status)).join("")}</select></td>
      <td>${dateCell(it.planned_end)}</td><td>${dateCell(it.actual_end)}</td><td class="mon-resp">${it.responsible ? esc(it.responsible) : nd()}</td></tr>`).join("");
    return `${detail()}<div class="mon-filters">
        <label class="ext-field">${esc(t("mon.f.status"))}<select data-bind="fstatus">${opt("", t("mon.f.all"), !S.fStatus)}${STATUSES.map(s => opt(s, stName(s), S.fStatus === s)).join("")}</select></label>
        <label class="ext-field mon-grow">${esc(t("mon.f.search"))}<input type="search" data-bind="ftext" value="${esc(S.fText)}" maxlength="80"></label>
        <label class="mon-check"><input type="checkbox" data-bind="foverdue"${S.fOverdue ? " checked" : ""}> ${esc(t("mon.f.overdue"))}</label>
      </div>
      <p class="ext-note">${esc(t("mon.shown", { n: rows.length, total: S.plan.items.length }))}</p>
      <div class="ext-table-wrap mon-table mon-click"><table class="ext-table"><thead><tr><th>${esc(t("mon.c.id"))}</th><th>${esc(t("mon.phase"))}</th><th>${esc(t("mon.c.place"))}</th><th>${esc(t("mon.c.status"))}</th><th>${esc(t("mon.c.pend"))}</th><th>${esc(t("mon.c.aend"))}</th><th>${esc(t("mon.c.resp"))}</th></tr></thead><tbody>${body}</tbody></table></div>`;
  }
  function detail() {
    const base = S.sel && item(S.sel); if (!base) return "";
    const it = S.draft && S.draft.cid === base.candidate_id ? { ...base, ...S.draft } : base;
    const lim = (S.status && S.status.limits) || {};
    const links = S.links.map((a, i) => `<li><a href="${esc(a.url)}" target="_blank" rel="noopener noreferrer nofollow">${esc(a.label || a.url)}</a> <button type="button" class="ext-btn mon-small" data-act="rmlink" data-i="${i}">${esc(t("mon.d.remove"))}</button></li>`).join("");
    const hist = S.hist === null ? `<p class="mon-loading">${esc(t("ext.loading"))}</p>` : (S.hist.filter(h => h.type === "item_update").length ? `<ol class="mon-hist">${S.hist.slice().reverse().map(histRow).join("")}</ol>` : `<p class="ext-note">${esc(t("mon.d.no_history"))}</p>`);
    return `<form class="mon-card" data-form="item" data-cid="${esc(it.candidate_id)}" aria-label="${esc(it.candidate_id)}">
      <div class="mon-card-head"><h4>${esc(it.candidate_id)} <small>${esc(placeOf(it))} · ${esc(phaseName(it.phase))}</small></h4><button type="button" class="ext-btn mon-small" data-act="close">${esc(t("mon.d.close"))}</button></div>
      <dl class="mon-dl"><dt>${esc(t("mon.d.kind"))}</dt><dd>${it.kind ? esc(t(`mon.kind.${it.kind}`, { fallback: it.kind })) : nd()}</dd>
        <dt>${esc(t("mon.d.area"))}</dt><dd>${num(it.area_m2) === null ? nd() : esc(`${ext.fmt(it.area_m2 / 10000, 2)} ha`)}</dd>
        <dt>${esc(t("mon.d.instr"))}</dt><dd>${it.implementation_instrument ? esc(t(`instr.${it.implementation_instrument}`, { fallback: it.implementation_instrument })) : nd()}</dd>
        <dt>${esc(t("mon.d.proxy"))}</dt><dd>${f0(it.cost_proxy)}</dd></dl>
      <div class="mon-grid">
        <label class="ext-field">${esc(t("mon.f.status"))}<select name="status">${STATUSES.map(s => opt(s, stName(s), s === it.status)).join("")}</select></label>
        <label class="ext-field">${esc(t("mon.d.resp"))}<input name="responsible" maxlength="${lim.max_responsible || 120}" value="${esc(it.responsible || "")}"></label>
        <label class="ext-field">${esc(t("mon.d.pstart"))}<input type="date" name="planned_start" value="${esc(it.planned_start || "")}"></label>
        <label class="ext-field">${esc(t("mon.d.pend"))}<input type="date" name="planned_end" value="${esc(it.planned_end || "")}"></label>
        <label class="ext-field">${esc(t("mon.d.astart"))}<input type="date" name="actual_start" value="${esc(it.actual_start || "")}"></label>
        <label class="ext-field">${esc(t("mon.d.aend"))}<input type="date" name="actual_end" value="${esc(it.actual_end || "")}"></label>
        <label class="ext-field mon-span">${esc(t("mon.d.cost"))}<input type="number" name="realised_cost" min="0" step="0.01" inputmode="decimal" value="${num(it.realised_cost) === null ? "" : esc(it.realised_cost)}"></label>
        <label class="ext-field mon-span">${esc(t("mon.d.notes"))}<textarea name="notes" rows="3" maxlength="${lim.max_notes || 2000}">${esc(it.notes || "")}</textarea></label>
      </div>
      <div class="mon-links"><span class="mon-sub">${esc(t("mon.d.links"))}</span>${links ? `<ul>${links}</ul>` : ""}
        <div class="mon-link-add"><input type="url" data-link="url" placeholder="${esc(t("mon.d.link_url"))}" maxlength="${lim.max_url || 500}" aria-label="${esc(t("mon.d.link_url"))}">
          <input data-link="label" placeholder="${esc(t("mon.d.link_label"))}" maxlength="${lim.max_link_label || 120}" aria-label="${esc(t("mon.d.link_label"))}">
          <button type="button" class="ext-btn mon-small" data-act="addlink"${S.links.length >= (lim.max_attachments || 10) ? " disabled" : ""}>${esc(t("mon.d.add_link"))}</button></div>
        <p class="ext-note">${esc(t("mon.d.links_note"))}</p></div>
      <div class="mon-row"><button type="submit" class="ext-btn primary">${esc(t("mon.d.save"))}</button></div>
      <span class="mon-sub">${esc(t("mon.d.history"))}</span>${hist}
    </form>`;
  }
  function histVal(field, v) {
    if (v === null || v === undefined || v === "" || (Array.isArray(v) && !v.length)) return t("mon.empty");
    if (field === "status") return stName(v);
    if (field.endsWith("_start") || field.endsWith("_end")) return dateText(v);
    if (field === "realised_cost") return ext.fmt(v, 2);
    if (field === "attachments") return v.map(a => a.label || a.url).join(", ");
    const s = String(v); return s.length > 80 ? `${s.slice(0, 80)}…` : s;
  }
  function histRow(h) {
    const when = new Date(h.created_at).toLocaleString(P.locale(), { dateStyle: "medium", timeStyle: "short" });
    if (h.type === "plan_create") return `<li><time>${esc(when)}</time> · ${esc(h.actor)} · ${esc(t("mon.d.created"))}</li>`;
    return `<li><time>${esc(when)}</time> · ${esc(h.actor)}<ul>${h.changes.map(c => `<li>${esc(t(`mon.field.${c.field}`))}: ${esc(histVal(c.field, c.from))} → <b>${esc(histVal(c.field, c.to))}</b></li>`).join("")}</ul></li>`;
  }
  function paneNew() {
    const st = S.status || {}, f = S.form, lim = st.limits || {};
    const runs = (st.runs || []).map(r => opt(r.run_id, `${r.title || r.run_id} · ${String(r.run_id).slice(-8)}`, r.run_id === f.runId)).join("");
    const sols = f.sols ? f.sols.map(s => opt(s.solution_id, `${s.solution_id} · ${t("mon.n_sel", { n: s.n_selected })}`, s.solution_id === f.solId)).join("") : opt("", t("ext.loading"), true);
    return `<form class="mon-new" data-form="new">
      <div class="mon-grid">
        <label class="ext-field mon-span">${esc(t("mon.run"))}<select data-bind="frun">${runs}</select></label>
        <label class="ext-field">${esc(t("mon.solution"))}<select data-bind="fsol"${f.sols ? "" : " disabled"}>${sols}</select></label>
        <label class="ext-field">${esc(t("mon.name"))}<input data-bind="fname" maxlength="${lim.max_name || 120}" placeholder="${esc(t("mon.name_ph"))}" value="${esc(f.name)}"></label>
        <label class="mon-check mon-span"><input type="checkbox" data-bind="fphasing"${f.phasing ? " checked" : ""}> ${esc(t("mon.use_phasing"))}</label>
        <label class="ext-field">${esc(t("mon.rule"))}<select data-bind="frule"${f.phasing ? "" : " disabled"}>${RULES.map(r => opt(r, t(`mon.rule.${r}`), r === f.rule)).join("")}</select></label>
        <label class="ext-field">${esc(t("mon.n_phases"))}<select data-bind="fnph"${f.phasing ? "" : " disabled"}>${[2, 3, 4, 5, 6].map(n => opt(n, n, n === f.nPhases)).join("")}</select></label>
        <label class="ext-field">${esc(t("mon.start"))}<input type="date" data-bind="fstart" value="${esc(f.start)}"></label>
        <label class="ext-field">${esc(t("mon.months"))}<input type="number" min="1" max="60" step="1" data-bind="fmonths" value="${esc(f.months)}"></label>
      </div>
      <p class="ext-note">${esc(t("mon.dates_note"))} ${esc(t("mon.limit_note", { plans: lim.max_plans || 20, items: lim.max_items || 500 }))}</p>
      <div class="mon-row"><button type="submit" class="ext-btn primary"${f.solId && !S.busy ? "" : " disabled"}>${esc(S.busy ? t("mon.creating") : t("mon.create"))}</button></div>
    </form>`;
  }
  function drawCharts() {
    if (!panelApi || S.tab !== "timeline" || !S.plan) return;
    const el = panelApi.body.querySelector('[data-slot="gantt"]'); if (!el || !window.echarts) return;
    const rows = timelineRows(), cats = rows.map(r => r.label), ms = d => new Date(`${d}T00:00:00`).getTime();
    const data = [];
    rows.forEach((r, i) => {
      if (r.ps && r.pe) data.push({ value: [i, ms(r.ps), ms(r.pe) + 864e5, 0], itemStyle: { color: r.color, opacity: 0.35 }, name: t("mon.tl.planned") });
      if (r.as && r.ae) data.push({ value: [i, ms(r.as), ms(r.ae) + 864e5, 1], itemStyle: { color: r.acolor }, name: t("mon.tl.actual") });
    });
    const now = ms(todayIso());
    ext.chart(el, th => ({
      grid: { left: 8, right: 18, top: 24, bottom: 26, containLabel: true },
      tooltip: { formatter: p => { const v = p.value; return `${esc(cats[v[0]])}<br>${esc(p.name)}: ${esc(dateText(localIso(new Date(v[1]))))} – ${esc(dateText(localIso(new Date(v[2] - 864e5))))}`; } },
      xAxis: { type: "time", position: "top", axisLabel: { color: th.muted, fontSize: 10.5, hideOverlap: true }, splitLine: { show: true, lineStyle: { color: th.grid } } },
      yAxis: { type: "category", inverse: true, data: cats, axisLabel: { color: th.text, fontSize: 10.5, fontFamily: "JetBrains Mono, ui-monospace, monospace" }, axisTick: { show: false } },
      series: [{
        type: "custom", encode: { x: [1, 2], y: 0 }, data,
        renderItem: (params, api) => {
          const cat = api.value(0), a = api.coord([api.value(1), cat]), b = api.coord([api.value(2), cat]);
          const band = api.size([0, 1])[1], actual = api.value(3) === 1;
          const h = band * (actual ? 0.28 : 0.62), y = a[1] - band * 0.31 + (actual ? band * 0.34 : 0);
          const rect = window.echarts.graphic.clipRectByRect({ x: a[0], y, width: Math.max(actual ? 6 : 2, b[0] - a[0]), height: h },
            { x: params.coordSys.x, y: params.coordSys.y, width: params.coordSys.width, height: params.coordSys.height });
          return rect && { type: "rect", shape: { ...rect, r: 2 }, style: api.style() };
        },
        markLine: { symbol: "none", silent: true, label: { formatter: t("mon.tl.today"), color: th.muted, fontSize: 10 }, lineStyle: { color: "#b23b2a", type: "dashed" }, data: [{ xAxis: now }] }
      }]
    }));
  }

  /* ---------------- actions ---------------- */
  function select(cid) {
    const it = item(cid); if (!it) return;
    S.sel = cid; S.draft = null; S.links = (it.attachments || []).map(a => ({ ...a })); S.tab = "table";
    render(); drawMap(); loadHistory(cid);
    const card = panelApi && panelApi.body.querySelector(".mon-card"); card && card.scrollIntoView({ block: "nearest" });
  }
  function applyItem(updated) {
    if (!S.plan || !updated) return;
    const i = S.plan.items.findIndex(x => x.candidate_id === updated.candidate_id);
    if (i >= 0) S.plan.items[i] = updated;
  }
  /** PATCH with the HTTP status kept on the error, so a stale if_match is detected by 409 rather than by message text. */
  async function patchReq(path, body) {
    const res = await fetch(path, { method: "PATCH", headers: { Accept: "application/json", "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const text = await res.text();
    let data = null; try { data = text ? JSON.parse(text) : null; } catch (_) { data = { detail: text }; }
    if (!res.ok) {
      const err = new Error(data && (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) || res.statusText);
      err.status = res.status; throw err;
    }
    return data;
  }
  /** Re-render while keeping whatever is typed in the open edit card. */
  function rerender() { saveDraft(); render(); }
  async function patch(cid, changes, { fromCard = false } = {}) {
    const it = item(cid); if (!it) return;
    saveDraft();
    try {
      const res = await patchReq(`${API}/plans/${encodeURIComponent(S.planId)}/items/${encodeURIComponent(cid)}`, { ...changes, if_match: it.last_event_sha256 });
      saveDraft();
      applyItem(res.item); S.error = null;
      const keptDraft = !fromCard && S.sel === cid && !!S.draft && S.draft.cid === cid && Object.keys(S.draft).some(k => k !== "cid" && k !== "status");
      ext.toast(t(keptDraft && res.changed ? "mon.d.draft_kept" : (res.changed ? "mon.d.saved" : "mon.d.unchanged"), { id: cid }));
      await refreshProgress();
      if (S.sel === cid) {
        if (fromCard) { S.draft = null; S.links = (res.item.attachments || []).map(a => ({ ...a })); }
        else if (S.draft && S.draft.cid === cid) delete S.draft.status;  // inline status wins; other unsaved fields stay
        loadHistory(cid);
      }
      fromCard ? render() : rerender(); drawMap();
    } catch (e) {
      if (e.status === 409) { saveDraft(); ext.toast(t("mon.conflict"), 6000); await loadPlan(true); return; }
      ext.toast(t("ext.error", { msg: e.message })); rerender();
    }
  }
  function saveItem(form) {
    const fd = new FormData(form), ch = {};
    ["status", "planned_start", "planned_end", "actual_start", "actual_end", "responsible", "notes"].forEach(k => { ch[k] = String(fd.get(k) || "").trim() || null; });
    const cost = String(fd.get("realised_cost") || "").trim(); ch.realised_cost = cost === "" ? null : cost;
    ch.attachments = S.links;
    patch(S.sel, ch, { fromCard: true });
  }
  async function createPlan() {
    const f = S.form; if (!f.solId) return;
    S.busy = true; S.error = null; render();
    const body = { run_id: f.runId, solution_id: f.solId, name: f.name || null, phasing: f.phasing ? { rule: f.rule, n_phases: f.nPhases } : null };
    if (f.start) { body.start_date = f.start; body.phase_months = Math.max(1, Math.min(60, parseInt(f.months, 10) || 12)); }
    try {
      const res = await ext.api(`${API}/plans`, { method: "POST", body });
      ext.toast(t("mon.created", { name: res.plan.name }));
      S.busy = false; S.tab = "summary"; S.msg = null; f.name = "";
      await loadPlans(res.plan.plan_id); drawMap(true);
    } catch (e) { S.busy = false; S.error = e.message; render(); }
  }
  async function download(kind) {
    try {
      const res = await fetch(`${API}/plans/${encodeURIComponent(S.planId)}/export.${kind}`);
      if (!res.ok) { let msg = res.statusText; try { msg = (await res.json()).detail || msg; } catch (_) { /* keep */ } throw new Error(msg); }
      const cd = res.headers.get("content-disposition") || "", m = cd.match(/filename="([^"]+)"/);
      ext.download(m ? m[1] : `izleme.${kind}`, await res.blob());
    } catch (e) { ext.toast(t("ext.error", { msg: e.message })); }
  }
  async function verify() {
    try {
      const v = await ext.api(`${API}/verify`);
      ext.toast(v.verified ? t("mon.verify_ok", { n: v.n_events }) : t("mon.verify_bad", { at: v.broken_at, reason: v.reason }), 5000);
    } catch (e) { ext.toast(t("ext.error", { msg: e.message })); }
  }
  async function removePlan() {
    const p = S.plans.find(x => x.plan_id === S.planId); if (!p) return;
    if (!window.confirm(t("mon.delete_confirm", { name: p.name }))) return;
    try {
      await ext.api(`${API}/plans/${encodeURIComponent(S.planId)}`, { method: "DELETE" });
      ext.toast(t("mon.deleted")); S.planId = ""; S.geomKey = ""; S.sel = null;
      await loadPlans();
    } catch (e) { ext.toast(t("ext.error", { msg: e.message })); }
  }

  /* ---------------- events ---------------- */
  function bind() {
    if (bound) return; bound = true;
    const root = panelApi.body;
    root.addEventListener("change", ev => {
      const el = ev.target;
      if (el.dataset && el.dataset.status) { patch(el.dataset.status, { status: el.value }); return; }
      const b = el.dataset && el.dataset.bind; if (!b) return;
      const f = S.form;
      if (b === "plan") { S.planId = el.value; S.sel = null; loadPlan(); }
      else if (b === "tlphase") { S.tlPhase = el.value; render(); }
      else if (b === "fstatus") { S.fStatus = el.value; render(); }
      else if (b === "foverdue") { S.fOverdue = el.checked; render(); }
      else if (b === "frun") { f.runId = el.value; f.solId = ""; loadSolutions(); }
      else if (b === "fsol") { f.solId = el.value; }
      else if (b === "fphasing") { f.phasing = el.checked; render(); }
      else if (b === "frule") { f.rule = el.value; }
      else if (b === "fnph") { f.nPhases = parseInt(el.value, 10) || 3; }
      else if (b === "fstart") { f.start = el.value; }
      else if (b === "fmonths") { f.months = parseInt(el.value, 10) || 12; }
    });
    root.addEventListener("input", ev => {
      const b = ev.target.dataset && ev.target.dataset.bind;
      if (b === "fname") S.form.name = ev.target.value;
      if (b === "ftext") {
        S.fText = ev.target.value; const pos = ev.target.selectionStart; render();
        const inp = root.querySelector('[data-bind="ftext"]'); if (inp) { inp.focus(); try { inp.setSelectionRange(pos, pos); } catch (_) { /* search input */ } }
      }
    });
    root.addEventListener("submit", ev => {
      ev.preventDefault();
      const form = ev.target;
      if (form.dataset.form === "new") createPlan();
      if (form.dataset.form === "item") saveItem(form);
    });
    root.addEventListener("click", ev => {
      if (ev.target.closest("select, input, textarea, a")) return;
      const btn = ev.target.closest("button");
      if (!btn) { const row = ev.target.closest("tr[data-cid]"); if (row) select(row.dataset.cid); return; }
      if (btn.dataset.tab) { S.tab = btn.dataset.tab; S.msg = null; render(); if (S.tab === "new" && !S.form.sols) loadSolutions(); return; }
      const act = btn.dataset.act;
      if (act === "csv" || act === "xlsx" || act === "geojson") download(act);
      else if (act === "verify") verify();
      else if (act === "delete") removePlan();
      else if (act === "close") { S.sel = null; S.hist = null; S.draft = null; render(); drawMap(); }
      else if (act === "rmlink") { saveDraft(); S.links.splice(+btn.dataset.i, 1); render(); }
      else if (act === "addlink") {
        const card = btn.closest(".mon-card"), url = card.querySelector('[data-link="url"]').value.trim(), label = card.querySelector('[data-link="label"]').value.trim();
        if (!/^https?:\/\/[^\s<>"\\`]+$/i.test(url)) { ext.toast(t("ext.error", { msg: t("mon.d.link_url") })); return; }
        saveDraft(); if (!S.links.some(a => a.url === url)) S.links.push({ url, label: label || null }); render();
      }
    });
  }
  /** Keep unsaved form values (only those differing from the stored item) across re-renders; never written into the plan state. */
  function saveDraft() {
    const form = panelApi && panelApi.body.querySelector('form[data-form="item"]'); if (!form || !S.sel || form.dataset.cid !== S.sel) return;
    const base = item(S.sel) || {}, fd = new FormData(form), d = { ...(S.draft && S.draft.cid === S.sel ? S.draft : {}), cid: S.sel };
    const norm = v => (v === null || v === undefined) ? "" : String(v);
    ["status", "planned_start", "planned_end", "actual_start", "actual_end", "responsible", "notes", "realised_cost"].forEach(k => {
      if (!fd.has(k)) return;
      const v = String(fd.get(k) || "");
      if (norm(base[k]) === v) delete d[k]; else d[k] = v === "" ? null : v;
    });
    S.draft = d;
  }

  ext.on("portfolio", d => {
    if (!d || !d.solution_id) return;
    const f = S.form;
    f.runId = d.run_id ? String(d.run_id) : f.runId; f.solId = String(d.solution_id);
    S.msg = t("mon.from_event", { sid: f.solId });
    if (S.ready) { if (!S.plan) S.tab = "new"; if (isOpen()) loadSolutions(); else f.sols = null; }
  });
  ext.on("lang", () => { if (panelApi && S.ready) render(); });
  ext.on("theme", () => { if (isOpen()) { clearMap(); drawMap(); } });
  ext.on("panel-close", id => { if (id === "monitor") clearMap(); });
  ext.on("panel-open", id => { if (id === "monitor" && S.plan) drawMap(); });

  function open() {
    panelApi = ext.panel("monitor", { titleKey: "mon.title", wide: true, icon: "◔" });
    panelApi.el.classList.add("mon-panel");
    bind();
    panelApi.show();
    if (!S.ready) init(); else { render(); drawMap(); }
  }

  ext.register({
    id: "monitor", icon: "◔", titleKey: "mon.title", subtitleKey: "mon.subtitle",
    keywords: ["izleme", "monitoring", "uygulama", "implementation", "ihale", "tender", "yapım", "construction", "gantt", "takvim", "durum", "status"],
    open
  });
})();
