# Notion CRM, KPI Board & Firebase Wiring Guide

## Live Notion Workspace IDs (Connected)
- **Hub Page:** https://app.notion.com/p/4268ed7c9cc081179099f20722cceaa8
- **Commercial Investor CRM (`NOTION_INVESTORS_DB`):** `4268ed7c-9cc0-8129-80c0-c847202d8137`
- **Middle TN Deal Pipeline:** `4268ed7c-9cc0-8160-af5c-cd2f2d4c5a19`
- **Deal Sources & Watchlist:** `4268ed7c-9cc0-81fb-8f62-fcf4bf2a6eb1`
- **Content Log & Outlet KPI Tracker:** `4268ed7c-9cc0-816d-8969-d9d752bfa8d9`
- **Marketing KPI & Audience Impact Board:** https://app.notion.com/p/4268ed7c9cc081ebb157ca6c8f3a04bf

## Live Web Surfaces
- **GitHub Pages Deal Desk:** https://sloansuperservices.github.io/MidTN_REAL_ESTATE/
- **Custom Scout Bot Studio (GitHub Pages):** https://sloansuperservices.github.io/MidTN_REAL_ESTATE/studio/
- **Middle TN Real Estate Investor App (AI Studio):** https://ai.studio/apps/5a2c048a-6613-4e4b-96f8-7cd6ef6d4224

## Reusing Your Existing Firebase Project
1. Copy `bot-studio/.env.example` to `bot-studio/.env.local`.
2. Paste your Firebase Web App config (`VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, etc.).
3. Merge `bot-studio/firestore.rules` into your Firebase project's Firestore rules so each signed-in user owns `users/{uid}/bots` and `users/{uid}/runs`.
4. Run `npm --prefix bot-studio run build` — Vite compiles directly into `studio/` for instant zero-build GitHub Pages deployment.

## Brokerage & Contact Reference
- **Cameron Sloan**, TN Real Estate License #355570
- **EXIT Realty Bob Lamb & Associates** — 2630 Memorial Blvd, Murfreesboro, TN 37129
- **Phone:** 615-900-5609 | **Email:** cameron_sloan@outlook.com
