(() => {
  const THEME_STORAGE_KEY = "equity_desk_theme";
  const HISTORY_STORAGE_KEY = "equity_desk_history";
  const MAX_HISTORY_ITEMS = 8;

  let currentMode = "query";
  let trackedUrls = [];
  let lastCopyText = "";
  let clearConfirmTimer = null;
  let clearArmed = false;

  const elements = {
    apiPill: document.getElementById("api-pill"),
    apiPillText: document.getElementById("api-pill-text"),
    themeToggle: document.getElementById("theme-toggle"),
    themeSun: document.getElementById("theme-icon-sun"),
    themeMoon: document.getElementById("theme-icon-moon"),

    kpiIndexValue: document.getElementById("kpi-index-value"),
    kpiIndexMeta: document.getElementById("kpi-index-meta"),
    kpiChunksValue: document.getElementById("kpi-chunks-value"),
    kpiChunksMeta: document.getElementById("kpi-chunks-meta"),
    kpiUrlsValue: document.getElementById("kpi-urls-value"),
    kpiUrlsMeta: document.getElementById("kpi-urls-meta"),
    kpiRunValue: document.getElementById("kpi-run-value"),
    kpiRunMeta: document.getElementById("kpi-run-meta"),

    modeQuery: document.getElementById("mode-query"),
    modeRetrieve: document.getElementById("mode-retrieve"),
    modeDescription: document.getElementById("mode-description"),
    topkControl: document.getElementById("topk-control"),
    topkSelect: document.getElementById("topk-select"),
    groundingNote: document.getElementById("grounding-note"),

    form: document.getElementById("research-form"),
    questionInput: document.getElementById("question-input"),
    charCount: document.getElementById("char-count"),
    clearInputBtn: document.getElementById("clear-input"),
    submitBtn: document.getElementById("submit-btn"),
    submitSpinner: document.querySelector("#submit-btn .btn-spinner"),
    submitLabel: document.getElementById("submit-label"),

    outputRegion: document.getElementById("output-region"),
    outputBadge: document.getElementById("output-badge"),
    outputMeta: document.getElementById("output-meta"),
    copyOutputBtn: document.getElementById("copy-output"),
    answerBody: document.getElementById("answer-body"),
    chunksList: document.getElementById("chunks-list"),
    sourcesSection: document.getElementById("sources-section"),
    sourcesList: document.getElementById("sources-list"),

    historySection: document.getElementById("history-section"),
    historyList: document.getElementById("history-list"),
    clearHistoryBtn: document.getElementById("clear-history"),

    refreshStatusBtn: document.getElementById("refresh-status"),
    processBtn: document.getElementById("process-btn"),
    processSpinner: document.querySelector("#process-btn .btn-spinner"),
    processLabel: document.getElementById("process-label"),
    clearCacheBtn: document.getElementById("clear-cache-btn"),
    pipelineBanner: document.getElementById("pipeline-banner"),
    metricsList: document.getElementById("metrics-list"),
    feedCount: document.getElementById("feed-count"),
    feedFilter: document.getElementById("feed-filter"),
    feedList: document.getElementById("feed-list"),
  };

  function safeHttpUrl(value) {
    try {
      const parsed = new URL(String(value));
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch {
      return null;
    }
    return null;
  }

  function parseArticleMeta(rawUrl) {
    const fallback = { category: "Article", title: rawUrl, host: "" };
    try {
      const url = new URL(rawUrl);
      const segments = url.pathname.split("/").filter(Boolean);
      const lastSlug = segments[segments.length - 1] || url.hostname;
      const cleanedSlug = lastSlug
        .replace(/\.html?$/i, "")
        .replace(/-\d{5,}$/, "")
        .replace(/[-_]+/g, " ")
        .trim();
      const title = cleanedSlug
        ? cleanedSlug.charAt(0).toUpperCase() + cleanedSlug.slice(1)
        : url.hostname;
      const categorySlug = segments.length >= 3 ? segments[2] : segments[0] || "news";
      const category = categorySlug.replace(/[-_]+/g, " ");
      return {
        category,
        title,
        host: url.hostname.replace(/^www\./, ""),
      };
    } catch {
      return fallback;
    }
  }

  function formatBytes(bytes) {
    if (!bytes) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    let index = 0;
    let value = bytes;
    while (value >= 1024 && index < units.length - 1) {
      value /= 1024;
      index += 1;
    }
    return `${value.toFixed(index === 0 ? 0 : 2)} ${units[index]}`;
  }

  function formatDuration(seconds) {
    if (typeof seconds !== "number" || Number.isNaN(seconds)) return "—";
    if (seconds < 60) return `${seconds.toFixed(1)}s`;
    const mins = Math.floor(seconds / 60);
    const secs = Math.round(seconds % 60);
    return `${mins}m ${secs}s`;
  }

  function formatTimestamp(isoString) {
    if (!isoString) return "—";
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return isoString;
    return date.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  async function requestJson(url, options = {}) {
    const response = await fetch(url, options);
    let payload = {};
    try {
      payload = await response.json();
    } catch {
      payload = {};
    }
    if (!response.ok) {
      throw new Error(payload.detail || `Request failed (${response.status})`);
    }
    return payload;
  }

  /* Theme */
  function applyTheme(theme) {
    const resolved = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", resolved);
    const metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme) {
      metaTheme.setAttribute("content", resolved === "light" ? "#f3f5f8" : "#090e17");
    }
    elements.themeSun.classList.toggle("hidden", resolved === "dark");
    elements.themeMoon.classList.toggle("hidden", resolved === "light");
    try {
      localStorage.setItem(THEME_STORAGE_KEY, resolved);
    } catch {
      // Ignore storage errors in restricted contexts.
    }
  }

  function initTheme() {
    let saved = "dark";
    try {
      saved = localStorage.getItem(THEME_STORAGE_KEY) || "dark";
    } catch {
      saved = "dark";
    }
    applyTheme(saved);
    elements.themeToggle.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme");
      applyTheme(current === "light" ? "dark" : "light");
    });
  }

  /* Mode Switching */
  function setMode(mode) {
    currentMode = mode === "retrieve" ? "retrieve" : "query";
    const isRetrieve = currentMode === "retrieve";

    elements.modeQuery.classList.toggle("active", !isRetrieve);
    elements.modeQuery.setAttribute("aria-selected", String(!isRetrieve));
    elements.modeRetrieve.classList.toggle("active", isRetrieve);
    elements.modeRetrieve.setAttribute("aria-selected", String(isRetrieve));

    elements.topkControl.classList.toggle("hidden", !isRetrieve);
    elements.groundingNote.classList.toggle("hidden", isRetrieve);

    if (isRetrieve) {
      elements.modeDescription.textContent =
        "Query the FAISS vector store directly via retriver.py to inspect top-k matching document chunks and similarity scores.";
      elements.questionInput.placeholder =
        "Search vector index for keywords or topics (e.g. bank stocks, RBI inflation, IPO)...";
      elements.submitLabel.textContent = "Search Chunks";
    } else {
      elements.modeDescription.textContent =
        "Synthesize executive answers from processed financial news articles via FastAPI and Groq LLM, complete with article citations.";
      elements.questionInput.placeholder =
        "Ask about market movers, earnings, RBI policy, sector trends, or stock calls...";
      elements.submitLabel.textContent = "Generate Brief";
    }
  }

  /* Safe Markdown Renderer */
  function appendInlineMarkdown(container, text) {
    const tokenPattern =
      /(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*]+\*|_[^_]+_|\[[^\]]+\]\(https?:\/\/[^)]+\))/g;
    let cursor = 0;

    for (const match of text.matchAll(tokenPattern)) {
      if (match.index > cursor) {
        container.append(document.createTextNode(text.slice(cursor, match.index)));
      }
      const token = match[0];
      if (token.startsWith("**") || token.startsWith("__")) {
        const strong = document.createElement("strong");
        strong.textContent = token.slice(2, -2);
        container.append(strong);
      } else if (token.startsWith("`")) {
        const code = document.createElement("code");
        code.textContent = token.slice(1, -1);
        container.append(code);
      } else if (token.startsWith("[")) {
        const linkMatch = token.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);
        const href = linkMatch ? safeHttpUrl(linkMatch[2]) : null;
        if (linkMatch && href) {
          const anchor = document.createElement("a");
          anchor.href = href;
          anchor.textContent = linkMatch[1];
          anchor.target = "_blank";
          anchor.rel = "noopener noreferrer";
          container.append(anchor);
        } else {
          container.append(document.createTextNode(token));
        }
      } else {
        const em = document.createElement("em");
        em.textContent = token.slice(1, -1);
        container.append(em);
      }
      cursor = match.index + token.length;
    }

    if (cursor < text.length) {
      container.append(document.createTextNode(text.slice(cursor)));
    }
  }

  function renderMarkdown(container, markdown) {
    container.replaceChildren();
    const lines = String(markdown || "").replace(/\r/g, "").split("\n");
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) {
        i += 1;
        continue;
      }

      const heading = line.match(/^(#{1,4})\s+(.+)$/);
      if (heading) {
        const level = Math.min(heading[1].length + 1, 4);
        const h = document.createElement(`h${level}`);
        appendInlineMarkdown(h, heading[2]);
        container.append(h);
        i += 1;
        continue;
      }

      if (line.startsWith("```")) {
        const codeLines = [];
        i += 1;
        while (i < lines.length && !lines[i].startsWith("```")) {
          codeLines.push(lines[i]);
          i += 1;
        }
        const pre = document.createElement("pre");
        const code = document.createElement("code");
        code.textContent = codeLines.join("\n");
        pre.append(code);
        container.append(pre);
        i += 1;
        continue;
      }

      if (/^\s*[-*+]\s+/.test(line)) {
        const ul = document.createElement("ul");
        while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
          const li = document.createElement("li");
          appendInlineMarkdown(li, lines[i].replace(/^\s*[-*+]\s+/, ""));
          ul.append(li);
          i += 1;
        }
        container.append(ul);
        continue;
      }

      if (/^\s*\d+[.)]\s+/.test(line)) {
        const ol = document.createElement("ol");
        while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
          const li = document.createElement("li");
          appendInlineMarkdown(li, lines[i].replace(/^\s*\d+[.)]\s+/, ""));
          ol.append(li);
          i += 1;
        }
        container.append(ol);
        continue;
      }

      if (line.startsWith(">")) {
        const quote = document.createElement("blockquote");
        appendInlineMarkdown(quote, line.replace(/^>\s?/, ""));
        container.append(quote);
        i += 1;
        continue;
      }

      if (
        line.includes("|") &&
        i + 1 < lines.length &&
        /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$/.test(lines[i + 1])
      ) {
        const wrapper = document.createElement("div");
        wrapper.className = "table-scroll";
        const table = document.createElement("table");
        const thead = document.createElement("thead");
        const headerRow = document.createElement("tr");
        const headers = line.split("|").map((c) => c.trim()).filter(Boolean);
        headers.forEach((cell) => {
          const th = document.createElement("th");
          appendInlineMarkdown(th, cell);
          headerRow.append(th);
        });
        thead.append(headerRow);
        table.append(thead);

        const tbody = document.createElement("tbody");
        i += 2;
        while (i < lines.length && lines[i].includes("|")) {
          const tr = document.createElement("tr");
          const cells = lines[i].split("|").map((c) => c.trim()).filter(Boolean);
          cells.forEach((cell) => {
            const td = document.createElement("td");
            appendInlineMarkdown(td, cell);
            tr.append(td);
          });
          tbody.append(tr);
          i += 1;
        }
        table.append(tbody);
        wrapper.append(table);
        container.append(wrapper);
        continue;
      }

      const paragraph = document.createElement("p");
      const pLines = [];
      while (
        i < lines.length &&
        lines[i].trim() &&
        !/^(#{1,4})\s+/.test(lines[i]) &&
        !/^\s*[-*+]\s+/.test(lines[i]) &&
        !/^\s*\d+[.)]\s+/.test(lines[i]) &&
        !lines[i].startsWith(">") &&
        !lines[i].startsWith("```")
      ) {
        pLines.push(lines[i].trim());
        i += 1;
      }
      appendInlineMarkdown(paragraph, pLines.join(" "));
      container.append(paragraph);
    }
  }

  /* Output Rendering */
  function showOutputLoading(message) {
    elements.outputRegion.classList.remove("hidden");
    elements.outputBadge.className = "badge badge-info";
    elements.outputBadge.textContent =
      currentMode === "retrieve" ? "Vector Lookup" : "Synthesizing";
    elements.outputMeta.textContent = "";
    elements.copyOutputBtn.classList.add("hidden");
    elements.answerBody.className = "answer-body loading";
    elements.answerBody.textContent = message;
    elements.chunksList.replaceChildren();
    elements.sourcesSection.classList.add("hidden");
    elements.sourcesList.replaceChildren();
    lastCopyText = "";
  }

  function showOutputError(message) {
    elements.outputRegion.classList.remove("hidden");
    elements.outputBadge.className = "badge badge-error";
    elements.outputBadge.textContent = "Error";
    elements.outputMeta.textContent = "";
    elements.copyOutputBtn.classList.add("hidden");
    elements.answerBody.className = "answer-body error";
    elements.answerBody.textContent = message;
    elements.chunksList.replaceChildren();
    elements.sourcesSection.classList.add("hidden");
    elements.sourcesList.replaceChildren();
    lastCopyText = "";
  }

  function renderSources(sources) {
    elements.sourcesList.replaceChildren();
    const valid = (sources || []).filter((s) => safeHttpUrl(s));
    if (!valid.length) {
      elements.sourcesSection.classList.add("hidden");
      return;
    }

    elements.sourcesSection.classList.remove("hidden");
    valid.forEach((rawUrl) => {
      const href = safeHttpUrl(rawUrl);
      const meta = parseArticleMeta(href);

      const link = document.createElement("a");
      link.className = "source-item";
      link.href = href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";

      const textBox = document.createElement("div");
      const title = document.createElement("span");
      title.className = "source-title";
      title.textContent = meta.title;

      const urlSub = document.createElement("span");
      urlSub.className = "source-url";
      urlSub.textContent = `${meta.host} · ${href}`;

      textBox.append(title, urlSub);

      const arrow = document.createElement("span");
      arrow.className = "source-ext";
      arrow.textContent = "↗";
      arrow.setAttribute("aria-hidden", "true");

      link.append(textBox, arrow);
      elements.sourcesList.append(link);
    });
  }

  function renderQueryResult(data, elapsedSec) {
    elements.outputRegion.classList.remove("hidden");
    elements.chunksList.replaceChildren();
    elements.answerBody.className = "answer-body";

    if (data.allowed) {
      elements.outputBadge.className = "badge badge-accent";
      elements.outputBadge.textContent = "Research Brief";
      renderMarkdown(elements.answerBody, data.answer || "No answer returned.");
      lastCopyText = data.answer || "";
      elements.copyOutputBtn.classList.toggle("hidden", !lastCopyText);
    } else {
      elements.outputBadge.className = "badge badge-warn";
      elements.outputBadge.textContent = "Guardrail Notice";
      elements.answerBody.textContent = data.answer;
      lastCopyText = "";
      elements.copyOutputBtn.classList.add("hidden");
    }

    elements.outputMeta.textContent = elapsedSec ? `${elapsedSec.toFixed(1)}s` : "";
    renderSources(data.sources || []);
  }

  function renderRetrieveResult(data, elapsedSec) {
    elements.outputRegion.classList.remove("hidden");
    elements.answerBody.className = "answer-body";
    elements.answerBody.replaceChildren();
    elements.sourcesSection.classList.add("hidden");
    elements.sourcesList.replaceChildren();
    elements.chunksList.replaceChildren();

    elements.outputBadge.className = "badge badge-info";
    elements.outputBadge.textContent = `${data.count} Vector Match${data.count === 1 ? "" : "es"}`;
    elements.outputMeta.textContent = elapsedSec ? `${elapsedSec.toFixed(2)}s` : "";

    if (!data.results || !data.results.length) {
      elements.answerBody.textContent = "No matching passages found in the vector store.";
      elements.copyOutputBtn.classList.add("hidden");
      return;
    }

    lastCopyText = data.results
      .map((item, i) => `[${i + 1}] ${item.source}\n${item.content}`)
      .join("\n\n---\n\n");
    elements.copyOutputBtn.classList.remove("hidden");

    data.results.forEach((item, index) => {
      const card = document.createElement("article");
      card.className = "chunk-card";

      const top = document.createElement("div");
      top.className = "chunk-top";

      const rank = document.createElement("span");
      rank.className = "chunk-rank";
      rank.textContent = `MATCH #${index + 1}`;
      top.append(rank);

      if (typeof item.score === "number") {
        const scoreBadge = document.createElement("span");
        scoreBadge.className = "chunk-score";
        scoreBadge.textContent = `L2 distance: ${item.score.toFixed(4)}`;
        top.append(scoreBadge);
      }

      const content = document.createElement("p");
      content.className = "chunk-content";
      content.textContent = item.content;

      card.append(top, content);

      const safeSource = safeHttpUrl(item.source);
      if (safeSource) {
        const meta = parseArticleMeta(safeSource);
        const link = document.createElement("a");
        link.className = "chunk-source";
        link.href = safeSource;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = `${meta.title} ↗`;
        card.append(link);
      }

      elements.chunksList.append(card);
    });
  }

  /* Session History */
  function loadHistory() {
    try {
      const raw = sessionStorage.getItem(HISTORY_STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  function saveHistory(items) {
    try {
      sessionStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(items));
    } catch {
      // Ignore storage failures.
    }
  }

  function renderHistory() {
    const items = loadHistory();
    elements.historyList.replaceChildren();
    if (!items.length) {
      elements.historySection.classList.add("hidden");
      return;
    }

    elements.historySection.classList.remove("hidden");
    items.forEach((entry) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "history-item";
      btn.title = entry.text;
      const prefix = entry.mode === "retrieve" ? "Vector" : "Brief";
      btn.textContent = `${prefix}: ${entry.text}`;
      btn.addEventListener("click", () => {
        setMode(entry.mode);
        elements.questionInput.value = entry.text;
        updateCharCount();
        if (entry.mode === "retrieve") {
          renderRetrieveResult(entry.payload, entry.elapsedSec);
        } else {
          renderQueryResult(entry.payload, entry.elapsedSec);
        }
      });
      elements.historyList.append(btn);
    });
  }

  function recordHistory(mode, text, payload, elapsedSec) {
    const existing = loadHistory().filter(
      (item) => !(item.mode === mode && item.text === text)
    );
    existing.unshift({ mode, text, payload, elapsedSec });
    saveHistory(existing.slice(0, MAX_HISTORY_ITEMS));
    renderHistory();
  }

  /* Pipeline & Telemetry */
  function showPipelineBanner(message, kind = "") {
    elements.pipelineBanner.textContent = message;
    elements.pipelineBanner.className = `pipeline-banner ${kind}`.trim();
  }

  function renderMetrics(lastRun) {
    elements.metricsList.replaceChildren();
    if (!lastRun) {
      const empty = document.createElement("p");
      empty.className = "muted-empty";
      empty.textContent = "No pipeline runs recorded yet.";
      elements.metricsList.append(empty);
      return;
    }

    const rows = [
      ["Status", String(lastRun.status || "unknown").toUpperCase()],
      ["Documents Loaded", lastRun.document_count != null && lastRun.url_count != null
        ? `${lastRun.document_count} / ${lastRun.url_count}`
        : "—"],
      ["Text Chunks", lastRun.chunk_count != null ? String(lastRun.chunk_count) : "—"],
      ["Scraping", formatDuration(lastRun.scraping_seconds)],
      ["Article Fetch", formatDuration(lastRun.document_load_seconds)],
      ["Embedding & FAISS", formatDuration(lastRun.embedding_seconds)],
      ["Total Elapsed", formatDuration(lastRun.total_seconds)],
    ];

    if (lastRun.error_type) {
      rows.push(["Failure Reason", lastRun.error_type]);
    }

    rows.forEach(([label, val]) => {
      const row = document.createElement("div");
      row.className = "metric-row";

      const nameEl = document.createElement("span");
      nameEl.className = "metric-name";
      nameEl.textContent = label;

      const valEl = document.createElement("span");
      valEl.className = "metric-val";
      valEl.textContent = val;

      row.append(nameEl, valEl);
      elements.metricsList.append(row);
    });
  }

  function renderFeed(filterText = "") {
    const query = filterText.trim().toLowerCase();
    const filtered = query
      ? trackedUrls.filter((url) => url.toLowerCase().includes(query))
      : trackedUrls;

    elements.feedCount.textContent = String(filtered.length);
    elements.feedList.replaceChildren();

    if (!filtered.length) {
      const msg = document.createElement("p");
      msg.className = "muted-empty";
      msg.textContent = trackedUrls.length
        ? "No articles match that filter."
        : "No URLs queued in daily_news_links.txt.";
      elements.feedList.append(msg);
      return;
    }

    filtered.forEach((rawUrl) => {
      const href = safeHttpUrl(rawUrl);
      if (!href) return;
      const meta = parseArticleMeta(href);

      const item = document.createElement("a");
      item.className = "feed-item";
      item.href = href;
      item.target = "_blank";
      item.rel = "noopener noreferrer";

      const cat = document.createElement("span");
      cat.className = "feed-category";
      cat.textContent = meta.category;

      const headline = document.createElement("span");
      headline.className = "feed-headline";
      headline.textContent = meta.title;

      item.append(cat, headline);
      elements.feedList.append(item);
    });
  }

  async function refreshStatus() {
    try {
      const [health, status] = await Promise.all([
        requestJson("/api/health"),
        requestJson("/api/status"),
      ]);

      const apiOk = health.status === "ok";
      elements.apiPill.className = status.vector_store_ready
        ? "status-pill"
        : "status-pill warn";
      elements.apiPillText.textContent = !apiOk
        ? "API Issue"
        : status.vector_store_ready
          ? "Index Ready"
          : "Index Empty";

      elements.kpiIndexValue.textContent = status.vector_store_ready ? "Ready" : "Empty";
      elements.kpiIndexValue.className = `kpi-value ${
        status.vector_store_ready ? "ready" : "empty"
      }`;
      elements.kpiIndexMeta.textContent = status.vector_store_ready
        ? `${formatBytes(status.cache_size_bytes)} · ${formatTimestamp(status.cache_updated_at)}`
        : "Run URL processing to build cache";

      const run = status.last_run;
      const indexedRun = status.vector_store_ready
        ? (status.last_successful_run || run)
        : run;
      elements.kpiChunksValue.textContent =
        indexedRun && indexedRun.chunk_count != null
          ? String(indexedRun.chunk_count)
          : "—";
      elements.kpiChunksMeta.textContent =
        indexedRun && indexedRun.document_count != null
          ? `${indexedRun.document_count} parsed articles`
          : "No embedding metrics yet";

      elements.kpiUrlsValue.textContent = String(status.available_url_count || 0);
      elements.kpiUrlsMeta.textContent = "Latest Moneycontrol feed";

      if (run) {
        elements.kpiRunValue.textContent =
          run.status === "success" ? formatDuration(run.total_seconds) : "Failed";
        elements.kpiRunMeta.textContent = formatTimestamp(run.timestamp);
      } else {
        elements.kpiRunValue.textContent = "—";
        elements.kpiRunMeta.textContent = "No runs recorded";
      }

      renderMetrics(run);
      trackedUrls = status.recent_urls || [];
      renderFeed(elements.feedFilter.value);
    } catch (error) {
      elements.apiPill.className = "status-pill offline";
      elements.apiPillText.textContent = "API Offline";
      showPipelineBanner(error.message, "error");
    }
  }

  function updateCharCount() {
    const length = elements.questionInput.value.length;
    elements.charCount.textContent = `${length} char${length === 1 ? "" : "s"}`;
  }

  async function handleResearchSubmit(event) {
    if (event) event.preventDefault();
    const text = elements.questionInput.value.trim();
    if (!text) {
      showOutputError("Enter a question or search phrase first.");
      elements.questionInput.focus();
      return;
    }

    elements.submitBtn.disabled = true;
    elements.submitSpinner.classList.remove("hidden");
    const started = performance.now();

    if (currentMode === "retrieve") {
      showOutputLoading("Searching FAISS vector store for matching passages...");
      try {
        const k = Number(elements.topkSelect.value) || 4;
        const data = await requestJson("/api/retrieve", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: text, k }),
        });
        const elapsed = (performance.now() - started) / 1000;
        renderRetrieveResult(data, elapsed);
        recordHistory("retrieve", text, data, elapsed);
      } catch (error) {
        showOutputError(error.message);
      } finally {
        elements.submitBtn.disabled = false;
        elements.submitSpinner.classList.add("hidden");
      }
      return;
    }

    showOutputLoading("Reading indexed articles and generating equity research brief...");
    try {
      const data = await requestJson("/api/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text }),
      });
      const elapsed = (performance.now() - started) / 1000;
      renderQueryResult(data, elapsed);
      recordHistory("query", text, data, elapsed);
    } catch (error) {
      showOutputError(error.message);
    } finally {
      elements.submitBtn.disabled = false;
      elements.submitSpinner.classList.add("hidden");
    }
  }

  async function handleProcessUrls() {
    elements.processBtn.disabled = true;
    elements.processSpinner.classList.remove("hidden");
    const startedAt = Date.now();
    const timer = setInterval(() => {
      const elapsed = Math.floor((Date.now() - startedAt) / 1000);
      elements.processLabel.textContent = `Indexing URLs (${elapsed}s)...`;
    }, 1000);

    elements.processLabel.textContent = "Indexing URLs (0s)...";
    showPipelineBanner(
      "Scraping latest articles, generating FastEmbed vectors, and rebuilding FAISS index. This may take a few minutes."
    );

    try {
      const result = await requestJson("/api/process", { method: "POST" });
      showPipelineBanner(
        `Pipeline complete: ${result.url_count} URLs queued, ${result.failed_url_count} skipped.`,
        "success"
      );
      await refreshStatus();
    } catch (error) {
      showPipelineBanner(error.message, "error");
      await refreshStatus();
    } finally {
      clearInterval(timer);
      elements.processBtn.disabled = false;
      elements.processSpinner.classList.add("hidden");
      elements.processLabel.textContent = "Process Latest URLs";
    }
  }

  function resetClearConfirm() {
    clearArmed = false;
    clearTimeout(clearConfirmTimer);
    elements.clearCacheBtn.classList.remove("confirming");
    elements.clearCacheBtn.textContent = "Clear Vector Cache";
  }

  async function handleClearCache() {
    if (!clearArmed) {
      clearArmed = true;
      elements.clearCacheBtn.classList.add("confirming");
      elements.clearCacheBtn.textContent = "Click Again to Confirm Clear";
      clearConfirmTimer = setTimeout(resetClearConfirm, 4000);
      return;
    }

    resetClearConfirm();
    elements.clearCacheBtn.disabled = true;
    try {
      await requestJson("/api/cache", { method: "DELETE" });
      showPipelineBanner("Vector store cache cleared.", "success");
      await refreshStatus();
    } catch (error) {
      showPipelineBanner(error.message, "error");
    } finally {
      elements.clearCacheBtn.disabled = false;
    }
  }

  function bindEvents() {
    elements.modeQuery.addEventListener("click", () => setMode("query"));
    elements.modeRetrieve.addEventListener("click", () => setMode("retrieve"));

    document.querySelectorAll(".chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        elements.questionInput.value = chip.dataset.prompt || "";
        updateCharCount();
        elements.questionInput.focus();
      });
    });

    elements.questionInput.addEventListener("input", updateCharCount);
    elements.questionInput.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        handleResearchSubmit();
      }
    });

    elements.clearInputBtn.addEventListener("click", () => {
      elements.questionInput.value = "";
      updateCharCount();
      elements.questionInput.focus();
    });

    elements.form.addEventListener("submit", handleResearchSubmit);

    elements.copyOutputBtn.addEventListener("click", async () => {
      if (!lastCopyText || !navigator.clipboard) return;
      try {
        await navigator.clipboard.writeText(lastCopyText);
        const span = elements.copyOutputBtn.querySelector("span");
        if (span) {
          span.textContent = "Copied";
          setTimeout(() => {
            span.textContent = "Copy";
          }, 1600);
        }
      } catch {
        // Ignore clipboard errors.
      }
    });

    elements.clearHistoryBtn.addEventListener("click", () => {
      saveHistory([]);
      renderHistory();
    });

    elements.refreshStatusBtn.addEventListener("click", refreshStatus);
    elements.processBtn.addEventListener("click", handleProcessUrls);
    elements.clearCacheBtn.addEventListener("click", handleClearCache);
    elements.feedFilter.addEventListener("input", (event) => {
      renderFeed(event.target.value);
    });
  }

  initTheme();
  setMode("query");
  updateCharCount();
  bindEvents();
  renderHistory();
  refreshStatus();
})();
