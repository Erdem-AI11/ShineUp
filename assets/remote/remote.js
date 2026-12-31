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
    laser: "Lazer", laserOff: "Lazeri kapat", centre: "Ortala", speed: "Hassasiyet",
    aim: "Telefonu tahtaya doğru tut ve oynat", drag: "Parmağını burada gezdir",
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
    laser: "Laser", laserOff: "Turn off laser", centre: "Centre", speed: "Sensitivity",
    aim: "Point the phone at the screen and move it", drag: "Move your finger here",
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

  const laser = { on: false };
  const models = { list: "", touch: null, count: 0, timer: null };
  function message(title, text) {
    $("messageTitle").textContent = title;
    $("messageText").textContent = text || "";
    laserOff();
    letGo();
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

  // ----- the short way ------------------------------------------------------------------------------
  // What a hand moves goes straight to the computer when both are on the same network (WebRTC, with no server in between:
  // the two find each other with one message each way over the channel above). Until then, and wherever a network does
  // not let them meet, it goes over the internet like everything else.
  const direct = { pc: null, channel: null, tries: 0, offered: false, wanted: false, timer: null };
  direct.open = () => !!direct.channel && direct.channel.readyState === "open";
  direct.close = () => {
    clearTimeout(direct.timer);
    const { pc } = direct;
    direct.pc = direct.channel = null;
    if (pc) pc.close();
  };
  direct.want = () => {
    direct.wanted = true;
    if (local || !direct.offered || direct.pc || direct.tries >= 4 || !("RTCPeerConnection" in window)) return;
    direct.tries += 1;
    direct.meet().catch(() => direct.close());
  };
  direct.meet = async () => {
    const pc = direct.pc = new RTCPeerConnection({ iceServers: [] });
    const channel = direct.channel = pc.createDataChannel("hand", { ordered: true, maxRetransmits: 0 });
    const again = () => { if (pc === direct.pc) { direct.close(); if (direct.wanted && paired && !finished) direct.timer = setTimeout(direct.want, 3000 * direct.tries); } };
    channel.onopen = () => { if (pc === direct.pc) { direct.tries = 0; clearTimeout(direct.timer); } };
    channel.onclose = again;
    pc.onconnectionstatechange = () => { if (pc.connectionState === "failed" || pc.connectionState === "disconnected") again(); };
    direct.timer = setTimeout(again, 15000);
    await pc.setLocalDescription(await pc.createOffer());
    if (pc.iceGatheringState !== "complete")
      await new Promise((done) => { pc.onicegatheringstatechange = () => { if (pc.iceGatheringState === "complete") done(); }; setTimeout(done, 1000); });
    if (pc === direct.pc) send({ t: "direct", offer: pc.localDescription.sdp });
  };
  direct.answer = (sdp) => {
    const { pc } = direct;
    if (pc && pc.signalingState === "have-local-offer") pc.setRemoteDescription({ type: "answer", sdp }).catch(() => {});
  };
  function quick(payload) {
    if (!direct.open()) { send(payload); return; }
    try { direct.channel.send(JSON.stringify({ id: me, ...payload })); } catch (_) { send(payload); }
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
      direct.close();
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
      $("control").hidden = laser.on;
      keepAwake();
      clearTimeout(hello);
      hello = setTimeout(sayHello, 20000);
    } else if (data.t === "state") {
      paired = true;
      $("message").hidden = true;
      $("control").hidden = laser.on;
      showState(data);
    } else if (data.t === "music") {
      showMusic(data);
    } else if (data.t === "direct") {
      direct.answer(String(data.answer || ""));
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
      if (!laser.on) document.querySelector('meta[name="theme-color"]').content = state.light ? "#f7f8f9" : "#191a1d";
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
    $("previous").disabled = $("laserPrevious").disabled = !state.end && Number(state.slide) <= 1;
    $("laser").hidden = !state.laser;
    direct.offered = !!state.direct;
    showModels(Array.isArray(state.models) ? state.models : []);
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

  // ----- the slide's 3D models: a finger on one turns it ---------------------------------------------------------------
  // Sent is how far the finger came since it touched, in degrees; the whole picture's width is half a turn.
  function showModels(list) {
    const text = JSON.stringify(list);
    if (text !== models.list) {
      models.list = text;
      const kept = models.touch && list.some((one) => one[0] === models.touch.model) ? models.touch.node : null;
      if (models.touch && !kept) letGo();
      $("models").replaceChildren(...list.map((one) => {
        const node = kept && one[0] === models.touch.model ? kept : makeModel(one[0]);
        const [, left, top, right, bottom] = one;
        node.style.cssText = `left:${left / 100}%;top:${top / 100}%;width:${(right - left) / 100}%;height:${(bottom - top) / 100}%`;
        return node;
      }));
      placeModels();
      if (list.length) direct.want();
    }
  }
  function placeModels() {          // over the picture itself, which may not fill its frame
    const box = $("thumb").parentElement, wide = box.clientWidth, high = box.clientHeight, form = shape();
    const width = Math.min(wide, high * form), height = width / form;
    $("models").style.cssText = `width:${width}px;height:${height}px;left:${(wide - width) / 2}px;top:${(high - height) / 2}px`;
  }
  $("thumb").addEventListener("load", placeModels);
  window.addEventListener("resize", placeModels);
  function makeModel(number) {
    const node = document.createElement("span");
    node.className = "model";
    node.append($("turnMark").content.cloneNode(true));
    node.addEventListener("pointerdown", (event) => {
      if (models.touch || !paired) return;
      event.preventDefault();
      models.count += 1;
      // Its own number for every touch, also after the page was opened anew.
      models.touch = { node, model: number, pointer: event.pointerId, turn: Date.now() % 1e9 * 10 + models.count % 10, from: [event.clientX, event.clientY], x: 0, y: 0, told: 0 };
      node.setPointerCapture(event.pointerId);
      node.classList.add("held");
      direct.want();
      tellTurn();
    });
    node.addEventListener("pointermove", (event) => {
      const { touch } = models;
      if (!touch || event.pointerId !== touch.pointer) return;
      const degree = 180 / ($("models").clientWidth || 300);
      touch.x = Math.round((event.clientX - touch.from[0]) * degree * 10) / 10;
      touch.y = Math.round((event.clientY - touch.from[1]) * degree * 10) / 10;
      touch.moved = true;
    });
    for (const name of ["pointerup", "pointercancel", "lostpointercapture"])
      node.addEventListener(name, (event) => { if (models.touch && event.pointerId === models.touch.pointer) letGo(); });
    return node;
  }
  function tellTurn() {
    const { touch } = models;
    if (!touch) return;
    if (touch.moved || Date.now() - touch.told > 1000) {
      touch.moved = false;
      touch.told = Date.now();
      quick({ t: "turn", turn: touch.turn, model: touch.model, x: touch.x, y: touch.y });
    }
    models.timer = setTimeout(tellTurn, every());
  }
  function letGo() {
    const { touch } = models;
    if (!touch) return;
    models.touch = null;
    clearTimeout(models.timer);
    touch.node.classList.remove("held");
    // The last word goes the sure way too: the short one may lose a message.
    const last = { t: "turn", turn: touch.turn, model: touch.model, x: touch.x, y: touch.y };
    if (direct.open()) quick(last);
    send({ ...last, end: true });
  }

  // ----- laser ------------------------------------------------------------------------------------
  // The phone is held like a pointer: the place on the slide follows the direction of its top edge. Only places
  // on the slide are sent, never what the sensors say. Browsers give the sensors only to https pages: served by
  // the computer itself (no internet), or without the permission, a finger moves the dot instead.
  // Over the internet several places travel together, fifteen times a second; Shine Up draws the way between them.
  // On the same network they go straight to the computer, each at once (see "the short way").
  Object.assign(laser, { x: .5, y: .5, seen: 0, last: null, way: [], sent: 0, timer: null, wait: null, finger: null });
  const every = () => (local || direct.open() ? 16 : 66);
  const degrees = () => 78 - 6 * Number($("speed").value);          // the turn that crosses the whole slide: 72 to 18
  const shape = () => ($("thumb").naturalWidth / $("thumb").naturalHeight) || 16 / 9;
  const between = (value) => Math.max(0, Math.min(1, value));

  function laserTo(x, y) {
    laser.x = between(x);
    laser.y = between(y);
    $("dot").style.left = laser.x * 100 + "%";
    $("dot").style.top = laser.y * 100 + "%";
    laser.way.push([Math.round(performance.now()), Math.round(laser.x * 10000), Math.round(laser.y * 10000)]);
  }
  function sendLaser() {
    const now = performance.now(), last = laser.way[laser.way.length - 1];
    const still = !last || (laser.sentAt && last[1] === laser.sentAt[1] && last[2] === laser.sentAt[2]
      && laser.way.every((spot) => spot[1] === last[1] && spot[2] === last[2]));
    if (still) {
      laser.way = [];
      if (now - laser.sent > 1500) { laser.sent = now; quick({ t: "laser", every: every(), way: [[Math.round(now), Math.round(laser.x * 10000), Math.round(laser.y * 10000)]] }); }
      return;
    }
    const step = Math.ceil(laser.way.length / 6);                    // six places in a message are enough for a smooth line
    const way = laser.way.filter((_, number) => (laser.way.length - 1 - number) % step === 0);
    laser.way = [];
    laser.sentAt = last;
    laser.sent = now;
    quick({ t: "laser", every: every(), way });
  }
  function laserBeat() {
    sendLaser();
    laser.timer = setTimeout(laserBeat, every());
  }
  // The direction the phone's top edge points to, in degrees: [to the left, up]. Turning the phone about that edge changes nothing.
  function direction(event) {
    const a = event.alpha * Math.PI / 180, b = event.beta * Math.PI / 180;
    return [Math.atan2(Math.sin(a) * Math.cos(b), Math.cos(a) * Math.cos(b)) * 180 / Math.PI, Math.asin(Math.sin(b)) * 180 / Math.PI];
  }
  // A hand is never still. What it does slowly is evened out much, what it does fast hardly at all, so that the dot
  // rests where it is held and still follows a quick turn (the "one euro" filter).
  function steady() {
    const share = (cutoff, seconds) => 1 / (1 + 1 / (2 * Math.PI * cutoff * seconds));
    let at = null, raw = 0, pace = 0, before = 0;
    return (value, time) => {
      if (at === null) { at = raw = value; before = time; return at; }
      const seconds = Math.min(.1, Math.max(.001, (time - before) / 1000));
      before = time;
      pace += ((value - raw) / seconds - pace) * share(3, seconds);
      raw = value;
      at += (value - at) * share(1 + .35 * Math.abs(pace), seconds);
      return at;
    };
  }
  function turned(event) {
    if (!laser.on || event.alpha === null || event.beta === null) return;
    const seen = direction(event), raw = laser.raw;
    if (raw) seen[0] = raw[0] + (seen[0] - raw[0]) - 360 * Math.round((seen[0] - raw[0]) / 360);      // goes on past a full turn
    if (!raw || Math.abs(seen[0] - raw[0]) > 40) laser.even = [steady(), steady()];
    laser.raw = seen;
    const now = laser.even.map((even, number) => even(seen[number], performance.now())), last = laser.last;
    laser.last = now;
    if (!laser.seen) { laser.seen = 1; clearTimeout(laser.wait); $("padText").textContent = TEXT.aim; }
    if (!last || laser.finger !== null) return;
    const side = last[0] - now[0];
    const up = now[1] - last[1];
    if (Math.abs(side) > 40 || Math.abs(now[1]) > 80) return;        // pointing straight up or down there is no left and right
    // The dot stops at the slide's edge, and turning back moves it at once.
    laserTo(laser.x + side / degrees(), laser.y - up * shape() / degrees());
  }
  async function laserOn() {
    if (!paired || laser.on) return;
    buzz();
    let sensors = window.isSecureContext && "DeviceOrientationEvent" in window;
    if (sensors && typeof DeviceOrientationEvent.requestPermission === "function") {
      try { sensors = await DeviceOrientationEvent.requestPermission() === "granted"; } catch (_) { sensors = false; }
      if (!paired || finished) return;
    }
    Object.assign(laser, { on: true, seen: 0, last: null, raw: null, way: [], sentAt: null, finger: null });
    document.documentElement.classList.add("lasering");
    document.querySelector('meta[name="theme-color"]').content = "#000000";
    $("control").hidden = true;
    $("pointer").hidden = false;
    $("padText").textContent = sensors ? TEXT.aim : TEXT.drag;
    laserTo(.5, .5);
    if (!direct.pc) direct.tries = 0;
    direct.want();
    laserBeat();
    keepAwake();
    if (sensors) {
      window.addEventListener("deviceorientation", turned);
      laser.wait = setTimeout(() => { $("padText").textContent = TEXT.drag; }, 1500);      // a phone without the sensor
    }
  }
  function laserOff() {
    if (!laser.on) return;
    laser.on = false;
    clearTimeout(laser.timer);
    clearTimeout(laser.wait);
    window.removeEventListener("deviceorientation", turned);
    send({ t: "laser", off: true });
    document.documentElement.classList.remove("lasering");
    document.querySelector('meta[name="theme-color"]').content = document.documentElement.classList.contains("light") ? "#f7f8f9" : "#191a1d";
    $("pointer").hidden = true;
    $("control").hidden = false;
  }
  const pad = $("pad");
  pad.addEventListener("pointerdown", (event) => {
    if (laser.finger !== null) return;
    laser.finger = event.pointerId;
    laser.from = [event.clientX, event.clientY];
    pad.setPointerCapture(event.pointerId);
  });
  pad.addEventListener("pointermove", (event) => {
    if (event.pointerId !== laser.finger) return;
    const reach = pad.clientWidth * degrees() / 48;                  // at the middle setting the pad is as wide as the slide
    const [x, y] = laser.from;
    laser.from = [event.clientX, event.clientY];
    laserTo(laser.x + (event.clientX - x) / reach, laser.y + (event.clientY - y) * shape() / reach);
  });
  for (const name of ["pointerup", "pointercancel"]) pad.addEventListener(name, (event) => { if (event.pointerId === laser.finger) laser.finger = null; });
  const speed = $("speed");
  try { speed.value = localStorage.getItem("shineup-laser-speed") || "5"; } catch (_) { /* private mode */ }
  fillSpeed();
  function fillSpeed() { speed.style.setProperty("--fill", (Number(speed.value) - 1) / 9 * 100 + "%"); }
  speed.addEventListener("input", () => {
    fillSpeed();
    try { localStorage.setItem("shineup-laser-speed", speed.value); } catch (_) { /* kept for this visit only */ }
  });
  $("laser").addEventListener("click", laserOn);
  $("laserOff").addEventListener("click", () => { buzz(); laserOff(); });
  $("centre").addEventListener("click", () => { buzz(); laserTo(.5, .5); });
  $("laserNext").addEventListener("click", () => command("next"));
  $("laserPrevious").addEventListener("click", () => command("previous"));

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
    // With the screen off the browser stops the page, and its sensors: the dot goes with it.
    if (document.visibilityState !== "visible") { laserOff(); letGo(); }
    if (document.visibilityState !== "visible" || finished) return;
    if (paired) keepAwake();
    if (!socket || socket.readyState > WebSocket.OPEN) connect();
    else if (joined) sayHello();
  });
  window.addEventListener("online", () => { if (!finished && !joined) connect(); });
  window.addEventListener("offline", () => { if (!finished) message(TEXT.offline, TEXT.offlineText); });

  connect();
})();
