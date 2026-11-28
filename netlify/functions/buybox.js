/**
 * buybox.js — receives a buy-box submission from the investor landing page
 * and writes it to the Notion Investors database.
 *
 * Deploy target: Netlify Functions (default). The handler is plain fetch, so
 * the same body works on Cloudflare Workers with a thin export wrapper — see
 * the note at the bottom.
 *
 * REQUIRED environment variables (set in the host dashboard, never in code):
 *   NOTION_TOKEN          Internal integration secret (starts "ntn_" or "secret_")
 *   NOTION_INVESTORS_DB   Database ID of the Investors table
 *   ALLOWED_ORIGIN        Exact origin of the landing page, e.g.
 *                         https://camslo.github.io   (no trailing slash)
 *
 * OPTIONAL:
 *   CRM_PARSE_EMAIL       Market Leader lead-parse address
 *   RESEND_API_KEY        Only needed if CRM_PARSE_EMAIL is set
 */

const NOTION_VERSION = "2022-06-28";

/* ── helpers ─────────────────────────────────────────────────────── */

const cors = (origin) => ({
  "Access-Control-Allow-Origin": origin,
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
  "Content-Type": "application/json",
});

const reply = (status, body, origin) => ({
  statusCode: status,
  headers: cors(origin),
  body: JSON.stringify(body),
});

/** Notion rejects rich_text over 2000 chars, so clamp before sending. */
const text = (v) => [{ text: { content: String(v ?? "").slice(0, 2000) } }];

/** "150000", "$150,000", " 150k " → 150000 | null */
const money = (v) => {
  if (v === undefined || v === null || v === "") return null;
  let s = String(v).trim().toLowerCase().replace(/[$,\s]/g, "");
  let mult = 1;
  if (s.endsWith("k")) { mult = 1e3; s = s.slice(0, -1); }
  else if (s.endsWith("m")) { mult = 1e6; s = s.slice(0, -1); }
  const n = parseFloat(s);
  return Number.isFinite(n) ? n * mult : null;
};

const multi = (arr) =>
  (Array.isArray(arr) ? arr : [])
    .filter(Boolean)
    /* Notion treats a comma as a delimiter in multi_select option names. */
    .map((name) => ({ name: String(name).replace(/,/g, " ").slice(0, 100) }));

const looksLikeEmail = (s) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(String(s || "").trim());

/* ── handler ─────────────────────────────────────────────────────── */

