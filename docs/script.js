// Shine Up website: language switch, screenshot tabs and the latest GitHub release.
(function () {
  const REPO = "Erdem-AI11/ShineUp";

  const en = {
    "nav.features": "Features",
    "nav.screens": "Screens",
    "nav.releases": "Release notes",
    "nav.feedback": "Feedback",
    "nav.download": "Download",
    "hero.eyebrow": "Presentation app for Windows",
    "hero.title": "Build your slides.<br><em>Shine on stage.</em>",
    "hero.lead": "Shine Up brings slide design, templates, charts and live presenting together in one calm app. Open PowerPoint files, edit them, and present on a second screen.",
    "hero.cta": "Download for Windows",
    "hero.secondary": "See the screens",
    "hero.fine": "Free · Windows 10 and 11 · Updates itself from inside the app",
    "alt.editor": "The Shine Up slide editor",
    "alt.screen": "Shine Up screenshot",
    "features.kicker": "Features",
    "features.title": "Everything you need, without the clutter.",
    "f1.t": "Live presenting on any screen",
    "f1.d": "Pick the audience screen and preview the next slide. Screens plugged in later, mirrored and wireless displays are recognised.",
    "f2.t": "Charts",
    "f2.d": "Column, bar, line, pie and donut charts, filled in seconds with the built-in data editor.",
    "f3.t": "PowerPoint and Google Slides",
    "f3.d": "Import .pptx and Google Slides files, and export back to PowerPoint when you are done — charts included.",
    "f4.t": "Themes and templates",
    "f4.d": "8 presentation themes and ready-made templates: business pitch, lesson, quiz night, report, event and portfolio.",
    "f5.t": "Smart alignment",
    "f5.d": "Guides, a position readout, Shift to lock an axis and arrow keys for precise nudging.",
    "f6.t": "Media and slide music",
    "f6.d": "Drag pictures and videos onto a slide, and give each slide its own music.",
    "f7.t": "Touchpad gestures",
    "f7.d": "Pinch to zoom and two-finger pan; swipe to change slides while presenting.",
    "f8.t": "8 languages, dark and light",
    "f8.d": "Turkish, English, German, French, Spanish, Italian, Portuguese and Dutch.",
    "screens.kicker": "Screens",
    "screens.title": "A look inside.",
    "tab.editor": "Editor",
    "tab.create": "Templates",
    "tab.home": "Home",
    "tab.settings": "Settings",
    "cap.editor": "Slides on the left, the canvas in the middle, the Properties panel on the right. The insert bar sits right under the canvas.",
    "cap.create": "Start blank, import a PowerPoint, or pick a ready-made template.",
    "cap.home": "Create, open, import or search — every start is one shortcut away.",
    "cap.settings": "Theme, language, interface size and startup page, all in one place.",
    "rel.kicker": "Release notes",
    "rel.title": "What's new?",
    "b1.1": "Presentation tabs now carry the presentation's name and are easier to tell apart.",
    "b1.2": "Shapes come in grey by default.",
    "b1.3": "A new update window: the version, what changed, and one-click updating.",
    "a5.1": "Redesigned logo menu and title bar actions.",
    "a4.1": "Charts with a data editor; native PowerPoint chart export and import.",
    "a4.2": "Presentation themes, templates and layouts; Ctrl+Shift+O imports PowerPoint / Google Slides.",
    "a4.3": "Smart alignment: guides, position readout, Shift axis lock, Alt to move without snapping.",
    "a4.4": "Live Control: audience screen picker, hot-plugged screens, real Windows screen names.",
    "a4.5": "A single running copy and a redesigned settings page.",
    "earlier": "Earlier",
    "e.1": "Properties / Layers panel on the right, numbered slide list on the left, labelled insert bar.",
    "e.2": "Touchpad support: pinch zoom, two-finger pan and swipe paging.",
    "rel.all": "All releases on GitHub →",
    "dl.title": "Give Shine Up a try.",
    "dl.lead": "Download the installer, run it, and build your first presentation from a template in minutes.",
    "dl.fine": "Latest version:",
    "hero.note": "Seeing a Windows warning while installing? →",
    "note.t": "Seeing \"Windows protected your PC\"?",
    "note.d": "Shine Up is not digitally signed yet, so Windows may show this warning for new apps. To continue installing, click <b>More info</b>, then <b>Run anyway</b>. The installer is downloaded straight from Shine Up's GitHub releases.",
    "title": "Shine Up — Make your presentations shine",
    "fb.kicker": "Feedback",
    "fb.title": "Rate us and help us improve with a comment",
    "fb.lead": "How do you find Shine Up? Pick a face and tell us what's on your mind in a few words. We read every piece of feedback.",
    "fb.rate": "Your rating",
    "fb.label": "Your comment",
    "fb.r1": "Very bad",
    "fb.r2": "Bad",
    "fb.r3": "Okay",
    "fb.r4": "Good",
    "fb.r5": "Great",
    "fb.placeholder": "What did you like? What should we improve?",
    "fb.send": "Send",
    "fb.empty": "Pick a face or write a few words.",
    "fb.sending": "Sending…",
    "fb.done": "Thank you! Your feedback reached us.",
    "fb.error": "Could not send. Check your internet connection and try again.",
  };

  const tr = {};
  document.querySelectorAll("[data-i18n]").forEach((el) => { tr[el.dataset.i18n] = el.innerHTML; });
  document.querySelectorAll("[data-i18n-alt]").forEach((el) => { tr[el.dataset.i18nAlt] = el.alt; });
  tr["title"] = document.title;
  tr["cap.editor"] = document.getElementById("screen-caption").innerHTML;
  tr["cap.create"] = "Boş başla, bir PowerPoint dosyası içe aktar ya da hazır bir şablon seç.";
  tr["cap.home"] = "Oluştur, aç, içe aktar ya da ara — her başlangıç bir kısayol uzağında.";
  tr["cap.settings"] = "Tema, dil, arayüz boyutu ve açılış sayfası tek yerde.";
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => { tr[el.dataset.i18nPlaceholder] = el.placeholder; });
  tr["fb.empty"] = "Bir yüz seç ya da birkaç kelime yaz.";
  tr["fb.sending"] = "Gönderiliyor…";
  tr["fb.done"] = "Teşekkürler! Geri bildirimin bize ulaştı.";
  tr["fb.error"] = "Gönderilemedi. İnternet bağlantını kontrol edip tekrar dene.";
  const strings = { tr, en };

  let lang = localStorage.getItem("shineup-lang") ||
    ((navigator.language || "tr").toLowerCase().startsWith("tr") ? "tr" : "en");
  let tab = "editor";

  function setLang(next) {
    lang = next;
    localStorage.setItem("shineup-lang", lang);
    const t = strings[lang];
    document.documentElement.lang = lang;
    document.title = t.title;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.id === "screen-caption" ? "cap." + tab : el.dataset.i18n;
      if (t[key]) el.innerHTML = t[key];
    });
    document.querySelectorAll("[data-i18n-alt]").forEach((el) => { el.alt = t[el.dataset.i18nAlt]; });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t[el.dataset.i18nPlaceholder]; });
    document.querySelectorAll("[data-i18n-label]").forEach((el) => { el.setAttribute("aria-label", t[el.dataset.i18nLabel]); });
    if (feedbackStatus) feedbackStatus();
    document.querySelectorAll("[data-shot]").forEach((img) => { img.src = `img/${img.dataset.shot}-${lang}.webp`; });
    document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  }

  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.lang)));

  const screen = document.getElementById("screen-img");
  const caption = document.getElementById("screen-caption");
  const tabs = [...document.querySelectorAll("[data-tab]")];
  function selectTab(button) {
    tab = button.dataset.tab;
    tabs.forEach((b) => b.setAttribute("aria-selected", String(b === button)));
    screen.classList.add("fading");
    setTimeout(() => {
      screen.dataset.shot = tab;
      screen.src = `img/${tab}-${lang}.webp`;
      caption.innerHTML = strings[lang]["cap." + tab];
      screen.onload = () => screen.classList.remove("fading");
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

  // The app ships as beta pre-releases, which /releases/latest skips, so list releases instead.
  function label(tag) {
    const m = /(alpha|beta|rc)\.?(\d+)/i.exec(tag);
    return m ? m[1][0].toUpperCase() + m[1].slice(1).toLowerCase() + " " + m[2] : tag.replace(/^v/, "");
  }
  fetch(`https://api.github.com/repos/${REPO}/releases?per_page=10`, { headers: { Accept: "application/vnd.github+json" } })
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .then((releases) => {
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
    .catch(() => { /* Offline or rate-limited: the buttons keep linking to the releases page. */ });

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
    const t = strings[lang];
    const text = comment.value.trim();
    count.textContent = `${comment.value.length} / 2000`;
    send.disabled = state === "sending" || state === "done" || (rating === null && !text);
    status.dataset.kind = state;
    status.textContent = state === "sending" ? t["fb.sending"] : state === "done" ? t["fb.done"] :
      state === "error" ? t["fb.error"] : (rating === null && !text ? t["fb.empty"] : "");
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
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); })
      .then(() => {
        state = "done";
        rating = null;
        comment.value = "";
        faces.forEach((f) => f.setAttribute("aria-pressed", "false"));
        feedbackStatus();
        setTimeout(() => { if (state === "done") { state = ""; feedbackStatus(); } }, 6000);
      })
      .catch(() => { state = "error"; feedbackStatus(); });
  });

  setLang(lang);
})();
