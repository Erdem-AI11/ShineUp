// Shine Up photo search. POST {q, lang, page} -> {photos: [...], more}.
// Asks Pixabay with the key kept here (secret PIXABAY_KEY), always with its filter for all ages. Answers are kept 24 hours.
import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2";

const SERVICE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const admin = createClient(Deno.env.get("SUPABASE_URL")!, SERVICE);
const LANGS = new Set(["en", "tr", "de", "fr", "es", "it", "pt", "nl", "ru", "pl", "id"]);
const PER_PAGE = 30, MOST = 500;
// The web version asks from a browser, which wants to be told that its page may. The desktop app does not look at these.
const PAGE = { "Access-Control-Allow-Origin": "https://erdem-ai11.github.io", "Access-Control-Allow-Methods": "POST",
  "Access-Control-Allow-Headers": "apikey, content-type", "Access-Control-Max-Age": "86400" };

function reply(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...PAGE } });
}

async function oneWay(address: string) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`shineup-photos:${SERVICE}:${address}`));
  return Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, "0")).join("");
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: PAGE });
  if (req.method !== "POST") return reply({ error: "method" }, 405);
  let asked: Record<string, unknown> = {};
  try { asked = (await req.json()) ?? {}; } catch { return reply({ error: "body" }, 400); }
  // Pixabay has no Azerbaijani; Turkish is the closest it knows.
  const wanted = String(asked.lang ?? "en") === "az" ? "tr" : String(asked.lang ?? "en");
  const lang = LANGS.has(wanted) ? wanted : "en";
  const q = String(asked.q ?? "").toLocaleLowerCase(lang).replace(/\s+/g, " ").trim().slice(0, 100);
  const page = Math.min(Math.max(Math.trunc(Number(asked.page)) || 1, 1), Math.ceil(MOST / PER_PAGE));
  const key = Deno.env.get("PIXABAY_KEY")?.trim();
  if (!key) return reply({ error: "closed" }, 503);

  const question = `${q ? lang : ""}|${page}|${q}`;
  const address = (req.headers.get("cf-connecting-ip") || req.headers.get("x-forwarded-for") || "unknown").split(",")[0].trim();
  const { data: known, error } = await admin.rpc("photo_known", { p_question: question, p_asker: await oneWay(address) });
  if (error) return reply({ error: "busy" }, 503);
  if (known?.answer) return reply(known.answer);
  if (known?.busy) return reply({ error: "busy" }, 429);

  const ask = new URLSearchParams({ key, lang, page: String(page), per_page: String(PER_PAGE), image_type: "photo",
    safesearch: "true", order: "popular", ...(q ? { q } : { editors_choice: "true" }) });
  let found;
  try {
    const answer = await fetch(`https://pixabay.com/api/?${ask}`, { signal: AbortSignal.timeout(8000) });
    if (!answer.ok) return reply({ error: "busy" }, answer.status === 429 ? 429 : 502);
    found = await answer.json();
  } catch { return reply({ error: "busy" }, 502); }
  // deno-lint-ignore no-explicit-any
  const photos = (found.hits ?? []).map((h: any) => ({ id: h.id, by: h.user, page: h.pageURL, tags: h.tags,
    w: h.webformatWidth, h: h.webformatHeight, tiny: h.previewURL,
    small: String(h.webformatURL).replace("_640.", "_340."), large: h.largeImageURL }));
  const result = { photos, more: page * PER_PAGE < Math.min(found.totalHits ?? 0, MOST) };
  await admin.rpc("photo_keep", { p_question: question, p_answer: result });
  return reply(result);
});
