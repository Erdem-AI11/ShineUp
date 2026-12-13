// Shine Up live poll: the page a phone opens from the QR code on a slide.
// The code comes in the address (?c=123456) or is typed; the vote is anonymous: a random id
// kept on this phone lets the person change their answer while the poll is open.
(() => {
  "use strict";
  const API = "https://fiykzrspqpibppsijkvk.supabase.co/rest/v1/rpc/";
  const KEY = "sb_publishable_wIQdfLv8dTfVJxAgIZrRGw_QO9HQ2hA";
  const LETTERS = "ABCDEF";

  const turkish = (navigator.language || "").toLowerCase().startsWith("tr");
  const TEXT = turkish ? {
    enterTitle: "Kodu gir", enterHint: "Ekrandaki 6 haneli kodu yaz.", join: "Katıl", retry: "Tekrar dene",
    privacy: "Oyun isimsizdir: adın ya da hesabın istenmez.",
    privacyLink: "Gizlilik",
    sent: "Oyun alındı ✓ İstersen değiştirebilirsin.", sending: "Gönderiliyor…",
    closed: "Oylama kapandı", closedText: "Bu ankete artık oy verilemiyor.",
    missing: "Anket bulunamadı", missingText: "Kodu kontrol edip tekrar dene.",
    offline: "Bağlantı yok", offlineText: "İnternet bağlantını kontrol edip tekrar dene.",
    failed: "Oy gönderilemedi. Tekrar dokun.", title: "Shine Up · Oy ver",
  } : {
    enterTitle: "Enter the code", enterHint: "Type the 6-digit code shown on the screen.", join: "Join", retry: "Try again",
    privacy: "Your vote is anonymous: no name or account is asked for.",
    privacyLink: "Privacy",
    sent: "Vote received ✓ You can still change it.", sending: "Sending…",
    closed: "Voting has closed", closedText: "This poll no longer takes votes.",
    missing: "Poll not found", missingText: "Check the code and try again.",
    offline: "No connection", offlineText: "Check your internet connection and try again.",
    failed: "The vote was not sent. Tap again.", title: "Shine Up · Vote",
  };
  document.documentElement.lang = turkish ? "tr" : "en";
  document.title = TEXT.title;
  document.querySelectorAll("[data-text]").forEach((node) => { node.textContent = TEXT[node.dataset.text]; });

  const $ = (id) => document.getElementById(id);
  const show = (id) => ["enter", "poll", "message"].forEach((name) => { $(name).hidden = name !== id; });

  function voterId() {
    let id = "";
    try { id = localStorage.getItem("shineup-voter") || ""; } catch (_) { /* private mode */ }
    if (id.length < 8) {
      id = (crypto.randomUUID ? crypto.randomUUID() : Array.from(crypto.getRandomValues(new Uint8Array(16)),
        (b) => b.toString(16).padStart(2, "0")).join(""));
      try { localStorage.setItem("shineup-voter", id); } catch (_) { /* kept for this visit only */ }
    }
    return id;
  }

  async function call(name, body) {
    const response = await fetch(API + name, {
      method: "POST",
      headers: { apikey: KEY, "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    });
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  }

  function message(title, text, retry) {
    $("messageTitle").textContent = title;
    $("messageText").textContent = text;
    $("retry").hidden = !retry;
    $("retry").onclick = retry || null;
    show("message");
  }

  const pickedKey = (code) => `shineup-pick-${code}`;

  async function open(code) {
    let poll;
    try {
      poll = await call("poll_info", { p_code: code });
    } catch (_) {
      message(TEXT.offline, TEXT.offlineText, () => open(code));
      return;
    }
    if (!poll) {
      message(TEXT.missing, TEXT.missingText, () => { history.replaceState(null, "", "./"); show("enter"); });
      return;
    }
    if (!poll.open) {
      message(TEXT.closed, TEXT.closedText);
      return;
    }
    $("question").textContent = poll.question || "";
    $("question").hidden = !poll.question;
    const list = $("choices");
    list.textContent = "";
    let picked = -1;
    try { picked = Number(sessionStorage.getItem(pickedKey(code)) ?? -1); } catch (_) { /* none */ }
    poll.options.forEach((label, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "choice" + (index === picked ? " picked" : "");
      const letter = document.createElement("span");
      letter.className = "letter";
      letter.textContent = LETTERS[index];
      const text = document.createElement("span");
      text.textContent = label;
      button.append(letter, text);
      button.addEventListener("click", () => vote(code, index));
      list.append(button);
    });
    $("note").textContent = picked >= 0 ? TEXT.sent : "";
    $("note").className = picked >= 0 ? "note done" : "note";
    show("poll");
  }

  async function vote(code, index) {
    const buttons = [...$("choices").children];
    buttons.forEach((b) => { b.disabled = true; });
    $("note").className = "note";
    $("note").textContent = TEXT.sending;
    let accepted = false;
    try {
      accepted = await call("poll_vote", { p_code: code, p_voter: voterId(), p_choice: index });
    } catch (_) {
      buttons.forEach((b) => { b.disabled = false; });
      $("note").textContent = TEXT.failed;
      return;
    }
    if (!accepted) {
      message(TEXT.closed, TEXT.closedText);
      return;
    }
    try { sessionStorage.setItem(pickedKey(code), String(index)); } catch (_) { /* fine */ }
    buttons.forEach((b, i) => { b.disabled = false; b.classList.toggle("picked", i === index); });
    $("note").className = "note done";
    $("note").textContent = TEXT.sent;
    if (navigator.vibrate) navigator.vibrate(30);
  }

  $("codeForm").addEventListener("submit", (event) => {
    event.preventDefault();
    const code = $("codeInput").value.replace(/\D/g, "");
    if (code.length !== 6) { $("codeInput").focus(); return; }
    history.replaceState(null, "", `?c=${code}`);
    open(code);
  });

  const code = (new URLSearchParams(location.search).get("c") || "").replace(/\D/g, "");
  if (code.length === 6) open(code); else show("enter");
})();