export const handler = async (event) => {
  const allowed = process.env.ALLOWED_ORIGIN || "*";

  if (event.httpMethod === "OPTIONS") return reply(204, {}, allowed);
  if (event.httpMethod !== "POST") return reply(405, { error: "Method not allowed" }, allowed);

  /* Reject cross-origin posts from anywhere but the landing page. */
  const origin = event.headers?.origin || event.headers?.Origin;
  if (allowed !== "*" && origin && origin !== allowed) {
    return reply(403, { error: "Origin not allowed" }, allowed);
  }

  let d;
  try {
    d = JSON.parse(event.body || "{}");
  } catch {
    return reply(400, { error: "Malformed JSON" }, allowed);
  }

  /* Honeypot — bots fill hidden fields, humans never see them. */
  if (d.website) return reply(200, { ok: true }, allowed);

  const name = String(d.name || "").trim();
  const email = String(d.email || "").trim();

  if (!name || !email) return reply(400, { error: "Name and email are required." }, allowed);
  if (!looksLikeEmail(email)) return reply(400, { error: "That email doesn't look valid." }, allowed);

  /* TCPA: no consent, no record. Do not soften this. */
  if (d.consent !== true) {
    return reply(400, { error: "Consent is required before we can contact you." }, allowed);
  }

  const token = process.env.NOTION_TOKEN;
  const dbId = process.env.NOTION_INVESTORS_DB;
  if (!token || !dbId) {
    console.error("Missing NOTION_TOKEN or NOTION_INVESTORS_DB");
    return reply(500, { error: "Server not configured." }, allowed);
  }

  const now = new Date().toISOString();

  /* Property names must match the Investors table exactly. If you renamed a
     column in Notion, rename it here too — Notion errors on unknown keys. */
  const properties = {
    "Name":          { title: text(name) },
    "Email":         { email },
    "Stage":         { status: { name: "New lead" } },
    "Consent given": { checkbox: true },
    "Consent date":  { date: { start: now } },
    "Source":        { select: { name: "Landing page" } },
  };

  if (d.phone)      properties["Phone"]        = { phone_number: String(d.phone).slice(0, 40) };
  if (d.objective)  properties["Objective"]    = { select: { name: String(d.objective).slice(0, 100) } };
  if (d.notes)      properties["Notes"]        = { rich_text: text(d.notes) };

  const floor = money(d.priceMin);
  const ceil  = money(d.priceMax);
  if (floor !== null) properties["Price floor"]   = { number: floor };
  if (ceil  !== null) properties["Price ceiling"] = { number: ceil };

  if (d.assetTypes?.length) properties["Asset types"] = { multi_select: multi(d.assetTypes) };
  if (d.counties?.length)   properties["Counties"]    = { multi_select: multi(d.counties) };

  /* ── write to Notion ── */
  let pageUrl = null;
  try {
    const res = await fetch("https://api.notion.com/v1/pages", {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${token}`,
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ parent: { database_id: dbId }, properties }),
    });

    const out = await res.json();

    if (!res.ok) {
      /* Log the full Notion error — its `message` names the offending property. */
      console.error("Notion write failed:", res.status, JSON.stringify(out));
      return reply(502, {
        error: "Couldn't save your submission. Please email cameron_sloan@outlook.com directly.",
      }, allowed);
    }
    pageUrl = out.url || null;
  } catch (err) {
    console.error("Notion request threw:", err);
    return reply(502, {
      error: "Couldn't reach the database. Please email cameron_sloan@outlook.com directly.",
    }, allowed);
  }

  /* ── optional CRM mirror ──
     Fire-and-forget. A CRM failure must never fail the submission — the lead
     is already safely in Notion by this point. */
  const crm = process.env.CRM_PARSE_EMAIL;
  if (crm && process.env.RESEND_API_KEY) {
    const lines = [
      `Name: ${name}`,
      `Email: ${email}`,
      `Phone: ${d.phone || "-"}`,
      `Objective: ${d.objective || "-"}`,
      `Price band: ${d.priceMin || "?"} to ${d.priceMax || "?"}`,
      `Asset types: ${(d.assetTypes || []).join(", ") || "-"}`,
      `Counties: ${(d.counties || []).join(", ") || "-"}`,
      `Notes: ${d.notes || "-"}`,
      `Consent: yes (${now})`,
      `Source: investor landing page`,
    ].join("\n");

    try {
      await fetch("https://api.resend.com/emails", {
        method: "POST",
        headers: {
          "Authorization": `Bearer ${process.env.RESEND_API_KEY}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          from: "leads@yourdomain.com",       // must be a verified sending domain
          to: [crm],
          subject: `New investor buy box — ${name}`,
          text: lines,
        }),
      });
    } catch (err) {
      console.error("CRM mirror failed (lead is still saved):", err);
    }
  }

  return reply(200, { ok: true, page: pageUrl }, allowed);
};

/* ── Cloudflare Workers variant ───────────────────────────────────
   Workers pass a Request, not a Netlify event. Wrap it:

     export default {
       async fetch(request, env) {
         Object.assign(process.env ??= {}, env);
         const res = await handler({
           httpMethod: request.method,
           headers: Object.fromEntries(request.headers),
           body: await request.text(),
         });
         return new Response(res.body, { status: res.statusCode, headers: res.headers });
       }
     };

   Everything above this comment stays byte-for-byte identical.
   ───────────────────────────────────────────────────────────────── */
