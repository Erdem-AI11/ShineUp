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
    back: "Önceki", black: "Siyah ekran", white: "Beyaz ekran", end: "Son",
    slideTab: "Slayt", musicTab: "Müzik", slideMusic: "Slayt müziği", listMusic: "Sunum müziği",
    choose: "Çalmak için bir parça seç", play: "Çal / duraklat", seek: "Parçada ilerle", volume: "Ses düzeyi",
    mute: "Sesi kapat / aç", repeat: "Tekrar", back10: "10 saniye geri", forward10: "10 saniye ileri",
    previousTrack: "Önceki parça", nextTrack: "Sonraki parça",
    repeats: ["Tekrar: kapalı", "Bir kez daha çal", "İki kez daha çal"],
    connecting: "Bağlanıyor…", waiting: "Shine Up bekleniyor…",
    waitingText: "Sunumdaki QR kod penceresi açık olsun; bağlantı kendiliğinden kurulur.",
    busy: "Kumanda başka bir telefonda", busyText: "Bu sunumu şu an başka bir telefon yönetiyor.",
    ended: "Sunum bitti", endedText: "Yeni bir sunumda QR kodu yeniden okut.",
    missing: "QR kodu yeniden okut", missingText: "Bu bağlantı eksik. Shine Up'taki QR kodu kamerayla okut.",
    offline: "Bağlantı yok", offlineText: "İnternet gelince kendiliğinden yeniden bağlanır.",
    privacy: "Yalnızca bu sunumu yönetir; hiçbir şey saklanmaz.", privacyLink: "Gizlilik",
  } : {
    title: "Shine Up · Remote", next: "Next", previous: "Previous slide", nextLabel: "Next slide",
    back: "Previous", black: "Black screen", white: "White screen", end: "End",
    slideTab: "Slide", musicTab: "Music", slideMusic: "Slide music", listMusic: "Presentation music",
    choose: "Choose a track to play", play: "Play / pause", seek: "Seek", volume: "Volume",
    mute: "Mute / unmute", repeat: "Repeat", back10: "Back 10 seconds", forward10: "Forward 10 seconds",
    previousTrack: "Previous track", nextTrack: "Next track",
    repeats: ["Repeat: off", "Repeat once more", "Repeat twice more"],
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
  document.querySelectorAll("[data-label]").forEach((node) => { node.setAttribute("aria-label", TEXT[node.dataset.label]); });
  const $ = (id) => document.getElementById(id);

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
    } else if (data.t === "music") {
      showMusic(data);
    }
  }

  function showState(state) {
    const total = Number(state.total) || 0;
    $("count").textContent = state.end ? TEXT.end : (total ? state.slide + " / " + total : "–");
    const notes = String(state.notes || "").trim();
    $("notes").textContent = notes;
    $("notes").hidden = !notes;
    $("noNotes").hidden = !!notes;
    if ("light" in state) {
      document.documentElement.classList.toggle("light", !!state.light);
      document.querySelector('meta[name="theme-color"]').content = state.light ? "#f7f8f9" : "#191a1d";
    }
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

  function time(milliseconds) {
    const seconds = Math.max(0, Math.floor((Number(milliseconds) || 0) / 1000));
    const h = Math.floor(seconds / 3600), m = Math.floor(seconds / 60) % 60, s = seconds % 60;
    return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s).padStart(2, "0");
  }
  function tick() {
    if (clockBase !== null) $("clock").textContent = time(Date.now() - clockBase);
  }
  setInterval(tick, 1000);

  // ----- music -------------------------------------------------------------------------------------
  // "list" is the presentation's playlist, "own" the music of the slide on screen ("slide" in messages).
  let names = [];
  let index = -1;
  const players = {};

  function music(target, action, value) {
    if (!paired) return;
    const payload = { t: "music", target, do: action };
    if (value !== undefined) payload.value = value;
    send(payload);
  }
  function fill(range) {
    const max = Number(range.max) || 0;
    range.style.setProperty("--fill", (max ? (Number(range.value) / max) * 100 : 0) + "%");
  }

  function makePlayer(prefix, target) {
    const seek = $(prefix + "Seek"), volume = $(prefix + "Volume"), mute = $(prefix + "Mute");
    const player = { on: false, playing: false, pos: 0, at: 0, len: 0, volume: 70 };
    let seeking = false, loud = 70, volumeTouched = 0, volumeTimer = null;

    player.position = () => Math.min(player.len || Infinity, player.pos + (player.playing ? Date.now() - player.at : 0));
    player.draw = () => {
      if (!player.on || seeking) return;
      seek.max = String(player.len);
      seek.disabled = !player.len;
      seek.value = String(player.position());
      $(prefix + "Pos").textContent = time(player.position());
      $(prefix + "Len").textContent = time(player.len);
      fill(seek);
    };
    player.jump = (position) => {
      player.pos = Math.max(0, Math.min(player.len, Math.round(position)));
      player.at = Date.now();
      music(target, "seek", player.pos);
      player.draw();
    };
    function drawVolume() {
      volume.value = String(player.volume);
      $(prefix + "Percent").textContent = player.volume + "%";
      mute.classList.toggle("muted-sound", player.volume === 0);
      fill(volume);
    }
    function setVolume(value, now) {
      if (value > 0) loud = value;
      player.volume = value;
      volumeTouched = Date.now();
      drawVolume();
      // A slider sends many values: at most eight a second, and always the last one.
      if (now) { clearTimeout(volumeTimer); volumeTimer = null; music(target, "volume", player.volume); }
      else if (!volumeTimer) volumeTimer = setTimeout(() => { volumeTimer = null; volumeTouched = Date.now(); music(target, "volume", player.volume); }, 125);
    }
    player.show = (state) => {
      player.on = !!state;
      if (!state) { player.playing = false; return; }
      player.playing = !!state.playing;
      player.pos = Number(state.pos) || 0;
      player.len = Number(state.len) || 0;
      player.at = Date.now();
      if (Date.now() - volumeTouched > 900) {       // not under the finger that is moving it
        player.volume = Math.max(0, Math.min(100, Math.round(Number(state.volume) || 0)));
        if (player.volume > 0) loud = player.volume;
        drawVolume();
      }
      $(prefix + "Play").classList.toggle("playing", player.playing);
      player.draw();
    };
    player.toggle = () => { buzz(); music(target, "toggle"); };

    seek.addEventListener("input", () => { seeking = true; $(prefix + "Pos").textContent = time(seek.value); fill(seek); });
    seek.addEventListener("change", () => { seeking = false; player.jump(Number(seek.value)); });
    seek.addEventListener("pointercancel", () => { seeking = false; player.draw(); });
    volume.addEventListener("input", () => setVolume(Number(volume.value), false));
    volume.addEventListener("change", () => setVolume(Number(volume.value), true));
    mute.addEventListener("click", () => { buzz(); setVolume(player.volume > 0 ? 0 : loud || 70, true); });
    $(prefix + "Play").addEventListener("click", player.toggle);
    return player;
  }
  players.list = makePlayer("list", "list");
  players.own = makePlayer("own", "slide");
  setInterval(() => { players.list.draw(); players.own.draw(); }, 500);

  function showTracks() {
    $("tracks").replaceChildren(...names.map((name, number) => {
      const row = document.createElement("li"), button = document.createElement("button");
      const count = document.createElement("span"), title = document.createElement("span");
      count.className = "number"; count.textContent = String(number + 1);
      title.className = "title"; title.textContent = name;
      button.append(count, title);
      button.addEventListener("click", () => { buzz(); music("list", "play", number); });
      row.append(button);
      return row;
    }));
  }

  function showMusic(data) {
    if (Array.isArray(data.tracks)) { names = data.tracks.map(String); showTracks(); }
    const list = data.list || null, own = data.slide || null;
    players.list.show(list);
    players.own.show(own);
    $("listMusic").hidden = !list;
    $("slideMusic").hidden = !own;
    $("tabs").hidden = !list && !own;
    if (!list && !own) showTab("slide");
    if (own) $("ownName").textContent = String(own.name || "");
    if (list) {
      const before = index;
      index = Number(list.index);
      $("listName").textContent = names[index] || TEXT.choose;
      $("listPrevious").disabled = index < 0;
      $("listNext").disabled = index + 1 >= names.length;
      $("listBack").disabled = $("listForward").disabled = index < 0;
      const repeat = Math.max(0, Math.min(2, Number(list.repeat) || 0));
      $("listRepeat").classList.toggle("on", repeat > 0);
      $("listRepeat").setAttribute("aria-label", TEXT.repeats[repeat]);
      $("repeatCount").textContent = repeat ? String(repeat) : "";
      [...$("tracks").children].forEach((row, number) => row.firstChild.setAttribute("aria-current", String(number === index)));
      if (index !== before && $("tracks").children[index]) $("tracks").children[index].scrollIntoView({ block: "nearest" });
    }
    showMini();
  }

  // On the slide page: what plays (or what was paused last), to stop it without leaving the slide.
  let mini = null;
  function showMini() {
    const options = [players.own, players.list].filter((player) => player.on && (player !== players.list || index >= 0));
    mini = options.find((player) => player.playing) || (options.includes(mini) ? mini : options[0]) || null;
    $("mini").hidden = !mini;
    if (!mini) return;
    $("miniPlay").classList.toggle("playing", mini.playing);
    $("miniName").textContent = mini === players.own ? $("ownName").textContent : $("listName").textContent;
  }

  function showTab(name) {
    const musicTab = name === "music";
    $("tabSlide").setAttribute("aria-selected", String(!musicTab));
    $("tabMusic").setAttribute("aria-selected", String(musicTab));
    $("slideView").hidden = musicTab;
    $("musicView").hidden = !musicTab;
    if (musicTab && $("tracks").children[index]) $("tracks").children[index].scrollIntoView({ block: "nearest" });
  }

  // ----- buttons ------------------------------------------------------------------------------
  function buzz() { if (navigator.vibrate) navigator.vibrate(12); }
  function command(name) {
    if (!paired) return;
    buzz();
    send({ t: "cmd", do: name });
  }
  $("tabSlide").addEventListener("click", () => showTab("slide"));
  $("tabMusic").addEventListener("click", () => showTab("music"));
  $("miniPlay").addEventListener("click", () => { if (mini) mini.toggle(); });
  $("miniName").addEventListener("click", () => showTab("music"));
  $("listRepeat").addEventListener("click", () => { buzz(); music("list", "repeat"); });
  $("listPrevious").addEventListener("click", () => { buzz(); music("list", "previous"); });
  $("listNext").addEventListener("click", () => { buzz(); music("list", "next"); });
  $("listBack").addEventListener("click", () => { buzz(); players.list.jump(players.list.position() - 10000); });
  $("listForward").addEventListener("click", () => { buzz(); players.list.jump(players.list.position() + 10000); });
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
