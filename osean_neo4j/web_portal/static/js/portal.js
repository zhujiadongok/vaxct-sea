(() => {
  const state = {
    nct: null,
    selected: "study",
    layout: null,
    counts: {},
    catalog: [],
    catalogTotal: 0,
    catalogKey: "",
    designOptions: null,
    meta: null,
    view: "search",
    searchOptions: null,
    searchQuery: null,
    searchPage: 1,
    cameFromResults: false,
  };

  let applyingHistory = false;

  function showView(name) {
    state.view = name;
    document.body.dataset.view = name;
    const search = $("viewSearch");
    const results = $("viewResults");
    const study = $("viewStudy");
    if (search) search.classList.toggle("hidden", name !== "search");
    if (results) results.classList.toggle("hidden", name !== "results");
    if (study) study.classList.toggle("hidden", name !== "study");
    updateBackLabels();
    window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
  }

  function backLabel() {
    return state.searchQuery ? "← Back to search results" : "← Back to search";
  }

  function updateBackLabels() {
    const text = backLabel();
    ["btnBackResults", "btnBackStudy"].forEach((id) => {
      if ($(id)) $(id).textContent = text;
    });
  }

  function snapshotRoute() {
    return {
      portal: "osean",
      view: state.view,
      nct: state.view === "study" ? state.nct : null,
      query: state.searchQuery,
      page: state.searchPage,
      cameFromResults: state.cameFromResults,
      depth: 0,
    };
  }

  function routeHref(route) {
    const q = new URLSearchParams();
    if (route.view && route.view !== "search") q.set("view", route.view);
    if (route.nct) q.set("nct", route.nct);
    if (route.view === "results" && route.query) {
      Object.entries(route.query).forEach(([key, value]) => {
        if (value !== undefined && value !== null && String(value) !== "") q.set(key, String(value));
      });
    }
    const text = q.toString();
    return text ? `${location.pathname}?${text}` : location.pathname;
  }

  function writeHistory(mode) {
    const prevDepth = (history.state && history.state.depth) || 0;
    const route = snapshotRoute();
    route.depth = mode === "push" ? prevDepth + 1 : prevDepth;
    const href = routeHref(route);
    if (mode === "replace") history.replaceState(route, "", href);
    else history.pushState(route, "", href);
  }

  function restoreSearchForm(query) {
    if (!query) return;
    const map = {
      fKeyword: "keyword",
      fCondition: "condition",
      fVaccine: "vaccine",
      fVo: "vo_id",
      fPhase: "phase",
      fType: "study_type",
      fEnroll: "enrollment",
      fStatus: "status",
      fHasVo: "has_vo",
      fCohort: "cohort",
    };
    Object.entries(map).forEach(([id, key]) => {
      if (!$(id) || !Object.prototype.hasOwnProperty.call(query, key)) return;
      const fallback = id === "fEnroll" ? "any" : id === "fHasVo" || id === "fCohort" ? "all" : "";
      $(id).value = query[key] == null || query[key] === "" ? fallback : query[key];
    });
  }

  function routeFromLocation() {
    const q = new URLSearchParams(location.search);
    const nct = (q.get("nct") || "").toUpperCase();
    const queryKeys = ["keyword", "condition", "vaccine", "vo_id", "phase", "study_type", "enrollment", "status", "has_vo", "cohort", "page"];
    const hasSearch = queryKeys.some((key) => q.has(key));
    let view = q.get("view") || (nct ? "study" : hasSearch ? "results" : "search");
    let query = null;
    if (view === "results" || hasSearch) {
      query = {
        keyword: q.get("keyword") || "",
        condition: q.get("condition") || "",
        vaccine: q.get("vaccine") || "",
        vo_id: q.get("vo_id") || "",
        phase: q.get("phase") || "",
        study_type: q.get("study_type") || "",
        enrollment: q.get("enrollment") || "any",
        status: q.get("status") || "",
        has_vo: q.get("has_vo") || "all",
        cohort: q.get("cohort") || "all",
        page: q.get("page") || "1",
        page_size: q.get("page_size") || "20",
      };
    }
    return {
      portal: "osean",
      view,
      nct: nct || null,
      query,
      page: Number((query && query.page) || 1),
      cameFromResults: view === "study" && !!query,
      depth: 0,
    };
  }

  async function applyRoute(route) {
    applyingHistory = true;
    try {
      const next = route || routeFromLocation();
      if (next.query) {
        state.searchQuery = next.query;
        state.searchPage = Number(next.page || next.query.page || 1);
        restoreSearchForm(next.query);
      }
      state.cameFromResults = !!next.cameFromResults;
      if (next.view === "study" && next.nct) {
        await openStudy(next.nct);
        return;
      }
      if (next.view === "results" && next.query) {
        await runSearch(state.searchPage, { record: false, params: next.query });
        return;
      }
      showView("search");
    } finally {
      applyingHistory = false;
    }
  }

  function fallbackBack() {
    if (state.view === "study" && state.searchQuery) {
      runSearch(state.searchPage || 1, { record: false }).then(() => writeHistory("replace")).catch(console.error);
      return;
    }
    showView("search");
    writeHistory("replace");
  }

  function goBack() {
    if (history.state && history.state.portal === "osean" && Number(history.state.depth) > 0) {
      history.back();
      return;
    }
    fallbackBack();
  }

  const $ = (id) => document.getElementById(id);

  function syncPickerToFigure() {
    const wrap = document.querySelector(".figure-wrap");
    const picker = document.querySelector(".table-picker");
    if (!wrap || !picker) return;
    const h = Math.round(wrap.getBoundingClientRect().height);
    if (h > 80) picker.style.maxHeight = `${h}px`;
  }

  window.addEventListener("resize", () => syncPickerToFigure());

  function on(id, event, handler) {
    const el = $(id);
    if (!el) {
      console.warn("missing element #" + id);
      return;
    }
    el.addEventListener(event, handler);
  }

  async function jget(url) {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error(`${url} → ${r.status}`);
    return r.json();
  }

  function escapeHtml(s) {
    return String(s ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function cleanVal(v) {
    const s = String(v ?? "").trim();
    if (!s || ["nan", "none", "null", "nat"].includes(s.toLowerCase())) return "";
    return s;
  }

  function renderTable(payload) {
    const wrap = $("tableWrap");
    if ($("tableTitle")) $("tableTitle").textContent = payload.display || payload.table;
    if (!payload.rows || !payload.rows.length) {
      wrap.innerHTML = `<div class="empty">No rows in <code>${escapeHtml(payload.table)}</code> for this NCT.</div>`;
      return;
    }
    const cols = (payload.columns || []).slice(0, 10);
    const thead = cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("");
    const body = payload.rows
      .map((row) => {
        const tds = cols
          .map((c) => {
            let v = String(row[c] ?? "");
            if (v.length > 120) v = v.slice(0, 117) + "…";
            return `<td>${escapeHtml(v)}</td>`;
          })
          .join("");
        return `<tr>${tds}</tr>`;
      })
      .join("");
    wrap.innerHTML = `<table class="data"><thead><tr>${thead}</tr></thead><tbody>${body}</tbody></table>`;
  }

  function buildButtons() {
    const host = $("tableButtons");
    if (!host) return;
    const keys = (state.layout && state.layout.tables) || [];
    host.innerHTML = "";
    keys.forEach((key) => {
      const n = state.counts[key] ?? 0;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.dataset.key = key;
      btn.textContent = `${labelOf(key)} (${n})`;
      if (key === state.selected) btn.classList.add("active");
      btn.addEventListener("click", () => selectTable(key));
      host.appendChild(btn);
    });
  }

  function labelOf(key) {
    const n = (state.layout && state.layout.nodes.find((x) => x.key === key)) || null;
    return n ? n.label : key;
  }

  async function selectTable(key, opts) {
    if (!state.nct) return;
    state.selected = key;
    buildButtons();
    const drawFigure = !opts || opts.figure !== false;
    if (drawFigure) refreshFigure();
    if ($("tableWrap")) {
      $("tableWrap").innerHTML = `<div class="loading">Loading ${escapeHtml(key)}…</div>`;
    }
    const payload = await jget(`/api/nct/${state.nct}/table/${key}?limit=50`);
    renderTable(payload);
  }

  function refreshFigure() {
    if (!state.nct || !$("seaFigure")) return;
    if (!state.counts || !Object.keys(state.counts).length) return;
    const q = new URLSearchParams({
      selected: state.selected || "study",
      t: String(Date.now()),
    });
    // Always send counts (even zeros) so server never re-scans huge CSVs
    q.set("counts", JSON.stringify(state.counts || {}));
    const img = $("seaFigure");
    img.onload = () => {
      const tip = document.querySelector(".figure-wrap .fig-status");
      if (tip) tip.classList.add("hidden");
      syncPickerToFigure();
    };
    img.onerror = () => {
      const tip = document.querySelector(".figure-wrap .fig-status");
      if (tip) {
        tip.classList.remove("hidden");
        tip.textContent = "Could not render SEA-CDM figure.";
      }
    };
    img.src = `/api/nct/${state.nct}/figure.png?${q.toString()}`;
  }

  function hitTest(img, clientX, clientY) {
    if (!state.layout) return null;
    const rect = img.getBoundingClientRect();
    const fx = (clientX - rect.left) / rect.width;
    const fy = 1 - (clientY - rect.top) / rect.height;
    const [ax0, ay0, aw, ah] = state.layout.ax;
    if (fx < ax0 || fx > ax0 + aw || fy < ay0 || fy > ay0 + ah) return null;
    const [x0, x1] = state.layout.xlim || [0, 1];
    const [y0, y1] = state.layout.ylim || [0, 1];
    const dataX = x0 + ((fx - ax0) / aw) * (x1 - x0);
    const dataY = y0 + ((fy - ay0) / ah) * (y1 - y0);
    for (const node of state.layout.nodes) {
      const scale = node.key === state.selected ? 1.06 : 1.0;
      const hw = (node.w * scale) / 2;
      const hh = (node.h * scale) / 2;
      if (Math.abs(dataX - node.x) <= hw && Math.abs(dataY - node.y) <= hh) {
        return node.key;
      }
    }
    return null;
  }

  function searchScopeLines(query) {
    if (!query) return [];
    const phases = phasesMode();
    const lines = [];
    const add = (label, value, skip) => {
      const text = String(value || "").trim();
      if (!text || (skip && skip.includes(text))) return;
      lines.push(`${label}: ${text}`);
    };
    add("Keyword", query.keyword);
    add("Condition", query.condition);
    if (!phases) {
      add("Vaccine", query.vaccine);
      add("VO ID", query.vo_id);
    }
    add("Phase", query.phase, ["Any phase"]);
    add("Type", query.study_type, ["Any type"]);
    const enrollLabels = {
      le_50: "1–50",
      "51_100": "51–100",
      "101_500": "101–500",
      "501_1000": "501–1000",
      gt_1000: "More than 1000",
    };
    add("Enrollment", query.enrollment === "any" ? "" : enrollLabels[query.enrollment] || query.enrollment);
    add("Status", query.status, ["All statuses"]);
    if (phases) add("Cohort", query.cohort === "all" ? "All isolation" : query.cohort);
    else add("Has VO", query.has_vo === "with_vo" ? "Yes · has VO" : query.has_vo === "without_vo" ? "No · no VO" : "All trials");
    if (!lines.length) lines.push(phases ? "All isolation trials" : "All trials");
    return lines;
  }

  function renderSearchScope() {
    const box = $("searchScope");
    const label = $("voFilterLabel");
    const filter = $("voFilter");
    const active = !!state.searchQuery;
    if (box) {
      box.classList.toggle("hidden", !active);
      if (active) {
        box.innerHTML = `<div class="scope-h">Current search</div>${searchScopeLines(state.searchQuery)
          .map((line) => `<div class="scope-line">${escapeHtml(line)}</div>`)
          .join("")}`;
      }
    }
    if (label) label.classList.toggle("hidden", active);
    if (filter) filter.classList.toggle("hidden", active);
  }

  function fillCatalogSelect(items) {
    state.catalog = items || [];
    const sel = $("nctSelect");
    if (!sel) return;
    sel.innerHTML = "";
    state.catalog.forEach((item) => {
      const opt = document.createElement("option");
      opt.value = item.nct_id;
      opt.textContent = item.label || item.nct_id;
      sel.appendChild(opt);
    });
    if (state.catalog.length) {
      const current = state.nct && state.catalog.find((x) => x.nct_id === state.nct);
      const prefer = current || state.catalog.find((x) => x.nct_id === "NCT00000105") || state.catalog[0];
      sel.value = prefer.nct_id;
    }
  }

  async function loadCatalog() {
    renderSearchScope();
    if ($("catalogHint")) $("catalogHint").textContent = "Loading catalog…";
    if (state.searchQuery) {
      const qs = new URLSearchParams({ ...state.searchQuery, page: "1", page_size: "0" });
      const data = await jget(`/api/search?${qs.toString()}`);
      state.catalogKey = JSON.stringify({ ...state.searchQuery, page: "1", page_size: "0" });
      state.catalogTotal = Number(data.n || 0);
      fillCatalogSelect(data.items || []);
      refreshCatalogHint();
      return;
    }
    const voEl = document.querySelector('input[name="vo"]:checked');
    const vo = voEl ? voEl.value : (document.body?.dataset?.portalMode === "phases" ? "all" : "with_vo");
    const data = await jget(`/api/catalog?vo=${encodeURIComponent(vo)}`);
    state.catalogKey = `vo:${vo}`;
    state.catalogTotal = Number(data.n || (data.items || []).length);
    fillCatalogSelect(data.items || []);
    refreshCatalogHint();
  }

  function selectCatalogNct(nct) {
    const sel = $("nctSelect");
    if (!sel || !nct) return false;
    if (![...sel.options].some((o) => o.value === nct)) return false;
    sel.value = nct;
    return true;
  }

  function refreshCatalogHint() {
    if (!$("catalogHint")) return;
    const n = Number(state.catalogTotal || (state.catalog || []).length);
    if (state.nct && Object.keys(state.counts || {}).length) {
      $("catalogHint").textContent = `${n.toLocaleString()} studies · viewing ${state.nct}`;
    } else if (state.nct) {
      $("catalogHint").textContent = `Opening ${state.nct}…`;
    } else {
      $("catalogHint").textContent = `${n.toLocaleString()} studies in this filter`;
    }
  }

  async function syncCatalogToNct(nct) {
    if (!nct) return;
    renderSearchScope();
    const wantKey = state.searchQuery
      ? JSON.stringify({ ...state.searchQuery, page: "1", page_size: "0" })
      : state.catalogKey;
    if (state.searchQuery && state.catalogKey !== wantKey) {
      await loadCatalog();
    }
    if (!selectCatalogNct(nct)) {
      if (!state.searchQuery) {
        const radio = document.querySelector('input[name="vo"][value="all"]');
        if (radio && !radio.checked) {
          radio.checked = true;
          await loadCatalog();
        }
      }
      if (!selectCatalogNct(nct) && $("nctSelect")) {
        const opt = document.createElement("option");
        opt.value = nct;
        opt.textContent = nct;
        $("nctSelect").appendChild(opt);
        $("nctSelect").value = nct;
      }
    }
    refreshCatalogHint();
  }

  async function openStudy(nct) {
    nct = String(nct || "").trim().toUpperCase();
    const m = nct.match(/NCT\d+/);
    nct = m ? m[0] : nct;
    if (!nct) return;

    showView("study");
    state.nct = nct;
    state.selected = "study";
    if (!applyingHistory) writeHistory("push");
    if ($("titlebar")) $("titlebar").textContent = "Loading…";
    if ($("meta")) $("meta").textContent = "";
    if ($("tableWrap")) {
      $("tableWrap").innerHTML = `<div class="loading">Loading ${escapeHtml(nct)}…</div>`;
    }
    if ($("catalogHint")) $("catalogHint").textContent = `Opening ${nct}…`;

    // Meta + table first (fast); counts/figure can follow
    const meta = await jget(`/api/nct/${nct}`);
    state.meta = meta;
    const title = meta.study_name || "Vaccine clinical trial";
    if ($("titlebar")) {
      $("titlebar").innerHTML = `<span class="nct">${escapeHtml(meta.nct_id)}</span>${escapeHtml(title)}`;
    }
    const bits = [];
    const vo = cleanVal(meta.arch_vo);
    if (vo) {
      bits.push(
        `VO <code>${escapeHtml(vo)}</code>${cleanVal(meta.how) ? ` (${escapeHtml(cleanVal(meta.how))})` : ""}`
      );
    }
    const phase = cleanVal(meta.phase);
    if (phase) bits.push(`phase <code>${escapeHtml(phase)}</code>`);
    if (cleanVal(meta.disease_conditions)) {
      const d = cleanVal(meta.disease_conditions);
      bits.push(`disease <code>${escapeHtml(d.length > 80 ? d.slice(0, 77) + "…" : d)}</code>`);
    }
    if ($("meta")) $("meta").innerHTML = bits.join(" · ");

    // Buttons start empty; figure waits for real counts so nodes are not stuck at ∅ 0
    state.counts = {};
    buildButtons();
    const figHost = document.querySelector(".figure-wrap");
    if (figHost) {
      let tip = figHost.querySelector(".fig-status");
      if (!tip) {
        tip = document.createElement("div");
        tip.className = "fig-status loading";
        tip.style.padding = "18px";
        tip.style.textAlign = "center";
        figHost.prepend(tip);
      }
      tip.textContent = "Computing table counts, then drawing SEA-CDM figure…";
      tip.classList.remove("hidden");
    }
    if ($("seaFigure")) {
      $("seaFigure").removeAttribute("src");
      $("seaFigure").alt = "Loading SEA-CDM figure with counts";
    }
    const countsPromise = jget(`/api/nct/${nct}/counts`);
    syncCatalogToNct(nct).catch(console.error);
    await selectTable("study", { figure: false });

    if ($("catalogHint")) $("catalogHint").textContent = `Loading schema counts for ${nct}…`;
    countsPromise
      .then((counts) => {
        if (state.nct !== nct) return;
        state.counts = counts || {};
        buildButtons();
        refreshFigure();
        refreshCatalogHint();
      })
      .catch((e) => {
        console.error(e);
        const tip = document.querySelector(".figure-wrap .fig-status");
        if (tip) tip.textContent = `Counts failed: ${e.message}`;
        if ($("catalogHint")) $("catalogHint").textContent = `Counts failed: ${e.message}`;
      });

    loadQuery(nct);
    loadAe(nct);
    fillDesignFromStudy(meta);
    if ($("designBody")) {
      $("designBody").innerHTML =
        `<div class="empty">Fields filled from <code>${escapeHtml(nct)}</code>. Change any condition, then click <b>Recommend design</b>.</div>`;
    }
  }

  function fillSelect(id, items, selected) {
    const el = $(id);
    if (!el) return;
    el.innerHTML = "";
    const rows = items || [];
    rows.forEach((item) => {
      const opt = document.createElement("option");
      if (item && typeof item === "object") {
        opt.value = item.id;
        opt.textContent = item.label || item.id;
      } else {
        opt.value = String(item);
        opt.textContent = String(item);
      }
      el.appendChild(opt);
    });
    if (selected && [...el.options].some((o) => o.value === selected)) {
      el.value = selected;
    }
  }

  function diseaseBucket(text) {
    const t = String(text || "").toLowerCase();
    for (const key of [
      "covid",
      "influenza",
      "pneumococcal",
      "meningococcal",
      "hepatitis",
      "hpv",
      "rsv",
      "malaria",
      "zoster",
      "rotavirus",
      "cancer",
    ]) {
      if (t.includes(key)) return key;
    }
    return "other";
  }

  async function loadDesignOptions() {
    try {
      const data = await jget("/api/design/options");
      state.designOptions = data;
      if (!data || data.ok === false) return;
      fillSelect("designDisease", data.diseases);
      fillSelect("designPhase", data.phases);
      fillSelect("designPurpose", data.purposes);
      if (data.mode === "phases") {
        fillSelect("designIvType", data.intervention_types);
      } else {
        fillSelect("designVo", data.vaccines);
        fillSelect("designPlatform", data.platforms);
      }
    } catch (e) {
      console.error(e);
    }
  }

  function fillDesignFromStudy(meta) {
    if (!meta || !state.designOptions) return;
    const phases = document.body?.dataset?.portalMode === "phases";
    if (phases) {
      const cond = String(meta.disease_conditions || "Social Isolation");
      const diseaseSel = $("designDisease");
      if (diseaseSel) {
        const hit = [...diseaseSel.options].find((o) =>
          cond.toLowerCase().includes(o.value.toLowerCase())
        );
        diseaseSel.value = hit ? hit.value : diseaseSel.options[0]?.value || "";
      }
    } else {
      const diseaseSel = $("designDisease");
      const opts = diseaseSel ? [...diseaseSel.options].map((o) => o.value) : [];
      let bucket = diseaseBucket(meta.disease_conditions);
      if (!opts.includes(bucket) && opts.includes("other")) bucket = "other";
      if (diseaseSel && opts.includes(bucket)) diseaseSel.value = bucket;
      const vo = String(meta.arch_vo || "").split(";")[0].trim();
      if ($("designVo") && vo && [...$("designVo").options].some((o) => o.value === vo)) {
        $("designVo").value = vo;
      }
      const plat = String(meta.vaccine_type_vo_id || vo).trim();
      if ($("designPlatform") && plat && [...$("designPlatform").options].some((o) => o.value === plat)) {
        $("designPlatform").value = plat;
      }
    }
    const phase = String(meta.phase || "").trim();
    if ($("designPhase") && phase && [...$("designPhase").options].some((o) => o.value === phase)) {
      $("designPhase").value = phase;
    }
    const purpose = String(meta.primary_purpose || "").trim();
    if ($("designPurpose") && purpose && [...$("designPurpose").options].some((o) => o.value === purpose)) {
      $("designPurpose").value = purpose;
    }
  }

  function queryMode() {
    const el = document.querySelector('input[name="qmode"]:checked');
    return el ? el.value : "exact";
  }

  async function loadQuery(nct) {
    const body = $("queryBody");
    const metrics = $("queryMetrics");
    if (!body) return;
    body.innerHTML = `<div class="loading">Loading related trials…</div>`;
    if (metrics) metrics.innerHTML = "";
    try {
      const mode = queryMode();
      const data = await jget(
        `/api/nct/${nct}/related?mode=${encodeURIComponent(mode)}&limit=80`
      );
      const phases = document.body?.dataset?.portalMode === "phases";
      if (metrics) {
        metrics.innerHTML = phases
          ? `
          <div class="metric"><div class="k">Similarity space</div><div class="v">Isolation cohort</div></div>
          <div class="metric"><div class="k">Strict matches</div><div class="v">${Number(data.exact_n || 0).toLocaleString()}</div></div>
          <div class="metric"><div class="k">Expanded pool</div><div class="v">${Number(data.ontology_n || 0).toLocaleString()} <span style="font-size:0.8rem;color:#2d6a45">(+${Number(data.delta || 0)})</span></div></div>`
          : `
          <div class="metric"><div class="k">This NCT’s VO</div><div class="v">${escapeHtml(cleanVal(data.vo).startsWith("VO_") ? cleanVal(data.vo) : "—")}</div></div>
          <div class="metric"><div class="k">Exact same VO</div><div class="v">${Number(data.exact_n || 0).toLocaleString()}</div></div>
          <div class="metric"><div class="k">With ontology expand</div><div class="v">${Number(data.ontology_n || 0).toLocaleString()} <span style="font-size:0.8rem;color:#2d6a45">(+${Number(data.delta || 0)})</span></div></div>`;
      }
      if (data.note && !(data.rows || []).length) {
        body.innerHTML = `<div class="empty">${escapeHtml(data.note)}</div>`;
        return;
      }
      const rows = data.rows || [];
      if (!rows.length) {
        body.innerHTML = phases
          ? `<div class="empty">No similar isolation trials above the threshold.</div>`
          : `<div class="empty">No other trials for VO <code>${escapeHtml(data.vo)}</code>.</div>`;
        return;
      }
      const modeLabel = phases
        ? mode === "ontology"
          ? "expanded similarity"
          : "strict similarity"
        : mode === "ontology"
          ? "ontology expand"
          : "exact VO";
      body.innerHTML = `
        <p class="hint">${escapeHtml(modeLabel)} · ${rows.length} trials shown
        ${data.only_ontology_n ? ` · ${data.only_ontology_n} softer matches` : ""}
        ${data.note && phases ? ` · ${escapeHtml(data.note)}` : ""}
        · click an NCT to open it</p>
        <div class="table-wrap"><table class="data">
          <thead><tr><th>NCT</th><th>Study name</th><th>${phases ? "Similarity" : "VO"}</th><th>${phases ? "Softer match" : "Added by ontology"}</th></tr></thead>
          <tbody>
            ${rows
              .map(
                (r) => `<tr>
                  <td><a class="nct-link" data-nct="${escapeHtml(r.nct_id)}">${escapeHtml(r.nct_id)}</a></td>
                  <td>${escapeHtml(r.study_name)}</td>
                  <td>${escapeHtml(r.arch_vo)}</td>
                  <td>${r.added_by_ontology ? "yes" : ""}</td>
                </tr>`
              )
              .join("")}
          </tbody>
        </table></div>`;
      body.querySelectorAll("a.nct-link").forEach((a) => {
        a.addEventListener("click", (ev) => {
          ev.preventDefault();
          const id = a.dataset.nct;
          if ($("nctPaste")) $("nctPaste").value = id;
          if ($("nctSelect")) {
            const opt = [...$("nctSelect").options].find((o) => o.value === id);
            if (opt) $("nctSelect").value = id;
          }
          state.cameFromResults = false;
          openStudy(id).catch(console.error);
          activateTab("flow");
        });
      });
    } catch (e) {
      body.innerHTML = `<div class="empty">${escapeHtml(e.message)}</div>`;
    }
  }

  async function loadAe(nct) {
    const body = $("aeBody");
    if (!body) return;
    body.innerHTML = `<div class="loading">Loading reported and predicted AEs…</div>`;
    try {
      const data = await jget(`/api/nct/${nct}/ae?top_n=15`);
      const reported = data.reported || [];
      const predicted = data.predicted || [];
      let html = "";

      html += `<div class="subh">Reported AEs on ${escapeHtml(nct)}</div>`;
      if (!reported.length) {
        html += `<div class="empty">${escapeHtml(data.reported_note || "No reported AE rows.")}</div>`;
      } else {
        const src = data.reported_source ? ` · source: ${escapeHtml(data.reported_source)}` : "";
        const cols = Object.keys(reported[0]);
        html += `<p class="hint">${reported.length} terms${src}</p>
          <div class="table-wrap"><table class="data">
          <thead><tr>${cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>
          <tbody>${reported
            .map(
              (r) =>
                `<tr>${cols.map((c) => `<td>${escapeHtml(String(r[c] ?? "").slice(0, 100))}</td>`).join("")}</tr>`
            )
            .join("")}</tbody></table></div>`;
      }

      html += `<div class="subh">Predicted AEs for this Material context</div>`;
      if (data.predicted_note) {
        html += `<p class="hint">${escapeHtml(data.predicted_note)}</p>`;
      }
      if (!predicted.length) {
        html += `<div class="empty">No predictions available.</div>`;
      } else {
        const cols = Object.keys(predicted[0]).slice(0, 8);
        html += `<div class="table-wrap"><table class="data">
          <thead><tr>${cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>
          <tbody>${predicted
            .map(
              (r) =>
                `<tr>${cols.map((c) => `<td>${escapeHtml(String(r[c] ?? "").slice(0, 100))}</td>`).join("")}</tr>`
            )
            .join("")}</tbody></table></div>`;
      }
      body.innerHTML = html;
    } catch (e) {
      body.innerHTML = `<div class="empty">${escapeHtml(e.message)}</div>`;
    }
  }

  async function loadDesign() {
    const body = $("designBody");
    if (!body) return;
    const phases = document.body?.dataset?.portalMode === "phases";
    const method = phases ? "feature_knn" : "ontsim_knn";
    const params = new URLSearchParams({
      method,
      k: "20",
      disease: ($("designDisease") && $("designDisease").value) || "",
      phase: ($("designPhase") && $("designPhase").value) || "",
      purpose: ($("designPurpose") && $("designPurpose").value) || "",
      arch_vo: ($("designVo") && $("designVo").value) || "",
      vo_platform: ($("designPlatform") && $("designPlatform").value) || "",
      intervention_type: ($("designIvType") && $("designIvType").value) || "",
      nct: state.nct || "",
    });
    body.innerHTML = `<div class="loading">Generating design recommendation…</div>`;
    try {
      const data = await jget(`/api/design/recommend?${params.toString()}`);
      if (!data.ok) {
        body.innerHTML = `<div class="empty">${escapeHtml(data.note || "Design unavailable")}</div>`;
        return;
      }
      const q = data.query || {};
      const rec = data.recommendation || {};
      const support = data.support || [];
      const recRows = Object.entries(rec).map(([field, value]) => ({ field, value }));
      let html = `<p class="hint">Query from selected conditions:
        disease=<code>${escapeHtml(q.disease || "")}</code>,
        phase=<code>${escapeHtml(q.phase || "")}</code>,
        purpose=<code>${escapeHtml(q.purpose || "")}</code>`;
      if (phases) {
        html += `, intervention=<code>${escapeHtml(q.intervention_type || "")}</code>`;
      } else {
        html += `, Material=<code>${escapeHtml(q.arch_vo || "")}</code>, platform=<code>${escapeHtml(q.vo_platform || "")}</code>`;
      }
      html += `</p>`;
      if (data.note) html += `<p class="hint">${escapeHtml(data.note)}</p>`;
      html += `<div class="subh">Suggested design fields</div>`;
      if (!recRows.length) {
        html += `<div class="empty">No recommendation returned.</div>`;
      } else {
        html += `<div class="table-wrap"><table class="data">
          <thead><tr><th>field</th><th>value</th></tr></thead>
          <tbody>${recRows
            .map(
              (r) =>
                `<tr><td>${escapeHtml(r.field)}</td><td>${escapeHtml(String(r.value))}</td></tr>`
            )
            .join("")}</tbody></table></div>`;
      }
      if (data.paper_field_mean_acc != null) {
        html += `<p class="hint">Paper field-mean accuracy for this method family: ${Number(
          data.paper_field_mean_acc
        ).toFixed(3)}</p>`;
      }
      html += `<div class="subh">Supporting neighbor trials</div>`;
      if (!support.length) {
        html += `<div class="empty">No neighbor list for this method.</div>`;
      } else {
        const cols = Object.keys(support[0]).slice(0, 8);
        html += `<div class="table-wrap"><table class="data">
          <thead><tr>${cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>
          <tbody>${support
            .map((r) => {
              const tds = cols
                .map((c) => {
                  const v = String(r[c] ?? "");
                  if (c.toLowerCase().includes("nct")) {
                    return `<td><a class="nct-link" data-nct="${escapeHtml(v)}">${escapeHtml(v)}</a></td>`;
                  }
                  return `<td>${escapeHtml(v.slice(0, 120))}</td>`;
                })
                .join("");
              return `<tr>${tds}</tr>`;
            })
            .join("")}</tbody></table></div>`;
      }
      body.innerHTML = html;
      body.querySelectorAll("a.nct-link").forEach((a) => {
        a.addEventListener("click", (ev) => {
          ev.preventDefault();
          state.cameFromResults = false;
          openStudy(a.dataset.nct).catch(console.error);
          activateTab("flow");
        });
      });
    } catch (e) {
      body.innerHTML = `<div class="empty">${escapeHtml(e.message)}</div>`;
    }
  }

  function activateTab(id) {
    document.querySelectorAll(".tab").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === id);
    });
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
    const panel = $(`panel-${id}`);
    if (panel) panel.classList.remove("hidden");
    document.querySelectorAll(".nav-list [data-jump]").forEach((el) => {
      el.classList.toggle("active", el.dataset.jump === id);
    });
  }

  function wireTabs() {
    document.querySelectorAll(".tab").forEach((btn) => {
      btn.addEventListener("click", () => activateTab(btn.dataset.tab));
    });
    document.querySelectorAll(".nav-list [data-jump]").forEach((a) => {
      a.addEventListener("click", (ev) => {
        ev.preventDefault();
        activateTab(a.dataset.jump);
      });
    });
  }

  function phasesMode() {
    return document.body?.dataset?.portalMode === "phases";
  }

  function fillPlainSelect(id, values, anyLabel) {
    const el = $(id);
    if (!el) return;
    el.innerHTML = "";
    const any = document.createElement("option");
    any.value = "";
    any.textContent = anyLabel;
    el.appendChild(any);
    (values || []).forEach((v) => {
      const opt = document.createElement("option");
      opt.value = v;
      opt.textContent = v;
      el.appendChild(opt);
    });
  }

  async function loadSearchOptions() {
    const data = await jget("/api/search/options");
    state.searchOptions = data;
    fillPlainSelect("fPhase", data.phases, "Any phase");
    fillPlainSelect("fType", data.study_types, "Any type");
    fillPlainSelect("fStatus", data.statuses, "All statuses");
    fillSelect("fEnroll", data.enrollment || []);
    if ($("searchHint")) {
      $("searchHint").textContent = `${Number(data.n_studies || 0).toLocaleString()} studies in this portal. Pick filters, then Search.`;
    }
  }

  function collectSearchParams(page) {
    return {
      keyword: ($("fKeyword") && $("fKeyword").value.trim()) || "",
      condition: ($("fCondition") && $("fCondition").value.trim()) || "",
      vaccine: ($("fVaccine") && $("fVaccine").value.trim()) || "",
      vo_id: ($("fVo") && $("fVo").value.trim()) || "",
      phase: ($("fPhase") && $("fPhase").value) || "",
      study_type: ($("fType") && $("fType").value) || "",
      enrollment: ($("fEnroll") && $("fEnroll").value) || "any",
      status: ($("fStatus") && $("fStatus").value) || "",
      has_vo: ($("fHasVo") && $("fHasVo").value) || "all",
      cohort: ($("fCohort") && $("fCohort").value) || "all",
      page: String(page || 1),
      page_size: "20",
    };
  }

  function clearSearchForm() {
    ["fKeyword", "fCondition", "fVaccine", "fVo"].forEach((id) => {
      if ($(id)) $(id).value = "";
    });
    ["fPhase", "fType", "fStatus"].forEach((id) => {
      if ($(id)) $(id).value = "";
    });
    if ($("fEnroll")) $("fEnroll").value = "any";
    if ($("fHasVo")) $("fHasVo").value = "all";
    if ($("fCohort")) $("fCohort").value = "all";
  }

  function renderResults(data) {
    const body = $("resultsBody");
    const summary = $("resultsSummary");
    const pager = $("resultsPager");
    if (!body) return;
    const n = Number(data.n || 0);
    if (summary) {
      summary.textContent = n
        ? `Found ${n.toLocaleString()} trial${n === 1 ? "" : "s"} matching your criteria.`
        : "No trials matched your criteria.";
    }
    const items = data.items || [];
    if (!items.length) {
      body.innerHTML = `<div class="empty">Try a broader keyword, condition, or phase.</div>`;
    } else {
      body.innerHTML = items
        .map((r) => {
          const bits = [];
          bits.push(`NCT ID: <code>${escapeHtml(r.nct_id)}</code>`);
          if (!phasesMode()) {
            if (cleanVal(r.specific_vaccine_name)) bits.push(`Vaccine: ${escapeHtml(cleanVal(r.specific_vaccine_name))}`);
            const vo = cleanVal(r.arch_vo);
            bits.push(vo.startsWith("VO_") ? `VO: ${escapeHtml(vo)}` : "VO: not grounded");
          }
          if (cleanVal(r.disease_conditions)) bits.push(`Condition: ${escapeHtml(cleanVal(r.disease_conditions))}`);
          const statusBits = [];
          if (cleanVal(r.overall_status)) statusBits.push(`Status: ${escapeHtml(cleanVal(r.overall_status))}`);
          if (cleanVal(r.phase)) statusBits.push(`Phase: ${escapeHtml(cleanVal(r.phase))}`);
          if (cleanVal(r.enrollment)) statusBits.push(`Enrollment: ${escapeHtml(cleanVal(r.enrollment))}`);
          if (cleanVal(r.study_type)) statusBits.push(`Type: ${escapeHtml(cleanVal(r.study_type))}`);
          return `<article class="result-card">
            <button class="result-title" type="button" data-nct="${escapeHtml(r.nct_id)}">${escapeHtml(r.study_name || r.nct_id)}</button>
            <div class="result-meta">${bits.join("<br>")}${statusBits.length ? `<br>${statusBits.join(" | ")}` : ""}</div>
          </article>`;
        })
        .join("");
      body.querySelectorAll(".result-title").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.cameFromResults = true;
          openStudy(btn.dataset.nct).catch(console.error);
          activateTab("flow");
        });
      });
    }
    if (pager) {
      const page = Number(data.page || 1);
      const pages = Number(data.pages || 1);
      pager.innerHTML = "";
      if (pages > 1) {
        const prev = document.createElement("button");
        prev.type = "button";
        prev.className = "btn-ghost";
        prev.textContent = "Previous";
        prev.disabled = page <= 1;
        prev.addEventListener("click", () => runSearch(page - 1).catch(console.error));
        const next = document.createElement("button");
        next.type = "button";
        next.className = "btn-ghost";
        next.textContent = "Next";
        next.disabled = page >= pages;
        next.addEventListener("click", () => runSearch(page + 1).catch(console.error));
        const lab = document.createElement("span");
        lab.className = "hint";
        lab.textContent = `Page ${page} of ${pages}`;
        pager.append(prev, lab, next);
      }
    }
  }

  async function runSearch(page, opts) {
    const params = opts && opts.params
      ? { ...opts.params, page: String(page || opts.params.page || 1), page_size: String(opts.params.page_size || 20) }
      : collectSearchParams(page || 1);
    state.searchQuery = params;
    state.searchPage = Number(params.page);
    restoreSearchForm(params);
    showView("results");
    if ((!opts || opts.record !== false) && !applyingHistory) writeHistory("push");
    if ($("resultsSummary")) $("resultsSummary").textContent = "Searching…";
    if ($("resultsBody")) $("resultsBody").innerHTML = `<div class="loading">Searching trials…</div>`;
    const qs = new URLSearchParams(params);
    const data = await jget(`/api/search?${qs.toString()}`);
    renderResults(data);
  }

  async function boot() {
    console.log("VaxCT-SEA portal boot");
    wireTabs();
    state.layout = await jget("/api/layout");
    buildButtons();
    await loadDesignOptions();
    await loadSearchOptions();
    showView("search");

    if (document.body?.dataset?.portalMode === "phases") {
      jget("/api/phases/overview")
        .then((ov) => {
          const el = $("phasesOverview");
          if (!el || !ov) return;
          el.textContent =
            `${Number(ov.n_studies || 0)} studies · drug ${Number(ov.n_drug || 0)} · AE ${Number(ov.n_ae || 0)} · ICF ${Number(ov.n_consent_icf || 0)}`;
        })
        .catch(() => {});
    }

    document.querySelectorAll('input[name="vo"]').forEach((el) => {
      el.addEventListener("change", () => loadCatalog().catch(console.error));
    });

    const openFromSearch = () => {
      const pasted = ($("nctPaste") && $("nctPaste").value.trim()) || "";
      const mode = ($("searchMode") && $("searchMode").value) || "nct";
      const nctHit = pasted.toUpperCase().match(/NCT\d+/);
      if (mode === "nct" || nctHit) {
        const id = nctHit ? nctHit[0] : pasted;
        if (!id) return;
        state.cameFromResults = false;
        openStudy(id).catch((e) => {
          console.error(e);
          if ($("catalogHint")) $("catalogHint").textContent = e.message;
        });
        return;
      }
      if ($("fKeyword")) $("fKeyword").value = pasted;
      runSearch(1).catch(console.error);
    };

    on("btnLoad", "click", openFromSearch);
    on("btnHome", "click", () => {
      showView("search");
      if (!applyingHistory) writeHistory("push");
    });
    on("btnSearch", "click", () => runSearch(1).catch(console.error));
    on("btnClearSearch", "click", clearSearchForm);
    on("btnBackSearch", "click", goBack);
    on("btnBackResults", "click", goBack);
    on("btnBackStudy", "click", goBack);
    on("filterForm", "keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        runSearch(1).catch(console.error);
      }
    });
    on("btnOpenSelect", "click", () => {
      state.cameFromResults = false;
      openStudy($("nctSelect").value).catch(console.error);
    });
    on("nctPaste", "keydown", (ev) => {
      if (ev.key === "Enter") openFromSearch();
    });
    on("nctSelect", "change", () => {
      state.cameFromResults = false;
      openStudy($("nctSelect").value).catch(console.error);
    });
    on("searchMode", "change", () => {
      if ($("nctPaste")) {
        $("nctPaste").placeholder = $("searchMode").value === "keyword" ? "influenza, malaria, vaccine name" : "NCT00000105";
      }
    });
    on("seaFigure", "click", (ev) => {
      const key = hitTest(ev.currentTarget, ev.clientX, ev.clientY);
      if (key) selectTable(key).catch(console.error);
    });

    document.querySelectorAll('input[name="qmode"]').forEach((el) => {
      el.addEventListener("change", () => {
        if (state.nct) loadQuery(state.nct).catch(console.error);
      });
    });
    on("btnDesign", "click", () => {
      loadDesign().catch(console.error);
    });
    on("btnFillDesign", "click", () => {
      if (state.meta) fillDesignFromStudy(state.meta);
    });

    await loadCatalog();

    window.addEventListener("popstate", () => {
      const route = history.state && history.state.portal === "osean" ? history.state : routeFromLocation();
      applyRoute(route).catch(console.error);
    });

    const initial = routeFromLocation();
    history.replaceState({ ...initial, portal: "osean", depth: 0 }, "", routeHref(initial));
    if (initial.view !== "search") await applyRoute(initial);
  }

  boot().catch((e) => {
    console.error(e);
    if ($("catalogHint")) $("catalogHint").textContent = "Boot error: " + e.message;
    if ($("tableWrap")) {
      $("tableWrap").innerHTML = `<div class="empty">Boot error: ${escapeHtml(e.message)}</div>`;
    }
  });
})();
