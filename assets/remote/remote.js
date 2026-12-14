// Shine Up phone remote: the page a phone opens from the QR code Shine Up shows.
// The pairing token comes after # in the address, which the browser sends to no server. The phone
// and Shine Up meet on a Realtime broadcast channel named after it; nothing is stored. The first
// phone that says hello is the remote; Shine Up tells any other phone that it is taken.
(() => {
  "use strict";
  const KEY = "sb_publishable_wIQdfLv8dTfVJxAgIZrRGw_QO9HQ2hA";
  const SOCKET = "wss://fiykzrspqpibppsijkvk.supabase.co/realtime/v1/websocket?apikey=" + KEY + "&vsn=1.0.0";

  const turkish = (navigator.language || "").toLowerCase().startsWith("tr");
  const TEXT = turkish ? {
    title: "Shine Up · Kumanda", next: "Sonraki", previous: "Önceki slayt", nextLabel: "Sonraki slayt",
    black: "Siyah ekran", white: "Beyaz ekran", end: "Son",
    connecting: "Bağlanıyor…", waiting: "Shine Up bekleniyor…",
    waitingText: "Sunumdaki QR kod penceresi açık olsun; bağlantı kendiliğinden kurulur.",
    busy: "Kumanda başka bir telefonda", busyText: "Bu sunumu şu an başka bir telefon yönetiyor.",
    ended: "Sunum bitti", endedText: "Yeni bir sunumda QR kodu yeniden okut.",
    missing: "QR kodu yeniden okut", missingText: "Bu bağlantı eksik. Shine Up'taki QR kodu kamerayla okut.",
    offline: "Bağlantı yok", offlineText: "İnternet gelince kendiliğinden yeniden bağlanır.",
    privacy: "Yalnızca bu sunumu yönetir; hiçbir şey saklanmaz.", privacyLink: "Gizlilik",
  } : {
    title: "Shine Up · Remote", next: "Next", previous: "Previous slide", nextLabel: "Next slide",
    black: "Black screen", white: "White screen", end: "End",
    connecting: "Connecting…", waiting: "Waiting for Shine Up…",
    waitingText: "Keep the QR code window open in the show; it connects by itself.",
    busy: "Another phone is the remote", busyText: "Another phone is running this presentation.",
    ended: "The presentation has ended", endedText: "Scan the QR code again in a new presentation.",
    missing: "Scan the QR code again", missingText: "This link is incomplete. Scan the QR code in Shine Up with your camera.",
    offline: "No connection", offlineText: "It connects again by itself when the internet is back.",
    privacy: "It runs only this presentation; nothing is stored.", privacyLink: "Privacy",
  };
  document.documentElement.lang = turkish ? "tr" : "en";
  document.title = TEXT.title;
  document.querySelectorAll("[data-text]").forEach((node) => { node.textContent = TEXT[node.dataset.text]; });
  const $ = (id) => document.getElementById(id);
  $("previous").setAttribute("aria-label", TEXT.previous);
  $("next").setAttribute("aria-label", TEXT.nextLabel);

  // Served by Shine Up itself on the local network (no internet): the socket is on this same address.
  const local = !!document.querySelector('meta[name="shineup-local"]');
  const token = (location.hash || "").slice(1).toLowerCase();
  const topic = "realtime:shineup-remote-" + token;

  function message(title, text) {
    $("messageTitle").textContent = title;
    $("messageText").textContent = text || "";
    $("message").hidden = false;
    $("control").hidden = true;
  }

  if (!/^[0-9a-f]{32}$/.test(token)) {
    message(TEXT.missing, TEXT.missingText);
    return;
  }

  // This phone's id for this pairing: the same phone can come back after its screen locked.
  function phoneId() {
    const name = "shineup-remote-" + token;
    let id = "";
    try { id = localStorage.getItem(name) || ""; } catch (_) { /* private mode */ }
    if (id.length < 8) {
      id = Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");
      try { localStorage.setItem(name, id); } catch (_) { /* kept for this visit only */ }
    }
    return id;
  }
  const me = phoneId();

  let socket = null;
  let ref = 0;
  let joinRef = null;
  let joined = false;
  let paired = false;
  let finished = false;
  let beat = null;
  let hello = null;
  let helloTries = 0;
  let retry = null;

  function write(data) {
    if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(data));
  }
  function send(payload) {
    if (!joined) return;
    if (local) { write({ id: me, key: token, ...payload }); return; }
    ref += 1;
    write({ topic, event: "broadcast", ref: String(ref), join_ref: joinRef,
      payload: { type: "broadcast", event: "m", payload: { id: me, ...payload } } });
  }
  function sayHello() {
    clearTimeout(hello);
    if (!joined || finished) return;
    send({ t: "hello" });
    helloTries += 1;
    if (!paired && helloTries >= 3) message(TEXT.waiting, TEXT.waitingText);
    hello = setTimeout(sayHello, paired ? 20000 : 3000);
  }

  function connect() {
    if (finished) return;
    clearTimeout(retry);
    if (socket) { try { socket.close(); } catch (_) { /* already closed */ } }
    joined = false;
    const current = socket = new WebSocket(local ? "ws://" + location.host + "/ws" : SOCKET);
    current.onopen = () => {
      if (current !== socket) return;
      if (local) { joined = true; helloTries = 0; sayHello(); return; }
      ref += 1;
      joinRef = String(ref);
      write({ topic, event: "phx_join", ref: joinRef, join_ref: joinRef,
        payload: { config: { broadcast: { self: false, ack: false }, presence: { key: "" }, private: false } } });
    };
    current.onmessage = (event) => {
      if (current !== socket) return;
      let data;
      try { data = JSON.parse(event.data); } catch (_) { return; }
      if (local) { handle(data || {}); return; }
      if (data.event === "phx_reply" && data.ref === joinRef) {
        if (data.payload && data.payload.status === "ok") {
          joined = true;
          clearInterval(beat);
          beat = setInterval(() => { ref += 1; write({ topic: "phoenix", event: "heartbeat", payload: {}, ref: String(ref) }); }, 25000);
          helloTries = 0;
          sayHello();
        }
      } else if (data.event === "broadcast" && data.payload && data.payload.event === "m") {
        handle(data.payload.payload || {});
      }
    };
    current.onclose = () => {
      if (current !== socket) return;
      joined = false;
      clearInterval(beat);
      clearTimeout(hello);
      if (finished) return;
      if (!navigator.onLine) message(TEXT.offline, TEXT.offlineText);
      retry = setTimeout(connect, 2500);
    };
  }

  // ----- what Shine Up sends ---------------------------------------------------------------------
  let clockBase = null;
  function handle(data) {
    if (data.t === "here") { helloTries = 0; sayHello(); return; }
    if (data.t === "bye") {
      finished = true;
      clockBase = null;
      releaseWake();
      message(TEXT.ended, TEXT.endedText);
      if (socket) socket.close();
      return;
    }
    if (data.to !== me) return;
    if (data.t === "busy") {
      finished = true;
      message(TEXT.busy, TEXT.busyText);
      if (socket) socket.close();
    } else if (data.t === "welcome") {
      paired = true;
      $("message").hidden = true;
      $("control").hidden = false;
      keepAwake();
      clearTimeout(hello);
      hello = setTimeout(sayHello, 20000);
    } else if (data.t === "state") {
      paired = true;
      $("message").hidden = true;
      $("control").hidden = false;
      showState(data);
    }
  }

  function showState(state) {
    const total = Number(state.total) || 0;
    $("count").textContent = state.end ? TEXT.end : (total ? state.slide + " / " + total : "–");
    const notes = String(state.notes || "").trim();
    $("notes").textContent = notes;
    $("notes").hidden = !notes;
    if ("thumb" in state) {
      const thumb = String(state.thumb || "");
      if (thumb.startsWith("data:image/jpeg;base64,")) $("thumb").src = thumb;
      else $("thumb").removeAttribute("src");
    }
    const mode = state.mode === "black" || state.mode === "white" ? state.mode : "";
    $("black").classList.toggle("on", mode === "black");
    $("white").classList.toggle("on", mode === "white");
    $("shade").hidden = !mode;
    $("shade").classList.toggle("white", mode === "white");
    $("previous").disabled = !state.end && Number(state.slide) <= 1;
    if (typeof state.elapsed === "number") clockBase = Date.now() - state.elapsed * 1000;
    tick();
  }

  function tick() {
    if (clockBase === null) return;
    const seconds = Math.max(0, Math.floor((Date.now() - clockBase) / 1000));
    const h = Math.floor(seconds / 3600), m = Math.floor(seconds / 60) % 60, s = seconds % 60;
    $("clock").textContent = (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s).padStart(2, "0");
  }
  setInterval(tick, 1000);

  // ----- buttons ------------------------------------------------------------------------------
  function command(name) {
    if (!paired) return;
    if (navigator.vibrate) navigator.vibrate(12);
    send({ t: "cmd", do: name });
  }
  $("next").addEventListener("click", () => command("next"));
  $("previous").addEventListener("click", () => command("previous"));
  $("black").addEventListener("click", () => command("black"));
  $("white").addEventListener("click", () => command("white"));

  // ----- the screen stays on while this is the remote ----------------------------------------------
  let wake = null;
  async function keepAwake() {
    if (wake || !("wakeLock" in navigator) || document.visibilityState !== "visible") return;
    try {
      wake = await navigator.wakeLock.request("screen");
      wake.addEventListener("release", () => { wake = null; });
    } catch (_) { /* not allowed here: the screen may dim */ }
  }
  function releaseWake() {
    if (wake) wake.release().catch(() => {});
    wake = null;
  }

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState !== "visible" || finished) return;
    if (paired) keepAwake();
    if (!socket || socket.readyState > WebSocket.OPEN) connect();
    else if (joined) sayHello();
  });
  window.addEventListener("online", () => { if (!finished && !joined) connect(); });
  window.addEventListener("offline", () => { if (!finished) message(TEXT.offline, TEXT.offlineText); });

  connect();
})();
