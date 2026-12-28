// The page a phone opens from the code on a slide of Shine Up. Six digits are a live poll: one tap votes,
// with no name. Five digits are a contest: a nickname, then the answers, for points.
// A random id kept on this phone says it is the same phone; it is not tied to anyone.
(() => {
  "use strict";
  const API = "https://fiykzrspqpibppsijkvk.supabase.co/rest/v1/rpc/";
  const KEY = "sb_publishable_wIQdfLv8dTfVJxAgIZrRGw_QO9HQ2hA";
  const LETTERS = "ABCDEF";

  const TEXTS = {
    en: {
      enterTitle: "Enter the code", join: "Join", retry: "Try again", privacyLink: "Privacy", privacy: "No account needed.",
      sent: "Vote received. You can still change it.", sending: "Sending…", closed: "Voting has closed", missing: "Code not found",
      offline: "No connection", failed: "Not sent. Tap again.",
      nameTitle: "Your nickname", taken: "That name is taken.", full: "The contest is full.", badName: "Type a name.",
      joined: "You’re in!", look: "Look at the board", ready: "Get ready", got: "Answer received", late: "Time is up",
      right: "Right!", wrong: "Wrong", none: "No answer", answer: "Right answer: {0}", place: "{0} of {1}", row: "{0} in a row",
      points: "{0} points", over: "The contest is over",
      rename: "Change name", removed: "That name was removed. Type another one.", hits: "{0} of {1} right",
      send: "Send", several: "More than one is right", part: "Partly right",
      team: "Your team", teamPlace: "Your team: {0} of {1}", teamNames: ["Red", "Blue", "Green", "Yellow", "Purple", "Pink"],
    },
    tr: {
      enterTitle: "Kodu gir", join: "Katıl", retry: "Tekrar dene", privacyLink: "Gizlilik", privacy: "Hesap gerekmez.",
      sent: "Oyun alındı. İstersen değiştirebilirsin.", sending: "Gönderiliyor…", closed: "Oylama kapandı", missing: "Kod bulunamadı",
      offline: "Bağlantı yok", failed: "Gönderilemedi. Tekrar dokun.",
      nameTitle: "Takma adın", taken: "Bu ad alınmış.", full: "Yarışma dolu.", badName: "Bir ad yaz.",
      joined: "Katıldın!", look: "Tahtaya bak", ready: "Hazır ol", got: "Cevabın alındı", late: "Süre doldu",
      right: "Doğru!", wrong: "Yanlış", none: "Cevap yok", answer: "Doğru cevap: {0}", place: "Sıran: {0} / {1}", row: "{0} kez üst üste",
      points: "{0} puan", over: "Yarışma bitti",
      rename: "Adını değiştir", removed: "Bu ad kaldırıldı. Başka bir ad yaz.", hits: "{1} soruda {0} doğru",
      send: "Gönder", several: "Birden çok doğru var", part: "Kısmen doğru",
      team: "Takımın", teamPlace: "Takımın: {0} / {1}", teamNames: ["Kırmızı", "Mavi", "Yeşil", "Sarı", "Mor", "Pembe"],
    },
    de: {
      enterTitle: "Code eingeben", join: "Mitmachen", retry: "Erneut versuchen", privacyLink: "Datenschutz", privacy: "Kein Konto nötig.",
      sent: "Stimme erhalten. Du kannst sie noch ändern.", sending: "Wird gesendet…", closed: "Abstimmung beendet", missing: "Code nicht gefunden",
      offline: "Keine Verbindung", failed: "Nicht gesendet. Tippe noch einmal.",
      nameTitle: "Dein Spitzname", taken: "Dieser Name ist vergeben.", full: "Der Wettbewerb ist voll.", badName: "Gib einen Namen ein.",
      joined: "Du bist dabei!", look: "Schau auf die Tafel", ready: "Bereit machen", got: "Antwort erhalten", late: "Die Zeit ist um",
      right: "Richtig!", wrong: "Falsch", none: "Keine Antwort", answer: "Richtige Antwort: {0}", place: "Platz {0} von {1}", row: "{0} in Folge",
      points: "{0} Punkte", over: "Der Wettbewerb ist vorbei",
      rename: "Name ändern", removed: "Dieser Name wurde entfernt. Gib einen anderen ein.", hits: "{0} von {1} richtig",
      send: "Senden", several: "Mehrere sind richtig", part: "Teilweise richtig",
      team: "Dein Team", teamPlace: "Dein Team: Platz {0} von {1}", teamNames: ["Rot", "Blau", "Grün", "Gelb", "Lila", "Rosa"],
    },
    fr: {
      enterTitle: "Saisissez le code", join: "Participer", retry: "Réessayer", privacyLink: "Confidentialité", privacy: "Aucun compte nécessaire.",
      sent: "Vote reçu. Vous pouvez encore le changer.", sending: "Envoi…", closed: "Le vote est terminé", missing: "Code introuvable",
      offline: "Pas de connexion", failed: "Non envoyé. Touchez encore.",
      nameTitle: "Votre pseudo", taken: "Ce pseudo est déjà pris.", full: "Le concours est complet.", badName: "Saisissez un pseudo.",
      joined: "C’est parti !", look: "Regardez le tableau", ready: "Préparez-vous", got: "Réponse reçue", late: "Temps écoulé",
      right: "Bonne réponse !", wrong: "Mauvaise réponse", none: "Pas de réponse", answer: "Bonne réponse : {0}", place: "Place : {0} sur {1}", row: "{0} d’affilée",
      points: "{0} points", over: "Le concours est terminé",
      rename: "Changer de pseudo", removed: "Ce pseudo a été retiré. Saisissez-en un autre.", hits: "{0} bonnes réponses sur {1}",
      send: "Envoyer", several: "Plusieurs réponses sont bonnes", part: "En partie juste",
      team: "Votre équipe", teamPlace: "Votre équipe : {0} sur {1}", teamNames: ["Rouge", "Bleu", "Vert", "Jaune", "Violet", "Rose"],
    },
    es: {
      enterTitle: "Escribe el código", join: "Entrar", retry: "Reintentar", privacyLink: "Privacidad", privacy: "No hace falta cuenta.",
      sent: "Voto recibido. Aún puedes cambiarlo.", sending: "Enviando…", closed: "La votación ha terminado", missing: "Código no encontrado",
      offline: "Sin conexión", failed: "No se envió. Toca otra vez.",
      nameTitle: "Tu apodo", taken: "Ese apodo ya está en uso.", full: "El concurso está lleno.", badName: "Escribe un apodo.",
      joined: "¡Estás dentro!", look: "Mira la pizarra", ready: "Prepárate", got: "Respuesta recibida", late: "Se acabó el tiempo",
      right: "¡Correcto!", wrong: "Incorrecto", none: "Sin respuesta", answer: "Respuesta correcta: {0}", place: "Puesto {0} de {1}", row: "{0} seguidas",
      points: "{0} puntos", over: "El concurso ha terminado",
      rename: "Cambiar apodo", removed: "Ese apodo fue eliminado. Escribe otro.", hits: "{0} de {1} correctas",
      send: "Enviar", several: "Hay más de una correcta", part: "Correcto en parte",
      team: "Tu equipo", teamPlace: "Tu equipo: puesto {0} de {1}", teamNames: ["Rojo", "Azul", "Verde", "Amarillo", "Morado", "Rosa"],
    },
    it: {
      enterTitle: "Inserisci il codice", join: "Partecipa", retry: "Riprova", privacyLink: "Privacy", privacy: "Nessun account necessario.",
      sent: "Voto ricevuto. Puoi ancora cambiarlo.", sending: "Invio…", closed: "La votazione è chiusa", missing: "Codice non trovato",
      offline: "Nessuna connessione", failed: "Non inviato. Tocca di nuovo.",
      nameTitle: "Il tuo soprannome", taken: "Questo nome è già preso.", full: "La gara è al completo.", badName: "Scrivi un nome.",
      joined: "Ci sei!", look: "Guarda la lavagna", ready: "Preparati", got: "Risposta ricevuta", late: "Tempo scaduto",
      right: "Giusto!", wrong: "Sbagliato", none: "Nessuna risposta", answer: "Risposta giusta: {0}", place: "Posto {0} di {1}", row: "{0} di fila",
      points: "{0} punti", over: "La gara è finita",
      rename: "Cambia nome", removed: "Questo nome è stato rimosso. Scrivine un altro.", hits: "{0} giuste su {1}",
      send: "Invia", several: "Più di una è giusta", part: "Giusto in parte",
      team: "La tua squadra", teamPlace: "La tua squadra: posto {0} di {1}", teamNames: ["Rosso", "Blu", "Verde", "Giallo", "Viola", "Rosa"],
    },
    pt: {
      enterTitle: "Digite o código", join: "Entrar", retry: "Tentar de novo", privacyLink: "Privacidade", privacy: "Não precisa de conta.",
      sent: "Voto recebido. Você ainda pode mudar.", sending: "Enviando…", closed: "A votação terminou", missing: "Código não encontrado",
      offline: "Sem conexão", failed: "Não enviado. Toque de novo.",
      nameTitle: "Seu apelido", taken: "Esse apelido já está em uso.", full: "A competição está cheia.", badName: "Digite um apelido.",
      joined: "Você entrou!", look: "Olhe para o quadro", ready: "Prepare-se", got: "Resposta recebida", late: "O tempo acabou",
      right: "Certo!", wrong: "Errado", none: "Sem resposta", answer: "Resposta certa: {0}", place: "Lugar {0} de {1}", row: "{0} seguidas",
      points: "{0} pontos", over: "A competição terminou",
      rename: "Mudar apelido", removed: "Esse apelido foi removido. Digite outro.", hits: "{0} de {1} certas",
      send: "Enviar", several: "Mais de uma está certa", part: "Certo em parte",
      team: "Sua equipe", teamPlace: "Sua equipe: lugar {0} de {1}", teamNames: ["Vermelho", "Azul", "Verde", "Amarelo", "Roxo", "Rosa"],
    },
    nl: {
      enterTitle: "Voer de code in", join: "Meedoen", retry: "Opnieuw proberen", privacyLink: "Privacy", privacy: "Geen account nodig.",
      sent: "Stem ontvangen. Je kunt hem nog wijzigen.", sending: "Verzenden…", closed: "De stemming is gesloten", missing: "Code niet gevonden",
      offline: "Geen verbinding", failed: "Niet verzonden. Tik nog eens.",
      nameTitle: "Je bijnaam", taken: "Die naam is al bezet.", full: "De wedstrijd is vol.", badName: "Typ een naam.",
      joined: "Je doet mee!", look: "Kijk naar het bord", ready: "Maak je klaar", got: "Antwoord ontvangen", late: "De tijd is om",
      right: "Goed!", wrong: "Fout", none: "Geen antwoord", answer: "Juiste antwoord: {0}", place: "Plaats {0} van {1}", row: "{0} op rij",
      points: "{0} punten", over: "De wedstrijd is afgelopen",
      rename: "Naam wijzigen", removed: "Die naam is verwijderd. Typ een andere.", hits: "{0} van {1} goed",
      send: "Versturen", several: "Er is meer dan één juist", part: "Deels goed",
      team: "Jouw team", teamPlace: "Jouw team: plaats {0} van {1}", teamNames: ["Rood", "Blauw", "Groen", "Geel", "Paars", "Roze"],
    },
  };
  const wanted = (navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || "en"])
    .map((name) => name.slice(0, 2).toLowerCase());
  const language = wanted.find((name) => TEXTS[name]) || "en";
  const say = (key, ...values) => TEXTS[language][key].replace(/\{(\d)\}/g, (_, n) => values[n]);
  const figure = (value) => Number(value).toLocaleString(language);
  document.documentElement.lang = language;
  document.querySelectorAll("[data-text]").forEach((node) => { node.textContent = say(node.dataset.text); });

  const $ = (id) => document.getElementById(id);
  const PAGES = ["enter", "name", "poll", "ask", "big"];
  const show = (id) => PAGES.forEach((name) => { $(name).hidden = name !== id; });
  const buzz = (pattern) => { if (navigator.vibrate) navigator.vibrate(pattern); };

  const kept = {                              // the phone's own storage; in private mode it lasts for this visit
    get(key) { try { return localStorage.getItem(key) || ""; } catch (_) { return ""; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch (_) { /* this visit only */ } },
  };
  let myself = kept.get("shineup-voter");
  if (myself.length < 16) {
    myself = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
    kept.set("shineup-voter", myself);
  }

  async function call(name, body) {
    const stop = new AbortController();
    const timer = setTimeout(() => stop.abort(), 8000);
    try {
      const response = await fetch(API + name, {
        method: "POST",
        headers: { apikey: KEY, "Content-Type": "application/json" },
        body: JSON.stringify(body),
        cache: "no-store",
        signal: stop.signal,
      });
      if (!response.ok) throw new Error(String(response.status));
      return await response.json();
    } finally {
      clearTimeout(timer);
    }
  }

  const TICK = "M5 12.8l4.6 4.7L19.2 7";
  const CROSS = "M6.5 6.5l11 11M17.5 6.5l-11 11";
  const line = (path) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const stroke = document.createElementNS("http://www.w3.org/2000/svg", "path");
    stroke.setAttribute("d", path);
    svg.append(stroke);
    return svg;
  };

  // One large message: a mark (a figure or a drawing), a line, and what goes under it.
  let shown = "";
  function big({ mark = null, kind = "", title, text = "", retry = null, action = "retry", teams = 0 }) {
    const now = JSON.stringify([typeof mark === "object" ? kind : mark, kind, title, text, !!retry && action, teams, teams && myTeam()]);
    if (now !== shown || $("big").hidden) drawTeams(teams);
    $("retry").onclick = retry;
    if (now === shown && !$("big").hidden) return;
    shown = now;
    const box = $("mark");
    box.hidden = mark === null;
    box.className = `mark ${kind}`;
    box.replaceChildren(...(mark === null ? [] : [mark]));
    void box.offsetWidth;                     // so the same mark lands again
    box.classList.add("land");
    $("bigTitle").textContent = title;
    write($("bigText"), text);
    $("bigText").hidden = !text;
    $("retry").hidden = !retry;
    $("retry").textContent = say(action);
    show("big");
  }

  // ----- formulas ----------------------------------------------------------------------------------
  // They stand between \( and \) in the small part of TeX that Shine Up writes (app/formula.py) and are shown with the
  // browser's own MathML. Everything is made node by node: nothing that arrives is read as HTML.
  const NAMED = { backslash: "\\" };
  const NAMES = /^(?:arc(?:sin|cos|tan)|(?:sin|cos|tan)h?|cot|sec|csc|log|ln|lim|max|min|gcd|mod|det|exp)$/;
  const LIMITS = "∑∏⋃⋂", LARGE = "∑∏⋃⋂∫∬∮", OPENING = "([{⟨⌊⌈", CLOSING = ")]}⟩⌋⌉";
  const SIGNS = "+−×·÷±∓∗∘•∪∩∧∨∖=<>≤≥≠≈≡≅∼∝→←↔⇒⇔⇌∈∉⊂⊆⊥∥∣:∴∵,;!′°∠△∀∃¬∂∇";

  function math(name, children = [], set = {}) {
    const node = document.createElementNS("http://www.w3.org/1998/Math/MathML", name);
    for (const [key, value] of Object.entries(set)) node.setAttribute(key, value);
    if (typeof children === "string") node.textContent = children; else node.append(...children);
    return node;
  }

  function formula(source) {
    const tokens = source.match(/\\(?:[A-Za-z]+|[^])|\s+|[0-9]+(?:[.,][0-9]+)*|[^]/gu) || [];
    let at = 0, deep = 0;
    const row = (nodes) => (nodes.length === 1 ? nodes[0] : math("mrow", nodes));
    const until = (...ends) => {
      const nodes = [];
      let last = "";
      const open = [];                       // where the brackets that wait for their partner stand
      const paired = (token) => {            // (…) becomes one thing: both grow with it, and a power belongs to all of it
        const first = open.pop();
        nodes.push(math("mo", token, { form: "postfix", stretchy: "true", fence: "true" }));
        nodes.push(math("mrow", nodes.splice(first)));
      };
      const starts = (token) => {
        open.push(nodes.length);
        nodes.push(math("mo", token, { form: "prefix", stretchy: "true", fence: "true" }));
      };
      deep += 1;
      while (at < tokens.length && !ends.includes(tokens[at]) && deep < 40) {
        const token = tokens[at];
        at += 1;
        if (/^\s+$/.test(token) || token === "}" || token === "&") continue;
        if (token === "^" || token === "_") {
          const base = nodes.pop() || math("mrow");
          const first = group();
          const other = tokens[at] === (token === "^" ? "_" : "^") ? (at += 1, group()) : null;
          const [low, high] = token === "_" ? [first, other] : [other, first];
          const under = LIMITS.includes(last) && last !== "" || ["lim", "max", "min"].includes(last);
          const parts = [base, low, high].filter(Boolean);
          nodes.push(math(low && high ? (under ? "munderover" : "msubsup") : low ? (under ? "munder" : "msub") : (under ? "mover" : "msup"), parts));
          if (NAMES.test(last)) nodes.push(gap());
          last = "";
          continue;
        }
        last = token.length > 1 && token[0] === "\\" ? token.slice(1) : token;
        const waits = open.length && nodes[open[open.length - 1]].textContent;
        if (token === "{") { at -= 1; nodes.push(group()); }
        else if (OPENING.includes(last)) starts(last);
        else if (CLOSING.includes(last) && open.length && waits !== "|") paired(last);
        else if (last === "|") { if (waits === "|" && nodes.length > open[open.length - 1] + 1) paired("|"); else starts("|"); }
        else if (token[0] === "\\" && token.length > 1) {
          command(token.slice(1), nodes);
          if (NAMES.test(last) && !["^", "_"].includes(tokens[at + (/^\s+$/.test(tokens[at]) ? 1 : 0)])) nodes.push(gap());
        }
        else nodes.push(sign(token));
      }
      deep -= 1;
      return nodes;
    };
    const gap = () => math("mspace", [], { width: ".14em" });
    const sign = (token) => {
      if (OPENING.includes(token)) return math("mo", token, { form: "prefix", stretchy: "true" });
      if (CLOSING.includes(token)) return math("mo", token, { form: "postfix", stretchy: "true" });
      if (LARGE.includes(token)) return math("mo", token, { largeop: "true", movablelimits: "false" });
      return math(/^[0-9]/.test(token) ? "mn" : SIGNS.includes(token) ? "mo" : "mi", token);
    };
    const group = () => {
      if (tokens[at] !== "{") {
        const token = tokens[at];
        if (token === undefined || token === "}") return math("mrow");
        at += 1;
        if (/^[0-9]{2,}/.test(token)) { tokens.splice(at, 0, token.slice(1)); return sign(token[0]); }   // x^23 is x² and 3
        if (token[0] === "\\" && token.length > 1) { const nodes = []; command(token.slice(1), nodes); return row(nodes); }
        return sign(token);
      }
      at += 1;
      const nodes = until("}");
      at += 1;
      return row(nodes);
    };
    const words = () => {
      let text = "";
      if (tokens[at] !== "{") return text;
      for (at += 1; at < tokens.length && tokens[at] !== "}"; at += 1) text += tokens[at];
      at += 1;
      return text;
    };
    const command = (name, nodes) => {
      if (name === "frac") nodes.push(math("mfrac", [group(), group()]));
      else if (name === "sqrt") {
        let degree = null;
        if (tokens[at] === "[") { at += 1; degree = row(until("]")); at += 1; }
        nodes.push(degree ? math("mroot", [group(), degree]) : math("msqrt", [group()]));
      } else if (["vec", "overline", "hat"].includes(name)) {
        nodes.push(math("mover", [group(), math("mo", { vec: "→", overline: "‾", hat: "^" }[name], { stretchy: "true" })], { accent: "true" }));
      } else if (name === "text") nodes.push(math("mtext", words().replace(/ /g, "\u00a0")));
      else if (name === "begin") table(words(), nodes);
      else if (name === "end") words();
      else if (name === " ") nodes.push(math("mspace", [], { width: ".25em" }));
      else if (NAMES.test(name)) nodes.push(math("mi", name));
      else nodes.push(sign(NAMED[name] || name));
    };
    const table = (kind, nodes) => {
      const lines = [[]];
      while (at < tokens.length && lines.length < 13) {
        lines[lines.length - 1].push(math("mtd", until("&", "\\\\", "\\end")));
        const token = tokens[at];
        at += 1;
        if (token === "\\\\") lines.push([]);
        if (token === "\\end") { words(); break; }
      }
      const made = math("mtable", lines.map((cells) => math("mtr", cells)), kind === "cases" ? { class: "cases" } : {});
      nodes.push(kind === "cases" ? math("mrow", [math("mo", "{", { form: "prefix", stretchy: "true" }), made]) : made);
    };
    return math("math", [math("mrow", until())], { displaystyle: "true" });
  }

  // Words with their formulas, in place of a node's text.
  function write(node, text) {
    const parts = String(text ?? "").split(/\\\(([^]*?)\\\)/);
    node.replaceChildren(...parts.map((part, n) => (n % 2 ? formula(part) : document.createTextNode(part))));
    if (parts.length > 1) requestAnimationFrame(shrink);
  }

  // A formula cannot go on in the next line: one that is wider than its place is made smaller.
  function shrink() {
    for (const node of document.querySelectorAll("math")) {
      node.style.fontSize = "";
      const wide = node.getBoundingClientRect().width, room = node.parentElement.getBoundingClientRect().width;
      if (room > 0 && wide > room) node.style.fontSize = `${Math.max(.5, 1.1 * room / wide)}em`;
    }
  }
  window.addEventListener("resize", shrink);

  // How long the words are to the eye: a formula counts without its commands.
  const longness = (text) => text.replace(/\\\(([^]*?)\\\)/g, (_, inside) => inside.replace(/\\[A-Za-z]+|[{}]/g, "")).length;

  function choice(kind, label, index, tapped) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = kind;
    const letter = document.createElement("span");
    letter.className = "letter";
    letter.textContent = LETTERS[index];
    const text = document.createElement("span");
    write(text, label === LETTERS[index] ? "" : label);
    button.append(letter, text);
    button.addEventListener("click", () => tapped(index));
    return button;
  }

  // ----- a poll ------------------------------------------------------------------------------------
  const pickedKey = (code) => `shineup-pick-${code}`;

  async function openPoll(code) {
    let poll;
    try {
      poll = await call("poll_info", { p_code: code });
    } catch (_) {
      big({ title: say("offline"), retry: () => openPoll(code) });
      return;
    }
    if (!poll) { big({ title: say("missing"), retry: enter }); return; }
    if (!poll.open) { big({ title: say("closed") }); return; }
    write($("question"), poll.question);
    $("question").hidden = !poll.question;
    let picked = -1;
    try { picked = Number(sessionStorage.getItem(pickedKey(code)) ?? -1); } catch (_) { /* none */ }
    $("choices").replaceChildren(...poll.options.map((label, index) => {
      const button = choice("choice", label, index, (n) => vote(code, n));
      button.classList.toggle("picked", index === picked);
      return button;
    }));
    note("note", picked >= 0 ? say("sent") : "", "done");
    show("poll");
  }

  function note(id, text, kind = "") {
    $(id).textContent = text;
    $(id).className = `note ${kind}`;
  }

  async function vote(code, index) {
    const buttons = [...$("choices").children];
    buttons.forEach((b) => { b.disabled = true; });
    note("note", say("sending"));
    let accepted;
    try {
      accepted = await call("poll_vote", { p_code: code, p_voter: myself, p_choice: index });
    } catch (_) {
      buttons.forEach((b) => { b.disabled = false; });
      note("note", say("failed"), "bad");
      return;
    }
    if (!accepted) { big({ title: say("closed") }); return; }
    try { sessionStorage.setItem(pickedKey(code), String(index)); } catch (_) { /* fine */ }
    buttons.forEach((b, i) => { b.disabled = false; b.classList.toggle("picked", i === index); });
    note("note", say("sent"), "done");
    buzz(30);
  }

  // ----- a contest ---------------------------------------------------------------------------------
  let code = "";
  let me = null;                              // what the server last said
  let starts = 0;                             // when the question's answers open, on this phone's clock
  let ends = Infinity;
  let picked = null;                          // {q, choice, sent}: a number, several, or the words typed
  let marked = [];                            // tapped so far where several are right; sent by the button or when the time is up
  let built = 0;                              // the question whose tiles are on the page
  let next = 0;
  let missed = 0;
  let asking = false;
  let celebrated = 0;
  let phaseAt = -Infinity;                    // since when the board shows what it shows, as far as this phone saw
  const BOARD_MS = 2700, PODIUM_MS = 4400;    // until the board has told the places: the phone does not give them away
  let cheered = false;
  let renaming = false;                       // correcting the name, before the first question

  async function refresh() {
    clearTimeout(next);
    if (asking || !code) return;
    asking = true;
    const began = performance.now();
    let news;
    try {
      news = await call("contest_me", { p_code: code, p_token: myself });
      missed = 0;
    } catch (_) {
      missed += 1;
    }
    asking = false;
    if (news !== undefined) receive(news, (began + performance.now()) / 2);
    else if (missed >= 3) {
      if (!me) { big({ title: say("offline"), retry: refresh }); return; }
      if (!$("ask").hidden) note("askNote", say("offline"), "bad"); else big({ title: say("offline"), text: say("sending") });
    }
    if (code && !document.hidden) next = setTimeout(refresh, missed ? 1500 : (me && me.wait) || 1000);
  }

  function receive(news, at) {
    if (!news) {                              // no such contest, or it was deleted with the show's end
      const had = me;
      const known = had && had.joined;
      if (known && had.phase === "end") { phaseAt = -Infinity; draw(); }
      stop();
      if (known && had.phase === "end") return;            // the last place stays on the phone
      big(known ? { title: say("over") } : { title: say("missing"), retry: enter });
      return;
    }
    news.was = !!(me && me.joined);
    if (!news.was) phaseAt = -Infinity;
    else if (me.phase !== news.phase) phaseAt = performance.now();
    me = news;
    if (!news.joined) {
      renaming = false;
      $("who").hidden = $("points").hidden = $("team").hidden = true;
      if (news.full) { big({ title: say("full"), retry: refresh }); return; }
      const out = me.was;                     // the presenter took this name out
      if ($("name").hidden || out) askName(out ? "" : kept.get("shineup-name"), out ? say("removed") : "");
      return;
    }
    $("who").textContent = news.name;
    $("points").textContent = say("points", figure(news.score));
    $("who").hidden = $("points").hidden = false;
    if (news.phase === "question") {
      if (!picked || picked.q !== news.q) picked = news.picked === null ? null : { q: news.q, choice: news.picked, sent: true };
      starts = at + news.starts_in;
      ends = news.seconds ? starts + news.seconds * 1000 : Infinity;
    }
    draw();
  }

  function stop() {
    clearTimeout(next);
    code = "";
    me = null;
  }

  function askName(value, text) {
    $("nameInput").value = value;
    note("nameNote", text, "bad");
    show("name");
    $("nameInput").focus();
  }

  function rename() {
    renaming = true;
    askName(me.name, "");
    $("nameInput").select();
  }

  // The team: a chip beside the name, and until the first question a row to choose from.
  let chosenTeam = null;                      // tapped, and not yet told by the server
  const myTeam = () => (chosenTeam === null ? me && me.team : chosenTeam);

  function drawTeams(count) {
    $("teams").hidden = !count;
    if (!count) return;
    $("teamRow").className = count === 2 || count === 4 ? "two" : "";
    $("teamRow").replaceChildren(...TEXTS[language].teamNames.slice(0, count).map((name, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `team t${index}`;
      button.textContent = name;
      button.setAttribute("aria-pressed", String(index === myTeam()));
      button.addEventListener("click", () => changeTeam(index));
      return button;
    }));
  }

  async function changeTeam(index) {
    if (chosenTeam !== null || index === me.team) return;
    chosenTeam = index;
    draw();
    try { await call("contest_team", { p_code: code, p_token: myself, p_team: index }); buzz(30); } catch (_) { /* the next news shows the old one */ }
    try { const news = await call("contest_me", { p_code: code, p_token: myself }); chosenTeam = null; receive(news, performance.now()); }
    catch (_) { chosenTeam = null; draw(); }
  }

  // The place is told when the board has told it; until then the page is drawn again at that moment.
  let revealing = 0;
  function told(wait) {
    const left = phaseAt + wait - performance.now();
    clearTimeout(revealing);
    if (left > 0) revealing = setTimeout(draw, left + 20);
    return left <= 0;
  }

  function cheer(place) {
    if (!cheered && place === 1 && me.score) buzz([60, 60, 60, 60, 240]);
    cheered = true;
  }

  function draw() {
    const team = me && me.joined && Number.isInteger(myTeam()) ? myTeam() : null;
    $("team").hidden = team === null;
    if (team !== null) { $("team").textContent = TEXTS[language].teamNames[team]; $("team").className = `team t${team}`; }
    if (!me || !me.joined) return;
    if (me.phase !== "lobby") renaming = false;
    if (renaming) return;
    if (me.phase === "lobby") {
      big({ mark: line(TICK), kind: "right", title: say("joined"), text: say("look"), retry: rename, action: "rename",
            teams: me.locked ? 0 : me.teams || 0 });
    }
    else if (me.phase === "question") drawQuestion();
    else if (me.phase === "end" && !told(PODIUM_MS)) big({ title: say("look") });
    else if (me.phase === "end" && Number.isInteger(me.team)) {
      cheer(me.team_place);
      big({ mark: figure(me.team_place), kind: me.team_place <= 3 ? `p${me.team_place}` : "", title: say("teamPlace", me.team_place, me.team_total),
            text: `${say("place", me.place, me.total)}\n${say("points", figure(me.score))}\n${say("hits", me.hits, me.q)}` });
    } else if (me.phase === "end") {
      cheer(me.place);
      big({ mark: figure(me.place), kind: me.place <= 3 ? `p${me.place}` : "", title: say("place", me.place, me.total),
            text: `${say("points", figure(me.score))}\n${say("hits", me.hits, me.q)}` });
    } else drawResult();
  }

  function drawResult() {
    const answered = me.picked !== null;
    const partly = !me.right && me.share > 0;
    const lines = [];
    if (me.right || partly) lines.push(`+${figure(me.gain)}`);
    if (!me.right && me.answer) lines.push(say("answer", me.answer));
    if (me.right && me.streak >= 3) lines.push(say("row", me.streak));
    const team = Number.isInteger(me.team);
    if (me.phase === "board" && told(BOARD_MS)) {
      lines.push(say("place", me.place, me.total));
      if (team) lines.push(say("teamPlace", me.team_place, me.team_total));
    } else if (team && me.q > 0) lines.push(`${say("team")}: +${figure(me.team_gain)}`);
    if (celebrated !== me.q) { celebrated = me.q; buzz(me.right || partly ? [40, 60, 40] : 120); }
    big({ mark: line(me.right || partly ? TICK : CROSS), kind: me.right ? "right" : partly ? "part" : "wrong",
          title: say(me.right ? "right" : partly ? "part" : answered ? "wrong" : "none"), text: lines.join("\n") });
  }

  // An order of its own for this phone and this question, the same when the page is opened again.
  function order(count) {
    const places = Array.from({ length: count }, (_, index) => index);
    if (!me.shuffled) return places;
    let seed = 2166136261;
    for (const sign of `${myself}${code}${me.q}`) seed = Math.imul(seed ^ sign.charCodeAt(0), 16777619);
    for (let last = count - 1; last > 0; last -= 1) {
      seed = Math.imul(seed ^ (seed >>> 15), 2246822507) + 0x9e3779b9 | 0;
      const other = ((seed ^ (seed >>> 13)) >>> 0) % (last + 1);
      [places[last], places[other]] = [places[other], places[last]];
    }
    return places;
  }

  function buildQuestion() {
    built = me.q;
    marked = [];
    const typed = me.kind === "typed";
    write($("askQuestion"), me.question);
    $("ask").classList.toggle("many", me.options.length > 4 || longness(me.question) + longness(me.options.join("")) > 200);
    $("askHint").textContent = me.kind === "many" ? say("several") : "";
    $("askHint").hidden = me.kind !== "many";
    $("tiles").hidden = typed;
    $("tiles").classList.toggle("plain", !!me.shuffled);
    $("tiles").replaceChildren(...order(me.options.length).map((index) => {
      const tile = choice("tile", me.options[index], index, me.kind === "many" ? mark : answer);
      tile.dataset.index = index;
      if (me.shuffled) write(tile.lastChild, me.options[index]);
      if (me.kind === "many") tile.append(line(TICK));
      return tile;
    }));
    $("typed").hidden = !typed;
    $("typed").value = "";
    $("sendAnswer").hidden = !typed && me.kind !== "many";
    buzz(20);
  }

  function mark(index) {
    if (performance.now() >= ends) return;
    marked = marked.includes(index) ? marked.filter((one) => one !== index) : [...marked, index].sort();
    draw();
  }

  // What is ready to be sent where a button sends it; null when there is nothing yet.
  function prepared() {
    if (me.kind === "many") return marked.length ? marked : null;
    return $("typed").value.replace(/\s+/g, " ").trim() || null;
  }

  function drawQuestion() {
    const now = performance.now();
    if (now < starts) {
      const left = Math.ceil((starts - now) / 1000);
      big({ mark: left <= 3 ? String(left) : null, title: say("ready"), text: me.question });
      return;
    }
    const fresh = built !== me.q;
    if (fresh) buildQuestion();
    const over = now >= ends;
    const byButton = me.kind === "many" || me.kind === "typed";
    if (over && byButton && now < ends + 900 && !(picked && picked.q === me.q) && prepared() !== null) { answer(prepared()); return; }
    const mine = picked && picked.q === me.q ? picked : null;
    const taken = mine ? [].concat(mine.choice) : marked;
    [...$("tiles").children].forEach((tile) => {
      const on = taken.includes(Number(tile.dataset.index));
      tile.disabled = over || !!mine;
      tile.classList.toggle("picked", on);
      if (me.kind === "many") tile.setAttribute("aria-pressed", String(on));
    });
    if (me.kind === "typed") {
      if (mine) $("typed").value = mine.choice;
      $("typed").disabled = over || !!mine;
    }
    $("sendAnswer").disabled = over || !!mine || !byButton || prepared() === null;
    $("tiles").classList.toggle("locked", over || !!mine);
    $("time").hidden = !me.seconds;
    if (me.seconds) {
      const left = Math.max(0, ends - now) / (me.seconds * 1000);
      $("timeLeft").style.transform = `scaleX(${left})`;
      $("time").classList.toggle("hurry", ends - now <= 5000);
    }
    if (mine) note("askNote", say(mine.sent ? "got" : "sending"), mine.sent ? "done" : "");
    else if (over) note("askNote", say("late"));
    else if ($("ask").hidden) note("askNote", "");
    show("ask");
    if (fresh && me.kind === "typed" && !mine) $("typed").focus();
  }

  async function answer(given) {
    // What was marked or typed when the time ran out is still taken for a moment.
    if (!me || picked && picked.q === me.q || performance.now() >= ends + (typeof given === "number" ? 0 : 900)) return;
    const mine = picked = { q: me.q, choice: given, sent: false };
    draw();
    let result = null;
    for (let attempt = 0; attempt < 3 && result === null; attempt += 1) {
      try {
        result = await call("contest_answer", { p_code: code, p_token: myself, p_q: mine.q, p_choice: given });
      } catch (_) { /* once more */ }
    }
    if (picked !== mine) return;
    if (result === "ok") { mine.sent = true; buzz(30); } else picked = null;
    draw();
    if (result === null) note("askNote", say("failed"), "bad");
    else if (result === "late") note("askNote", say("late"));
  }

  $("askForm").addEventListener("submit", (event) => {
    event.preventDefault();
    if (me && prepared() !== null) { $("typed").blur(); answer(prepared()); }
  });
  $("typed").addEventListener("input", () => { if (me && me.phase === "question") draw(); });

  // The countdown and the time bar move between two answers of the server.
  setInterval(() => { if (me && me.joined && me.phase === "question" && !document.hidden) draw(); }, 100);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && code) { stayOn(); refresh(); } });
  // The browser lets the screen go dark again each time the page was left.
  function stayOn() {
    if (navigator.wakeLock) navigator.wakeLock.request("screen").catch(() => {});
  }

  $("nameForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const name = $("nameInput").value.replace(/\s+/g, " ").trim();
    if (!name) { note("nameNote", say("badName"), "bad"); $("nameInput").focus(); return; }
    $("nameJoin").disabled = true;
    let result = "";
    try { result = await call("contest_join", { p_code: code, p_token: myself, p_name: name }); } catch (_) { /* below */ }
    $("nameJoin").disabled = false;
    if (result === "ok") {
      kept.set("shineup-name", name);
      $("nameInput").blur();
      renaming = false;
      stayOn();
      refresh();
    } else if (result === "gone") big({ title: say("over") });
    else note("nameNote", say({ taken: "taken", full: "full", bad: "badName", removed: "removed" }[result] || "failed"), "bad");
  });

  // ----- the code ----------------------------------------------------------------------------------
  function enter() {
    stop();
    history.replaceState(null, "", "./");
    show("enter");
    $("codeInput").focus();
  }

  function open(digits) {
    if (digits.length === 6) openPoll(digits);
    else if (digits.length === 5) { code = digits; stayOn(); refresh(); }
    else return false;
    return true;
  }

  $("codeForm").addEventListener("submit", (event) => {
    event.preventDefault();
    const digits = $("codeInput").value.replace(/\D/g, "");
    const known = open(digits);
    note("codeNote", known ? "" : say("missing"), "bad");
    if (known) { $("codeInput").blur(); history.replaceState(null, "", `?c=${digits}`); } else $("codeInput").focus();
  });

  if (!open((new URLSearchParams(location.search).get("c") || "").replace(/\D/g, ""))) enter();
})();
