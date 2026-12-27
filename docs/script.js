// Shine Up website: screenshot tabs, the latest GitHub release and the feedback form.
(function () {
  // Bump when the screenshots change, so browsers fetch the new ones instead of a cached copy.
  const SHOTS_VERSION = "20261223b";
  // Never run inside someone else's frame (a hidden copy of the page could trick clicks).
  if (window.top !== window.self) {
    try { window.top.location.replace(window.self.location.href); } catch (_) { document.documentElement.hidden = true; }
    return;
  }
  const REPO = "Erdem-AI11/ShineUp";

  const t = {
    "cap.editor": "Slides on the left, the canvas in the middle, the Properties panel on the right. The insert bar sits right under the canvas.",
    "cap.create": "Start blank or with a tall 9:16 slide, import PowerPoint, Google Slides or PDF, or pick a ready-made template.",
    "cap.home": "Get started on the left, your recent presentations on the right — every action one shortcut away.",
    "cap.settings": "Theme, language, interface size and startup page, all in one place.",
    "fb.empty": "Pick a face or write a few words.",
    "fb.sending": "Sending…",
    "fb.done": "Thank you! Your feedback reached us.",
    "fb.error": "Could not send. Check your internet connection and try again.",
    "fb.busy": "You've sent a lot of feedback in a short time. Please try again in a few minutes.",
  };
  // The visitor's browser language, kept with each piece of feedback so we know who writes.
  const lang = (navigator.language || "en").slice(0, 10);

  const screen = document.getElementById("screen-img");
  const caption = document.getElementById("screen-caption");
  const tabs = [...document.querySelectorAll("[data-tab]")];
  // Load every screenshot up front, so switching is instant and never waits on the network.
  const shots = {};
  tabs.forEach((b) => { const img = new Image(); img.src = `img/${b.dataset.tab}-en.webp?v=${SHOTS_VERSION}`; shots[b.dataset.tab] = img; });
  let switching = 0;
  function selectTab(button) {
    const tab = button.dataset.tab;
    tabs.forEach((b) => {
      b.setAttribute("aria-selected", String(b === button));
      b.tabIndex = b === button ? 0 : -1;
    });
    if (screen.dataset.shot === tab) return;
    const ticket = ++switching;
    screen.classList.add("fading");
    setTimeout(() => {
      if (ticket !== switching) return;          // a later click won
      const show = () => { if (ticket === switching) screen.classList.remove("fading"); };
      screen.onload = show;
      screen.onerror = show;
      screen.dataset.shot = tab;
      screen.src = `img/${tab}-en.webp?v=${SHOTS_VERSION}`;
      caption.textContent = t["cap." + tab];
      if (screen.complete) show();               // already in the cache: no load event comes
      setTimeout(show, 1500);                    // never leave the picture hidden
    }, 160);
  }
  tabs.forEach((b, i) => {
    b.addEventListener("click", () => selectTab(b));
    b.addEventListener("keydown", (e) => {
      const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (!step) return;
      const next = tabs[(i + step + tabs.length) % tabs.length];
      next.focus();
      selectTab(next);
    });
  });

  // Clicks on the Download buttons, counted by Supabase (in-app updates never come through here).
  function showDownloads(total) {
    const box = document.getElementById("stat-downloads");
    const out = document.getElementById("stat-downloads-count");
    if (!box || !out || total < 1) return;   // a fresh counter at 0 stays hidden
    box.hidden = false;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const start = performance.now(), length = still ? 0 : 900;
    (function tick(now) {
      const t = length ? Math.min(1, (now - start) / length) : 1;
      out.textContent = Math.round(total * (1 - Math.pow(1 - t, 3))).toLocaleString("en-US");
      if (t < 1) requestAnimationFrame(tick);
    })(start);
  }


  // Release notes come straight from the GitHub releases, so a new release shows here by itself.
  function escapeHtml(text) {
    return text.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function inlineMarkdown(text) {
    return escapeHtml(text)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
  }
  // Each bullet keeps its bold title and first sentence, so the timeline stays short.
  function shortBullet(line) {
    const text = line.replace(/^\s*[-*]\s+/, "").trim();
    const titled = /^\*\*(.+?)\*\*\s*(.*)$/.exec(text);
    const rest = titled ? titled[2] : text;
    const first = (/^.*?[.!?](?=\s|$)/.exec(rest) || [rest])[0];
    return titled ? `<strong>${inlineMarkdown(titled[1])}</strong> ${inlineMarkdown(first)}` : inlineMarkdown(first);
  }
  function releaseSections(body) {
    const sections = [];
    let current = null;
    (body || "").split(/\r?\n/).forEach((line) => {
      const heading = /^#{2,3}\s+(.+)$/.exec(line);
      if (heading) { current = { title: heading[1].trim(), items: [] }; sections.push(current); return; }
      if (/^\s*[-*]\s+/.test(line)) {
        if (!current) { current = { title: "", items: [] }; sections.push(current); }
        current.items.push(shortBullet(line));
      }
    });
    return sections.filter((s) => s.items.length);
  }
  function showReleaseNotes(releases) {
    const list = document.getElementById("release-list");
    if (!list) return;
    const shown = releases.filter((r) => !r.draft).slice(0, 4);
    if (!shown.length) {
      list.innerHTML = '<li class="tl-empty">No releases yet.</li>';
      return;
    }
    list.innerHTML = shown.map((release, i) => {
      const version = label(release.tag_name);
      const date = new Date(release.published_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
      const limit = i ? 3 : 6;
      const sections = releaseSections(release.body).map((section) =>
        (section.title ? `<p class="tl-section">${inlineMarkdown(section.title)}</p>` : "") +
        `<ul>${section.items.slice(0, limit).map((item) => `<li>${item}</li>`).join("")}</ul>`).join("");
      return `<li>
            <div class="tl-head"><span class="pill${i ? " pill-muted" : ""}">${escapeHtml(version)}</span>` +
            `<span class="tl-ver">${escapeHtml(date)}</span>${i ? "" : '<span class="tl-latest">Latest</span>'}</div>
            ${sections || `<p class="tl-section"><a href="${escapeHtml(release.html_url)}">Read the notes on GitHub</a></p>`}
          </li>`;
    }).join("");
  }

  // The app ships as beta pre-releases, which /releases/latest skips, so list releases instead.
  function label(tag) {
    const m = /(alpha|beta|rc)\.?(\d+)/i.exec(tag);
    if (m) return m[1][0].toUpperCase() + m[1].slice(1).toLowerCase() + " " + m[2];
    const plain = tag.replace(/^v/, "");
    const later = /^([3-9]|[1-5]\d)000\.(\d+)\.(\d+)$/.exec(plain);   // 3000.1.0 reads 3.1
    if (later) return later[1] + "." + later[2] + (later[3] === "0" ? "" : "." + later[3]);
    const dated = /^(\d{4,})\.(\d+)\.0$/.exec(plain);   // 2312.1.0 reads 2312.1
    return dated ? dated[1] + "." + dated[2] : plain;
  }
  fetch(`https://api.github.com/repos/${REPO}/releases?per_page=100`, { headers: { Accept: "application/vnd.github+json" } })
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .then((releases) => {
      showReleaseNotes(releases);
      const release = releases.find((r) => !r.draft);
      if (!release) return;
      document.querySelectorAll("[data-version]").forEach((el) => { el.textContent = label(release.tag_name); });
      const asset = (release.assets || []).find((a) => /\.(exe|msi)$/i.test(a.name));
      if (asset) {
        document.querySelectorAll("[data-download]").forEach((a) => { a.href = asset.browser_download_url; });
        document.querySelectorAll("[data-asset-size]").forEach((el) => {
          el.textContent = `· ${asset.name} · ${(asset.size / 1048576).toFixed(0)} MB`;
        });
      } else {
        document.querySelectorAll("[data-download]").forEach((a) => { a.href = release.html_url; });
      }
    })
    .catch(() => {
      // Offline or rate-limited: the buttons keep linking to the releases page.
      const list = document.getElementById("release-list");
      if (list) list.innerHTML = '<li class="tl-empty">The release notes could not be loaded right now. See them on GitHub below.</li>';
    });

  // Feedback: the same Supabase table the app's Help > Send feedback writes to. The key is the
  // project's publishable key; row level security lets it add rows and nothing else.
  const FEEDBACK_URL = "https://fiykzrspqpibppsijkvk.supabase.co/rest/v1/feedback";
  const FEEDBACK_KEY = "sb_publishable_wIQdfLv8dTfVJxAgIZrRGw_QO9HQ2hA";
  const form = document.getElementById("feedback-form");
  const faces = [...form.querySelectorAll("[data-rating]")];
  const comment = document.getElementById("fb-comment");
  const count = document.getElementById("fb-count");
  const send = document.getElementById("fb-send");
  const status = document.getElementById("fb-status");
  let rating = null;
  let state = "";   // "", "sending", "done" or "error"

  function feedbackStatus() {
    const text = comment.value.trim();
    count.textContent = `${comment.value.length} / 2000`;
    send.disabled = state === "sending" || state === "done" || (rating === null && !text);
    status.dataset.kind = state;
    status.textContent = state === "sending" ? t["fb.sending"] : state === "done" ? t["fb.done"] :
      state === "error" ? t["fb.error"] : state === "busy" ? t["fb.busy"] : (rating === null && !text ? t["fb.empty"] : "");
  }
  faces.forEach((face) => face.addEventListener("click", () => {
    const value = Number(face.dataset.rating);
    rating = rating === value ? null : value;
    faces.forEach((f) => f.setAttribute("aria-pressed", String(Number(f.dataset.rating) === rating)));
    if (state !== "sending") state = "";
    feedbackStatus();
  }));
  comment.addEventListener("input", () => { if (state !== "sending") state = ""; feedbackStatus(); });
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = comment.value.trim().slice(0, 2000);
    if (state === "sending" || (rating === null && !text)) return;
    state = "sending";
    feedbackStatus();
    fetch(FEEDBACK_URL, {
      method: "POST",
      headers: { apikey: FEEDBACK_KEY, "Content-Type": "application/json", Prefer: "return=minimal" },
      body: JSON.stringify({ source: "website", rating, comment: text || null, language: lang }),
    })
      .then((r) => { if (!r.ok) throw new Error(r.status === 400 ? "busy" : String(r.status)); })
      .then(() => {
        state = "done";
        rating = null;
        comment.value = "";
        faces.forEach((f) => f.setAttribute("aria-pressed", "false"));
        feedbackStatus();
        setTimeout(() => { if (state === "done") { state = ""; feedbackStatus(); } }, 6000);
      })
      .catch((error) => { state = error.message === "busy" ? "busy" : "error"; feedbackStatus(); });
  });

  feedbackStatus();

  // Live visitors: each open page checks in with the server every 20 seconds. The server counts one
  // visitor per internet address seen in the last minute, so extra tabs or scripted connections from
  // one place cannot raise the number. It keeps only a hash of the address, for a few minutes.
  const online = document.getElementById("online");
  const onlineCount = document.getElementById("online-count");
  const onlineLabel = document.getElementById("online-label");
  function showOnline(count) {
    const n = Math.max(1, count);
    if (onlineCount.textContent !== String(n)) {
      onlineCount.textContent = String(n);
      online.classList.remove("bump");
      void online.offsetWidth;   // restart the little highlight
      online.classList.add("bump");
    }
    onlineLabel.textContent = "online now";
    online.title = n === 1 ? "You are the only one on this website right now" : `${n} people are on this website right now`;
    online.hidden = false;
    const stat = document.getElementById("stat-online");
    if (stat) {
      document.getElementById("stat-online-count").textContent = n.toLocaleString("en-US");
      stat.title = online.title;
      stat.hidden = false;
    }
  }
  const HEARTBEAT_URL = FEEDBACK_URL.replace("/rest/v1/feedback", "/rest/v1/rpc/site_heartbeat");
  let beating = false;
  function heartbeat() {
    if (beating || document.hidden) return;
    beating = true;
    fetch(HEARTBEAT_URL, {
      method: "POST",
      headers: { apikey: FEEDBACK_KEY, "Content-Type": "application/json" },
      body: "{}",
    })
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((count) => { if (Number.isFinite(count)) showOnline(count); })
      .catch(() => { /* Offline: keep the last number. */ })
      .finally(() => { beating = false; });
  }
  heartbeat();
  setInterval(heartbeat, 20000);

  const DOWNLOAD_URL = FEEDBACK_URL.replace("/rest/v1/feedback", "/rest/v1/rpc/site_download");
  const rpc = (url, body) => fetch(url, {
    method: "POST",
    headers: { apikey: FEEDBACK_KEY, "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
    keepalive: true,   // the click also starts the download, so the request must outlive the page
  }).then((r) => (r.ok ? r.json() : Promise.reject(r.status)));
  rpc(DOWNLOAD_URL + "_count")
    .then((n) => { if (Number.isFinite(n)) showDownloads(n); })
    .catch(() => { /* Offline: the counter stays hidden. */ });
  document.querySelectorAll("[data-download]").forEach((link) => link.addEventListener("click", () => {
    const version = (link.href.match(/ShineUp-Setup-([\w.+-]+?)-x64\.exe/) || [])[1] || null;
    rpc(DOWNLOAD_URL, { version })
      .then((n) => { if (Number.isFinite(n)) showDownloads(n); })
      .catch(() => { /* Counting is best effort; the download goes ahead regardless. */ });
  }));
  document.addEventListener("visibilitychange", heartbeat);
})();
