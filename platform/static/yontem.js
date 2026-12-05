/* Yöntem kılavuzu: metin tek dizgi tablosundan (static/i18n.json, TR varsayılan / EN) gelir; denklemler yerel KaTeX ile
 * dil uygulandıktan sonra işlenir; doğrulanmış kaynaklar tez kaynakçasından okunur. */
(function () {
  "use strict";
  const ui = window.PARETIZ;
  const esc = ui.escapeHtml;
  const STEPS = ["veri_od", "degerlendirici", "tabanlar", "kesin_referans", "nsga2", "kalite"];
  let references = null;

  function renderMath() {
    if (!window.renderMathInElement) return false;
    window.renderMathInElement(document.body, {
      delimiters: [{ left: "$$", right: "$$", display: true }, { left: "\\(", right: "\\)", display: false }],
      throwOnError: false
    });
    document.documentElement.dataset.mathRendered = "true";
    return true;
  }

  function renderReferences() {
    const target = document.getElementById("refList");
    const source = document.getElementById("refSource");
    if (!references) return;
    if (references.error) {
      source.textContent = ui.t("yontem.refs_error", { message: references.error });
      return;
    }
    const data = references;
    source.textContent = ui.t("yontem.refs_source", { source: data.source || ui.t("yontem.refs_default_source") })
      + (data.missing?.length ? ui.t("yontem.refs_missing", { keys: data.missing.join(", ") }) : "");
    target.innerHTML = Object.entries(data.steps || {}).map(([step, refs]) => `
      <h3>${esc(STEPS.includes(step) ? ui.t(`yontem.step.${step}`) : step)}</h3>
      <ol class="ref-list">${refs.map(ref => `<li id="ref-${esc(ref.key)}">${esc(ref.citation)}${ref.doi ? ` <a href="${esc(ref.doi_url)}" rel="noopener" target="_blank">doi:${esc(ref.doi)}</a>` : ""}</li>`).join("")}</ol>`).join("");
    document.querySelectorAll(".manual-step[data-step]").forEach(section => {
      const refs = data.steps?.[section.dataset.step] || [];
      section.querySelector(".step-refs")?.remove();
      if (!refs.length) return;
      const p = document.createElement("p");
      p.className = "step-refs";
      p.textContent = ui.t("yontem.refs_prefix");
      refs.forEach((ref, index) => {
        const a = document.createElement("a");
        a.href = `#ref-${ref.key}`;
        a.textContent = ref.citation.split(" (")[0] + ` (${(ref.citation.match(/\((\d{4})\)/) || [])[1] || "—"})`;
        p.append(a);
        if (index < refs.length - 1) p.append(document.createTextNode("; "));
      });
      section.append(p);
    });
  }

  async function loadReferences() {
    try {
      const response = await window.fetch(`${window.PARKOPT_CONFIG.apiBaseUrl}${window.PARKOPT_CONFIG.endpoints.methodologyReferences}`, { headers: { Accept: "application/json" } });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      references = await response.json();
    } catch (error) {
      references = { error: error.message };
    }
    renderReferences();
  }

  /** Apply the current language, then typeset: data-i18n(-html) replaces the TeX source, so KaTeX must run afterwards. */
  function localize() {
    ui.applyStatic();
    document.title = ui.t("yontem.paretiz_yontem_kilavuzu");
    renderReferences();
    renderMath();
    document.documentElement.dataset.i18nApplied = ui.lang();
  }

  document.addEventListener("DOMContentLoaded", async () => {
    document.getElementById("btnPrint")?.addEventListener("click", () => window.print());
    await ui.i18nReady;
    if (window.renderMathInElement) localize();
    else window.addEventListener("load", localize, { once: true });
    loadReferences();
    document.addEventListener("paretiz:lang", localize);
  });
})();
