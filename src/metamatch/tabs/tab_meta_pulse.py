"""
MetaFlash section for the start screen (meta_pulse.py picks the cards), laid out like a magazine page: a featured story with a
12 month chart, a top 10 leaderboard beside it, and a grid of story cards underneath (a swipe strip
on phones). Pure HTML and CSS through st.html, so it renders in the page without an iframe.
st.html sanitizes inline <svg>, so charts go in as data URI background images like the sprites.
"""
import base64
from html import escape

import streamlit as st

from metamatch import config, meta_pulse, meta_trends

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

CSS = """
<style>
.mp-head { display:flex; align-items:flex-end; justify-content:space-between; gap:16px; margin:28px 2px 16px 2px;
  padding-bottom:14px; position:relative; }
.mp-head::after { content:""; position:absolute; left:0; right:0; bottom:0; height:1px;
  background:linear-gradient(90deg, rgba(0,212,255,0.7), rgba(0,255,204,0.25) 40%, transparent); }
.mp-kicker { font-size:0.7rem; font-weight:800; letter-spacing:2.4px; text-transform:uppercase; color:#00d4ff; }
.mp-title { font-weight:900; font-size:2.4rem; line-height:1.05; letter-spacing:-0.5px; white-space:nowrap; margin-top:2px;
  background:linear-gradient(90deg, #ffffff 0%, #9cf1ff 55%, #00ffcc 100%); -webkit-background-clip:text; background-clip:text;
  color:transparent; filter:drop-shadow(0 0 18px rgba(0,212,255,0.25)); }
.mp-tag { font-size:1rem; color:#aab3c5; margin-top:4px; }
.mp-sub { font-size:0.78rem; color:#8a93a6; text-align:right; line-height:1.5; }
.mp-sub b { color:#d6dbe6; font-weight:700; }
.mp-small { color:#ffd866; font-weight:700; cursor:help; }
.mp-live { display:inline-block; width:7px; height:7px; border-radius:50%; background:#5fd38d; margin-right:6px;
  box-shadow:0 0 8px #5fd38d; vertical-align:middle; }

.mp-mag { display:grid; grid-template-columns:minmax(0, 1.65fr) minmax(0, 1fr); gap:14px; margin-bottom:14px; }
.mp-panel { position:relative; border-radius:16px; padding:16px 18px; overflow:hidden;
  background:linear-gradient(135deg, rgba(255,255,255,0.05), rgba(255,255,255,0.015));
  border:1px solid rgba(255,255,255,0.07); }

/* Featured story */
.mp-feature { border-color:var(--tc55); box-shadow:0 0 30px -14px var(--tc), inset 0 0 40px -30px var(--tc); }
.mp-feature::before { content:""; position:absolute; inset:0; pointer-events:none;
  background:radial-gradient(circle at 12% 30%, var(--tc33) 0%, transparent 45%); }
.mp-f-top { position:relative; display:flex; gap:18px; align-items:center; }
.mp-f-sprite { width:128px; height:128px; flex-shrink:0; background-size:contain, contain; background-repeat:no-repeat;
  background-position:center; filter:drop-shadow(0 0 16px var(--tc88)); }
.mp-f-kicker { font-size:0.72rem; font-weight:700; letter-spacing:1.2px; text-transform:uppercase; color:#8a93a6; }
.mp-f-name { font-weight:900; font-size:2rem; line-height:1.1; color:#fff; margin-top:4px; }
.mp-f-headline { font-size:1.02rem; color:#d6dbe6; margin-top:4px; }
.mp-pills { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
.mp-pill { padding:5px 10px; border-radius:10px; background:rgba(0,0,0,0.25); border:1px solid rgba(255,255,255,0.07);
  font-size:0.78rem; color:#aab3c5; }
.mp-pill b { color:#fff; font-size:0.95rem; margin-right:4px; }
.mp-f-body { position:relative; display:grid; grid-template-columns:minmax(0, 1fr) 320px; gap:18px; margin-top:16px; align-items:end; }
.mp-f-set { font-size:0.85rem; color:#d6dbe6; min-width:0; }
.mp-f-set .mp-set { white-space:normal; font-size:0.85rem; }
.mp-f-set .mp-moves { flex-wrap:wrap; margin-top:8px; }
.mp-f-set .mp-move { font-size:0.75rem; padding:3px 8px; }
.mp-f-mates { display:flex; flex-wrap:wrap; gap:6px 12px; margin-top:12px; font-size:0.75rem; color:#8a93a6; align-items:center; }
.mp-f-mate { display:flex; align-items:center; gap:5px; color:#cfd6e4; }
.mp-chart { width:100%; max-width:320px; height:118px; background-repeat:no-repeat; background-size:contain;
  background-position:left center; }

/* Leaderboard */
.mp-board-title { font-weight:800; font-size:0.95rem; color:#fff; margin-bottom:8px; display:flex; justify-content:space-between; }
.mp-board-title span { font-weight:500; font-size:0.72rem; color:#8a93a6; }
.mp-row { display:grid; grid-template-columns:22px 30px minmax(0, 1fr) 44px 40px; align-items:center; gap:8px;
  padding:5px 4px; border-radius:8px; }
.mp-row:hover { background:rgba(255,255,255,0.04); }
.mp-row-rank { font-size:0.78rem; font-weight:800; color:#8a93a6; text-align:right; }
.mp-row:first-child .mp-row-rank { color:#ffd866; }
.mp-row-sprite { width:30px; height:30px; background-size:contain, contain; background-repeat:no-repeat; background-position:center; }
.mp-row-name { font-size:0.84rem; color:#e6eaf2; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-bar { height:4px; border-radius:4px; margin-top:4px; background:var(--tc); box-shadow:0 0 8px -2px var(--tc); opacity:0.85; }
.mp-row-usage { font-size:0.8rem; color:#fff; font-weight:700; text-align:right; }
/* The ranked ladder shows the usual item where usage would go, so that column gets room for the longest names */
.mp-row.rk { grid-template-columns:22px 30px minmax(0, 1fr) 30px 32px; }
.mp-row-icon { width:24px; height:24px; object-fit:contain; display:block; margin-left:auto; image-rendering:pixelated; }
.mp-row-item { display:inline-block; max-width:100%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
  font-size:0.74rem; font-weight:600; color:#aab3c5; vertical-align:middle; }
/* The ranked ladder's featured story: its usual stat point spread as six bars */
.mp-sp { padding:4px 2px; }
.mp-sp-nature { font-weight:800; font-size:1.05rem; color:#fff; margin-bottom:10px; display:flex; flex-wrap:wrap;
  align-items:baseline; gap:4px 10px; }
.mp-sp-nature span { font-weight:500; font-size:0.8rem; color:#aab3c5; }
.mp-sp-row { display:grid; grid-template-columns:34px minmax(0,1fr) 26px; align-items:center; gap:8px; margin:5px 0; }
.mp-sp-row span { font-size:0.74rem; font-weight:700; color:#8a93a6; letter-spacing:.3px; }
.mp-sp-row b { font-size:0.8rem; color:#e8ecf3; text-align:right; font-variant-numeric:tabular-nums; }
.mp-sp-track { height:8px; border-radius:999px; background:rgba(255,255,255,0.06); overflow:hidden; }
.mp-sp-track i { display:block; height:100%; border-radius:999px;
  background:linear-gradient(90deg, var(--tc88), var(--tc)); box-shadow:0 0 10px var(--tc55); }
.mp-credit { display:flex; justify-content:center; margin:26px 0 6px; }
.mp-credit > span { display:inline-flex; align-items:center; gap:8px; flex-wrap:wrap; justify-content:center; padding:5px 14px;
  border-radius:999px; font-size:0.72rem; color:#6f7b91; background:rgba(255,255,255,0.02); border:1px solid rgba(255,255,255,0.06); }
.mp-credit .k { font-weight:800; letter-spacing:0.12em; text-transform:uppercase; font-size:0.6rem; color:#8a93a6; }
.mp-credit a { color:#9cc7d6; text-decoration:none; font-weight:600; transition:color .15s ease; }
.mp-credit a:hover { color:#dff9ff; }
.mp-credit .dot { width:3px; height:3px; border-radius:50%; background:#4a5366; }
@media (max-width: 640px) { .mp-credit .dot { display:none; } .mp-credit > span { border-radius:16px; } }
.mp-trio-foot { display:flex; flex-wrap:wrap; gap:6px; margin-top:10px; }
.mp-tf { display:inline-flex; align-items:center; gap:5px; padding:3px 10px; border-radius:999px; font-size:0.72rem;
  color:#aab3c5; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.08); cursor:help; white-space:nowrap; }
.mp-tf b { color:#fff; font-weight:800; }
.mp-tf.lead { padding-left:4px; }
.mp-tf i { width:20px; height:20px; background-size:contain; background-repeat:no-repeat; background-position:center; }
.mp-row-move { font-size:0.72rem; font-weight:700; text-align:right; }

/* Story cards */
.mp-stories { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; }
.mp-card { position:relative; border-radius:14px; padding:10px 12px; min-width:0;
  background:linear-gradient(160deg, var(--tc1a), rgba(255,255,255,0.015) 55%);
  border:1px solid var(--tc44); box-shadow:0 0 18px -10px var(--tc), inset 0 0 24px -20px var(--tc);
  transition:transform .15s ease, box-shadow .15s ease; }
.mp-card:hover { transform:translateY(-3px); box-shadow:0 0 24px -6px var(--tc), inset 0 0 24px -16px var(--tc); }
.mp-top { display:flex; gap:12px; align-items:center; }
.mp-sprite { width:52px; height:52px; flex-shrink:0; background-size:contain, contain; background-repeat:no-repeat;
  background-position:center; filter:drop-shadow(0 0 8px var(--tc88)); }
.mp-mid { flex-grow:1; min-width:0; }
.mp-badge { display:inline-block; font-size:0.66rem; font-weight:700; letter-spacing:0.6px; text-transform:uppercase;
  padding:2px 8px; border-radius:999px; background:rgba(0,212,255,0.12); color:#7fe6ff; border:1px solid rgba(0,212,255,0.25); }
.mp-badge.riser { background:rgba(255,120,60,0.14); color:#ffb38a; border-color:rgba(255,120,60,0.3); }
.mp-badge.faller { background:rgba(150,160,180,0.12); color:#b8c0cf; border-color:rgba(150,160,180,0.25); }
.mp-badge.top { background:rgba(255,204,51,0.14); color:#ffd866; border-color:rgba(255,204,51,0.3); }
.mp-badge.newcomer { background:rgba(119,204,85,0.14); color:#a6e68a; border-color:rgba(119,204,85,0.3); }
.mp-badge.fastest { background:rgba(170,120,255,0.14); color:#cbb0ff; border-color:rgba(170,120,255,0.3); }
.mp-name { font-weight:800; font-size:1rem; color:#fff; margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-headline { font-size:0.78rem; color:#aab3c5; margin-top:1px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-stat { text-align:right; flex-shrink:0; }
.mp-usage { font-weight:800; font-size:1.15rem; color:#fff; }
.mp-rank { font-size:0.72rem; color:#8a93a6; white-space:nowrap; }
.mp-delta { font-size:0.75rem; font-weight:700; }
.mp-up { color:#5fd38d; } .mp-down { color:#ff7b7b; } .mp-flat { color:#8a93a6; }
.mp-set { font-size:0.76rem; color:#d6dbe6; margin-top:7px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-set span + span::before { content:'·'; margin:0 6px; color:#5a6375; }
.mp-moves { display:flex; flex-wrap:nowrap; gap:4px; margin-top:6px; overflow:hidden; }
.mp-move { white-space:nowrap; font-size:0.68rem; padding:2px 6px; border-radius:6px; background:rgba(255,255,255,0.06);
  border:1px solid rgba(255,255,255,0.08); color:#cfd6e4; }
.mp-foot { display:flex; justify-content:space-between; align-items:center; margin-top:6px; gap:8px; }
.mp-mates { display:flex; align-items:center; gap:4px; font-size:0.68rem; color:#8a93a6; min-width:0; }
.mp-mate { width:26px; height:26px; flex-shrink:0; border-radius:50%; background-color:rgba(255,255,255,0.06);
  border:1px solid rgba(255,255,255,0.08); background-size:contain, contain; background-repeat:no-repeat; background-position:center; }
.mp-spark { flex-shrink:0; background-repeat:no-repeat; }

/* Partner hover cards: open on hover or keyboard focus, anchored left so a panel edge never clips them */
.mp-mate-wrap { position:relative; display:inline-flex; align-items:center; gap:5px; outline:none; cursor:pointer; }
.mp-mate-wrap .mp-mate { transition:transform .15s ease, box-shadow .15s ease, border-color .15s ease; }
.mp-mate-wrap:hover .mp-mate, .mp-mate-wrap:focus .mp-mate, .mp-mate-wrap:focus-within .mp-mate { transform:scale(1.15);
  border-color:var(--pc); box-shadow:0 0 10px -2px var(--pc); }
.mp-tip { position:absolute; left:-6px; bottom:calc(100% + 10px); z-index:40; display:flex; gap:10px; align-items:center;
  width:max-content; min-width:180px; max-width:240px; padding:10px 12px; border-radius:12px;
  background:linear-gradient(160deg, color-mix(in srgb, var(--pc) 18%, #141a26), #141a26 60%);
  border:1px solid color-mix(in srgb, var(--pc) 55%, transparent);
  box-shadow:0 10px 28px rgba(0,0,0,0.55), 0 0 18px -6px var(--pc);
  opacity:0; visibility:hidden; transform:translateY(4px); pointer-events:none;
  transition:opacity .14s ease, transform .14s ease, visibility .14s; }
.mp-tip::after { content:""; position:absolute; left:14px; top:100%; border:6px solid transparent;
  border-top-color:color-mix(in srgb, var(--pc) 55%, transparent); }
.mp-mate-wrap:hover .mp-tip, .mp-mate-wrap:focus .mp-tip, .mp-mate-wrap:focus-within .mp-tip { opacity:1; visibility:visible;
  transform:translateY(0); }
/* List rows (Top 10, leads, top players): the sprite is the hover target, sized like the row sprite; the panel lets
   the card spill over its top edge */
.mp-list { overflow:visible; }
.mp-row .mp-mate, .mp-fav .mp-mate { width:30px; height:30px; border:none; background-color:transparent; }
.mp-row .mp-tip, .mp-fav .mp-tip { left:calc(100% + 8px); bottom:auto; top:50%; transform:translate(4px, -50%); }
.mp-row .mp-tip::after, .mp-fav .mp-tip::after { left:auto; right:100%; top:50%; transform:translateY(-50%);
  border-top-color:transparent; border-right-color:color-mix(in srgb, var(--pc) 55%, transparent); }
.mp-row .mp-mate-wrap:hover .mp-tip, .mp-row .mp-mate-wrap:focus .mp-tip, .mp-fav .mp-mate-wrap:hover .mp-tip,
.mp-fav .mp-mate-wrap:focus .mp-tip { transform:translate(0, -50%); }
/* Cards in the last grid column open their hover cards leftward so they never run off the section's edge */
.mp-stories .mp-card:nth-child(3n) .mp-tip { left:auto; right:-6px; }
.mp-stories .mp-card:nth-child(3n) .mp-tip::after { left:auto; right:14px; }
@media (max-width: 1050px) {
  .mp-stories .mp-card:nth-child(3n) .mp-tip { left:-6px; right:auto; }
  .mp-stories .mp-card:nth-child(3n) .mp-tip::after { left:14px; right:auto; }
  .mp-stories .mp-card:nth-child(2n) .mp-tip { left:auto; right:-6px; }
  .mp-stories .mp-card:nth-child(2n) .mp-tip::after { left:auto; right:14px; }
}
.mp-tip-sprite { width:48px; height:48px; flex-shrink:0; background-size:contain, contain; background-repeat:no-repeat;
  background-position:center; filter:drop-shadow(0 0 8px color-mix(in srgb, var(--pc) 60%, transparent)); }
.mp-tip-body { display:flex; flex-direction:column; gap:3px; min-width:0; }
.mp-tip-name { font-weight:800; font-size:0.88rem; color:#fff; white-space:nowrap; }
.mp-tip-types { display:flex; gap:4px; }
.mp-tip-type { font-size:0.6rem; font-weight:700; letter-spacing:0.4px; text-transform:uppercase; color:#fff;
  padding:1px 6px; border-radius:4px; text-shadow:0 1px 2px rgba(0,0,0,0.35); }
.mp-tip-line { font-size:0.72rem; color:#aab3c5; white-space:nowrap; }
.mp-tip-line b { color:#fff; }
@media (prefers-reduced-motion: reduce) { .mp-tip, .mp-mate-wrap .mp-mate { transition:none; } }

@media (max-width: 1050px) { .mp-stories { grid-template-columns:repeat(2, minmax(0, 1fr)); } }
@media (max-width: 900px) {
  .mp-mag { grid-template-columns:minmax(0, 1fr); }
  .mp-f-body { grid-template-columns:minmax(0, 1fr); }
  .mp-chart { width:100%; background-position:left center; }
}
@media (max-width: 640px) {
  .mp-head { flex-direction:column; align-items:flex-start; }
  .mp-sub { text-align:left; }
  .mp-title { font-size:1.9rem; white-space:normal; }
  .mp-f-top { flex-direction:column; align-items:flex-start; gap:8px; }
  .mp-f-sprite { width:88px; height:88px; }
  .mp-f-name { font-size:1.5rem; }
  .mp-stories { grid-template-columns:minmax(0, 1fr); }
  .mp-stories .mp-card .mp-tip { left:-6px; right:auto; }
  .mp-stories .mp-card .mp-tip::after { left:14px; right:auto; }
}
@media (prefers-reduced-motion: reduce) { .mp-card { transition:none; } .mp-card:hover { transform:none; } }

/* Rank path for months with no stored set */
.mp-path { display:flex; flex-wrap:wrap; gap:4px; }
.mp-step { display:flex; flex-direction:column; align-items:center; min-width:38px; padding:5px 5px; border-radius:10px;
  background:rgba(0,0,0,0.25); border:1px solid rgba(255,255,255,0.07); font-size:0.66rem; color:#8a93a6; text-transform:uppercase; letter-spacing:0.5px; }
.mp-step b { font-size:0.88rem; color:#fff; letter-spacing:0; text-transform:none; }
.mp-step.up { border-color:rgba(95,211,141,0.35); } .mp-step.up b { color:#5fd38d; }
.mp-step.down { border-color:rgba(255,123,123,0.3); } .mp-step.down b { color:#ff9b9b; }
.mp-step.off b { color:#5a6375; }

/* Section headings below the magazine */
.mp-sec { display:flex; align-items:flex-end; justify-content:space-between; gap:12px; margin:30px 2px 12px; }
.mp-sec-kicker { font-size:0.66rem; font-weight:800; letter-spacing:2px; text-transform:uppercase; color:#00d4ff; }
.mp-sec-title { font-weight:900; font-size:1.4rem; color:#fff; letter-spacing:-0.3px; margin-top:2px; }
.mp-sec-note { font-size:0.76rem; color:#8a93a6; text-align:right; max-width:46%; line-height:1.45; }
.mp-duo { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:14px; }
.mp-solo .mp-panel > div:last-child { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); column-gap:28px; }

/* Leads and top players' picks */
.mp-legend { display:flex; gap:12px; font-size:0.7rem; color:#8a93a6; font-weight:500; }
.mp-legend i { display:inline-block; width:10px; height:4px; border-radius:3px; margin-right:5px; vertical-align:middle; }
.mp-fav { display:grid; grid-template-columns:30px minmax(0, 1fr) auto; align-items:center; gap:10px; padding:4px 4px; border-radius:8px; }
.mp-fav:hover { background:rgba(255,255,255,0.04); }
.mp-fav-bars { display:flex; flex-direction:column; gap:2px; margin-top:3px; }
.mp-fav-bar { display:flex; align-items:center; gap:6px; font-size:0.68rem; color:#8a93a6; }
.mp-fav-bar span:first-child { height:5px; border-radius:4px; flex-shrink:0; }
.mp-fav-top span:first-child { background:var(--tc); box-shadow:0 0 8px -2px var(--tc); }
.mp-fav-wide span:first-child { background:rgba(170,180,200,0.35); }
.mp-fav-top { color:#e6eaf2; font-weight:700; }
.mp-gap { justify-self:end; font-size:0.8rem; font-weight:800; color:#5fd38d; padding:2px 8px; border-radius:999px;
  background:rgba(95,211,141,0.12); border:1px solid rgba(95,211,141,0.25); }

/* Set trends and rising cores */
.mp-grid3 { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; }
.mp-grid4 { display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:12px; }
.mp-trend { position:relative; border-radius:14px; padding:12px 14px; min-width:0;
  background:linear-gradient(160deg, var(--tc1a), rgba(255,255,255,0.015) 55%); border:1px solid var(--tc44);
  box-shadow:0 0 18px -12px var(--tc); transition:transform .15s ease, box-shadow .15s ease; }
.mp-trend:hover { transform:translateY(-3px); box-shadow:0 0 24px -8px var(--tc); }
.mp-trend-top { display:flex; gap:10px; align-items:center; }
.mp-trend .mp-sprite { width:46px; height:46px; }
.mp-cat { display:inline-block; font-size:0.62rem; font-weight:800; letter-spacing:0.8px; text-transform:uppercase;
  padding:2px 8px; border-radius:999px; border:1px solid; }
.mp-cat.items { color:#ffd866; background:rgba(255,204,51,0.12); border-color:rgba(255,204,51,0.28); }
.mp-cat.tera { color:#7fe6ff; background:rgba(0,212,255,0.12); border-color:rgba(0,212,255,0.28); }
.mp-cat.moves { color:#cbb0ff; background:rgba(170,120,255,0.12); border-color:rgba(170,120,255,0.28); }
.mp-cat.abilities { color:#a6e68a; background:rgba(119,204,85,0.12); border-color:rgba(119,204,85,0.28); }
.mp-option { display:flex; align-items:baseline; justify-content:space-between; gap:8px; margin-top:10px; }
.mp-option-name { font-weight:800; font-size:1.05rem; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-option-share { font-weight:900; font-size:1.3rem; color:#fff; flex-shrink:0; }
.mp-trend-foot { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-top:6px; }
.mp-trend-text { font-size:0.74rem; color:#aab3c5; min-width:0; }
.mp-duo-sprites { position:relative; width:84px; height:52px; flex-shrink:0; }
.mp-duo-sprites .mp-sprite { position:absolute; top:0; width:52px; height:52px; }
.mp-duo-sprites .mp-sprite + .mp-sprite { left:32px; }
.mp-core-names { font-weight:800; font-size:0.92rem; color:#fff; line-height:1.3; min-width:0; margin-top:8px; }
/* Popular trios: three sprites overlapping, a chip saying where the trio comes from */
.mp-trio-sprites { display:flex; align-items:center; }
.mp-trio-sprites .mp-sprite { width:52px; height:52px; margin-right:-12px; }
.mp-trio-chips { display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; }
.mp-trio-chip { position:relative; display:inline-flex; align-items:center; padding:3px 9px; border-radius:999px;
  font-size:0.72rem; font-weight:700; cursor:help; }
.mp-trio-chip.core { color:#9cf1ff; background:rgba(0,212,255,0.1); border:1px solid rgba(0,212,255,0.4); }
.mp-trio-chip { --pc:var(--tc); }
.mp-trio-chip:hover .mp-tip, .mp-trio-chip:focus .mp-tip { visibility:visible; opacity:1; transform:translateY(0); }
.mp-trio-chip .mp-tip { width:260px; max-width:min(260px, 80vw); font-weight:400; cursor:default; }
.mp-trio-chip .mp-tip-line { white-space:normal; line-height:1.35; }
.mp-trio .mp-core-stat b { font-size:1.1rem; }
/* Who gets brought: of the games a Pokemon is in the six, the share it's brought (type colour) and leads (bright) */
.mp-brings { display:grid; grid-template-columns:repeat(5, minmax(0, 1fr)); gap:12px; }
.mp-bring { position:relative; padding:12px 14px 13px; border-radius:16px; overflow:hidden;
  background:radial-gradient(120% 90% at 0% 0%, var(--tc33), transparent 60%), linear-gradient(160deg, #161c29, #10141d);
  border:1px solid var(--tc44); box-shadow:0 8px 22px -14px var(--tc88);
  transition:transform .15s ease, border-color .15s ease, box-shadow .15s ease; }
.mp-bring:hover { transform:translateY(-2px); border-color:var(--tc88); box-shadow:0 12px 26px -12px var(--tc88); }
/* The usual set on hover or tap: one block per common variant (Mega Lucario Z, Mega Lucario), each with its shares */
.mp-bring-wrap { position:relative; outline:none; cursor:pointer; min-width:0; }
.mp-bring-wrap:hover, .mp-bring-wrap:focus-within { z-index:45; }
.mp-bring-wrap:hover .mp-bring, .mp-bring-wrap:focus .mp-bring { transform:translateY(-2px); border-color:var(--tc88);
  box-shadow:0 12px 26px -12px var(--tc88); }
.mp-set { position:absolute; left:0; top:calc(100% + 8px); width:310px; max-width:86vw; z-index:46; padding:12px 14px;
  border-radius:16px; cursor:default; text-align:left;
  background:linear-gradient(165deg, color-mix(in srgb, var(--tc) 14%, #151b28), #121722 65%);
  border:1px solid color-mix(in srgb, var(--tc) 45%, transparent); box-shadow:0 18px 40px rgba(0,0,0,0.65), 0 0 22px -10px var(--tc);
  opacity:0; visibility:hidden; transform:translateY(6px); pointer-events:none;
  transition:opacity .14s ease, transform .14s ease, visibility .14s; }
.mp-bring-wrap:hover .mp-set, .mp-bring-wrap:focus .mp-set, .mp-bring-wrap:focus-within .mp-set { opacity:1; visibility:visible;
  transform:translateY(0); pointer-events:auto; }
.mp-set-v + .mp-set-v { margin-top:12px; padding-top:12px; border-top:1px solid rgba(255,255,255,0.08); }
.mp-set-k { font-size:0.6rem; font-weight:800; letter-spacing:0.12em; text-transform:uppercase; color:#8a93a6; margin:2px 0 6px; }
.mp-set-k ~ .mp-set-k { margin-top:10px; }
.mp-set-form + .mp-set-form { margin-top:6px; padding-top:6px; border-top:1px solid rgba(255,255,255,0.06); }
.mp-set-h.sm { margin-bottom:2px; } .mp-set-h.sm .mp-set-sp { width:28px; height:28px; } .mp-set-h.sm b { font-size:0.84rem; }
.mp-set-h { display:flex; align-items:center; gap:8px; margin-bottom:8px; }
.mp-set-sp { width:34px; height:34px; flex-shrink:0; background-size:contain, contain; background-repeat:no-repeat; background-position:center; }
.mp-set-h b { font-weight:800; font-size:0.9rem; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-set-share { margin-left:auto; font-size:0.7rem; font-weight:800; color:var(--tc); padding:2px 8px; border-radius:999px;
  background:color-mix(in srgb, var(--tc) 14%, transparent); border:1px solid color-mix(in srgb, var(--tc) 40%, transparent); }
.mp-set-row { display:flex; align-items:center; gap:7px; font-size:0.78rem; color:#e6eaf2; margin:3px 0; }
.mp-set-row img { width:22px; height:22px; image-rendering:pixelated; flex-shrink:0; }
.mp-set-row em, .mp-set-mv em { font-style:normal; font-weight:800; color:#8a93a6; margin-left:auto; font-variant-numeric:tabular-nums; }
.mp-set-meta { font-size:0.74rem; color:#aab3c5; }
.mp-set-meta b { color:#e6eaf2; font-weight:700; }
.mp-set-moves { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:4px; margin-top:8px; }
.mp-set-mv { display:flex; align-items:center; gap:6px; font-size:0.72rem; color:#e6eaf2; padding:4px 8px; border-radius:8px;
  background:rgba(255,255,255,0.045); border:1px solid rgba(255,255,255,0.06); border-left:3px solid var(--mc); min-width:0; }
.mp-set-mv span { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-brings > .mp-bring-wrap:nth-child(5n) .mp-set, .mp-brings > .mp-bring-wrap:nth-child(5n-1) .mp-set { left:auto; right:0; }
@media (prefers-reduced-motion: reduce) { .mp-set { transition:none; } }
.mp-bring-top { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:6px; }
.mp-bring .mp-sprite { width:52px; height:52px; flex-shrink:0; filter:drop-shadow(0 0 8px var(--tc55)); }
.mp-bring-name { font-weight:800; font-size:0.92rem; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-bring-teams { font-size:0.7rem; color:#8a93a6; margin-top:1px; }
.mp-bring-big { text-align:right; line-height:1; }
.mp-bring-big b { display:block; font-size:1.45rem; font-weight:900; color:#fff; letter-spacing:-0.5px; }
.mp-bring-big small { font-size:0.62rem; font-weight:700; letter-spacing:0.8px; text-transform:uppercase; color:var(--tc); }
.mp-bring-bar { position:relative; height:8px; border-radius:99px; background:rgba(255,255,255,0.06); margin:11px 0 8px; overflow:hidden; }
.mp-bring-bar .b { position:absolute; inset:0 auto 0 0; border-radius:99px; background:var(--tc88); }
.mp-bring-bar .l { position:absolute; inset:0 auto 0 0; border-radius:99px; background:var(--tc); box-shadow:0 0 10px var(--tc); }
.mp-bring-key { display:flex; justify-content:space-between; font-size:0.7rem; color:#aab3c5; }
.mp-bring-key span { display:inline-flex; align-items:center; gap:5px; }
.mp-bring-key i { width:8px; height:8px; border-radius:50%; background:var(--tc88); }
.mp-bring-key span:first-child i { background:var(--tc); box-shadow:0 0 6px var(--tc); }
.mp-bring-key b { color:#fff; }
@media (max-width: 1100px) { .mp-brings { grid-template-columns:repeat(3, minmax(0, 1fr)); }
  .mp-brings > .mp-bring-wrap:nth-child(n) .mp-set { left:0; right:auto; }
  .mp-brings > .mp-bring-wrap:nth-child(3n) .mp-set { left:auto; right:0; } }
@media (max-width: 700px) { .mp-brings { grid-template-columns:repeat(2, minmax(0, 1fr)); gap:8px; }
  .mp-brings > .mp-bring-wrap:nth-child(n) .mp-set { left:0; right:auto; }
  .mp-brings > .mp-bring-wrap:nth-child(2n) .mp-set { left:auto; right:0; }
  .mp-bring { padding:10px; } .mp-bring .mp-sprite { width:40px; height:40px; } .mp-bring-big b { font-size:1.15rem; } }
.mp-core-names div { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-core-names span { color:#7fe6ff; margin-right:5px; }
.mp-core-stat { display:flex; align-items:baseline; gap:8px; margin-top:8px; }
.mp-core-stat b { font-weight:900; font-size:1.25rem; color:#fff; }
.mp-core-stat small { font-size:0.72rem; color:#8a93a6; }

/* Speed to beat */
.mp-spd-grid { display:grid; grid-template-columns:repeat(5, minmax(0, 1fr)); gap:10px; }
.mp-spd { position:relative; border-radius:14px; padding:10px 12px; min-width:0;
  background:linear-gradient(160deg, var(--tc1a), rgba(255,255,255,0.015) 60%); border:1px solid var(--tc44); }
.mp-spd-top { display:flex; align-items:center; justify-content:space-between; gap:6px; }
.mp-spd .mp-mate { width:44px; height:44px; border:none; background-color:transparent; filter:drop-shadow(0 0 6px var(--tc88)); }
.mp-spd-num { font-weight:900; font-size:1.55rem; color:#fff; letter-spacing:-0.5px; line-height:1; }
.mp-spd-name { font-weight:800; font-size:0.84rem; color:#e6eaf2; margin-top:6px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-spd-sub { font-size:0.7rem; color:#8a93a6; margin-top:1px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-spd-items { display:flex; flex-wrap:wrap; gap:6px; margin-top:6px; min-height:22px; }
.mp-spd-item { display:inline-flex; align-items:center; gap:3px; padding:1px 7px 1px 2px; border-radius:999px; cursor:help;
  background:rgba(0,0,0,0.25); border:1px solid rgba(255,255,255,0.08); font-size:0.68rem; color:#cfd6e4; }
.mp-spd-item img { width:18px; height:18px; object-fit:contain; }
.mp-spd:nth-child(5) .mp-tip, .mp-spd:nth-child(4) .mp-tip { left:auto; right:-6px; }
.mp-spd:nth-child(5) .mp-tip::after, .mp-spd:nth-child(4) .mp-tip::after { left:auto; right:14px; }

/* A year on */
.mp-year-cols { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:14px; }
.mp-year-k { font-size:0.64rem; font-weight:800; letter-spacing:1.2px; text-transform:uppercase; color:#8a93a6; margin:2px 4px 4px; }
.mp-year-k.now { color:#7fe6ff; } .mp-year-k.up { color:#5fd38d; margin-top:4px; } .mp-year-k.down { color:#ff7b7b; margin-top:12px; }
.mp-year-cols .mp-row { grid-template-columns:18px 30px minmax(0, 1fr) 44px 0; }
.mp-mover { display:grid; grid-template-columns:30px minmax(0, 1fr) auto; align-items:center; gap:10px; padding:4px; border-radius:8px; }
.mp-mover:hover { background:rgba(255,255,255,0.04); }
.mp-mover .mp-mate { width:30px; height:30px; border:none; background-color:transparent; }
.mp-mover-sub { font-size:0.72rem; color:#8a93a6; } .mp-mover-sub b { color:#fff; }
.mp-mover .mp-tip { left:calc(100% + 8px); bottom:auto; top:50%; transform:translate(4px, -50%); }
.mp-mover .mp-tip::after { left:auto; right:100%; top:50%; transform:translateY(-50%); border-top-color:transparent;
  border-right-color:color-mix(in srgb, var(--pc) 55%, transparent); }
.mp-mover .mp-mate-wrap:hover .mp-tip, .mp-mover .mp-mate-wrap:focus .mp-tip { transform:translate(0, -50%); }

/* Weather on the ladder */
.mp-wx-head { display:flex; align-items:center; gap:10px; }
.mp-wx-ico { width:34px; height:34px; border-radius:50%; display:grid; place-items:center; flex-shrink:0;
  background:radial-gradient(circle at 35% 30%, color-mix(in srgb, var(--tc) 75%, #fff), var(--tc) 60%);
  box-shadow:0 0 14px -3px var(--tc), inset 0 -3px 5px rgba(0,0,0,0.25); }
.mp-wx-ico i { display:block; width:18px; height:18px; background-size:contain; background-repeat:no-repeat; background-position:center; }
.mp-wx .mp-name { margin-top:0; font-size:1.1rem; }
.mp-wx-setters { display:flex; flex-wrap:wrap; gap:10px 16px; margin-top:10px; }
.mp-wx-setter { display:flex; align-items:center; gap:8px; }
.mp-wx-setter .mp-mate { width:40px; height:40px; border:none; background-color:transparent; filter:drop-shadow(0 0 6px var(--tc88)); }
.mp-wx-setter b { display:block; font-size:0.86rem; color:#fff; } .mp-wx-setter small { font-size:0.7rem; color:#8a93a6; }
.mp-wx-k { font-size:0.64rem; font-weight:800; letter-spacing:1.2px; text-transform:uppercase; color:#8a93a6; margin-top:12px; }
.mp-wx-mates { display:flex; flex-wrap:wrap; gap:6px; margin-top:6px; }

/* Team check: your teams against this month's top 12 */
.mp-teams { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; }
.mp-team { border-radius:14px; padding:14px; min-width:0; background:linear-gradient(160deg, rgba(0,212,255,0.07), rgba(255,255,255,0.015) 60%);
  border:1px solid rgba(0,212,255,0.22); }
.mp-team-top { display:flex; align-items:center; gap:12px; }
.mp-ring { --p:0; width:58px; height:58px; border-radius:50%; flex-shrink:0; display:grid; place-items:center;
  background:conic-gradient(#5fd38d calc(var(--p) * 1%), rgba(255,255,255,0.08) 0); }
.mp-ring span { width:46px; height:46px; border-radius:50%; background:#141a26; display:grid; place-items:center;
  font-weight:900; font-size:0.86rem; color:#fff; }
.mp-team-name { font-weight:800; color:#fff; font-size:0.98rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mp-team-sub { font-size:0.74rem; color:#8a93a6; }
.mp-strip { display:flex; gap:2px; margin-top:4px; }
.mp-strip .mp-mate { width:26px; height:26px; }
.mp-team-lines { display:flex; flex-direction:column; gap:6px; margin-top:12px; }
.mp-team-k { font-size:0.64rem; font-weight:800; letter-spacing:1px; text-transform:uppercase; color:#8a93a6; }
.mp-threat { display:grid; grid-template-columns:28px minmax(0, 1fr); align-items:center; gap:8px; font-size:0.78rem; color:#d6dbe6; }
.mp-threat .mp-mate { width:28px; height:28px; }
.mp-threat small { color:#8a93a6; margin-left:4px; }
.mp-threat .ok { color:#5fd38d; } .mp-threat .bad { color:#ff7b7b; }
.mp-team-open { display:inline-block; margin-top:12px; font-size:0.78rem; font-weight:700; color:#7fe6ff; text-decoration:none; }
.mp-team-open:hover { text-decoration:underline; }
.mp-quiet { font-size:0.8rem; color:#8a93a6; padding:6px 2px; }

@media (max-width: 1050px) { .mp-spd-grid { grid-template-columns:repeat(3, minmax(0, 1fr)); }
  .mp-spd:nth-child(4) .mp-tip { left:-6px; right:auto; } .mp-spd:nth-child(3n) .mp-tip { left:auto; right:-6px; } }
@media (max-width: 640px) { .mp-spd-grid { grid-template-columns:repeat(2, minmax(0, 1fr)); }
  .mp-spd:nth-child(n) .mp-tip { left:-6px; right:auto; } .mp-spd:nth-child(2n) .mp-tip { left:auto; right:-6px; }
  .mp-year-cols { grid-template-columns:minmax(0, 1fr); } }
@media (max-width: 1050px) { .mp-grid3, .mp-teams { grid-template-columns:repeat(2, minmax(0, 1fr)); }
  .mp-grid4 { grid-template-columns:repeat(2, minmax(0, 1fr)); } }
@media (max-width: 900px) { .mp-duo, .mp-solo .mp-panel > div:last-child { grid-template-columns:minmax(0, 1fr); } }
@media (max-width: 640px) { .mp-grid3, .mp-grid4, .mp-teams { grid-template-columns:minmax(0, 1fr); }
  .mp-sec { flex-direction:column; align-items:flex-start; } .mp-sec-note { text-align:left; max-width:none; } }
@media (prefers-reduced-motion: reduce) { .mp-trend { transition:none; } .mp-trend:hover { transform:none; } }
</style>
"""


def _svg_bg(svg, cls, w, h, label, fluid=False):
    """A chart as a background image. fluid lets it shrink below w on a phone instead of being clipped."""
    data = base64.b64encode(svg.encode()).decode()
    width = f"width:100%;max-width:{w}px" if fluid else f"width:{w}px"
    return (f'<div class="{cls}" role="img" aria-label="{escape(label)}" '
            f'style="{width};height:{h}px;background-image:url(data:image/svg+xml;base64,{data});"></div>')


def _points(series, w, h, pad_x, pad_top, pad_bottom, zero_based=False):
    """Chart coordinates. zero_based keeps dips to scale, so a 7 point drop from 28% doesn't look like a crash to zero."""
    pts = [(i, u) for i, (_, u) in enumerate(series) if u is not None]
    if len(pts) < 2:
        return []
    lo, hi = (0.0 if zero_based else min(u for _, u in pts)), max(u for _, u in pts)
    span = (hi - lo) or 1.0
    n = max(len(series) - 1, 1)
    return [(pad_x + i * (w - 2 * pad_x) / n, pad_top + (1 - (u - lo) / span) * (h - pad_top - pad_bottom), u)
            for i, u in pts]


def _sparkline(series, color, w=92, h=28, what="usage"):
    """Small trend line for a story card; months without data are skipped. Ranks come in negated (higher is
    better), so they scale between their own lowest and highest: a zero baseline would put every point off the box."""
    coords = _points(series, w, h, 2, 3, 3, zero_based=what != "rank")
    if not coords:
        return ""
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in coords)
    lx, ly, _ = coords[-1]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
           f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" '
           f'stroke-linecap="round" opacity="0.9"/><circle cx="{lx:.1f}" cy="{ly:.1f}" r="2.6" fill="{color}"/></svg>')
    return _svg_bg(svg, "mp-spark", w, h, f"{what} over the last {len(series)} months")


def _chart(series, color, w=320, h=118):
    """Featured story chart: area under the usage line, month labels and the latest value."""
    coords = _points(series, w, h, 14, 22, 20, zero_based=True)
    if not coords:
        return ""
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in coords)
    base_y = h - 20
    area = f"{coords[0][0]:.1f},{base_y} {line} {coords[-1][0]:.1f},{base_y}"
    n = max(len(series) - 1, 1)
    step = 2 if len(series) > 8 else 1
    labels = "".join(
        f'<text x="{14 + i * (w - 28) / n:.1f}" y="{h - 5}" text-anchor="middle" font-size="10" '
        f'font-family="Inter, Segoe UI, sans-serif" fill="#8a93a6">{MONTHS[int(m[5:7]) - 1]}</text>'
        for i, (m, _) in enumerate(series) if (len(series) - 1 - i) % step == 0)
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.4" fill="{color}" opacity="0.7"/>' for x, y, _ in coords[:-1])
    lx, ly, lu = coords[-1]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
           f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{color}" stop-opacity="0.35"/>'
           f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></linearGradient></defs>'
           f'<polygon points="{area}" fill="url(#g)"/>'
           f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>'
           f'{dots}<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4" fill="{color}"/>'
           f'<text x="{min(lx, w - 22):.1f}" y="{max(ly - 9, 11):.1f}" text-anchor="middle" font-size="11" font-weight="700" '
           f'font-family="Inter, Segoe UI, sans-serif" fill="#ffffff">{lu:.1f}%</text>{labels}</svg>')
    return _svg_bg(svg, "mp-chart", w, h, f"usage over the last {len(series)} months", fluid=True)


def _color(types, type_map):
    return type_map.get((types or ["Normal"])[0], {}).get("color", "#00d4ff")


def _vars(color):
    return f"--tc:{color}; --tc1a:{color}1a; --tc33:{color}33; --tc44:{color}44; --tc55:{color}55; --tc88:{color}88;"


def _sprite_bg(name):
    forme, base = meta_pulse.sprite_urls(name)
    return f"background-image:url({forme}), url({base});"


def _partner(p, type_map, label, show_name=False, extra=()):
    """A partner sprite that opens a small card on hover or focus: types, ladder rank, usage and usual item.
    extra: more plain lines for the card (a weather partner's share of the setter's teams)."""
    if isinstance(p, str):
        p = {"name": p, "types": []}
    color = _color(p.get("types"), type_map)
    chips = "".join(f'<span class="mp-tip-type" style="background:{type_map.get(t, {}).get("color", "#555")}">{escape(t)}</span>'
                    for t in p.get("types") or [])
    lines = []
    if p.get("rank"):
        # The game's ranked ladder has ranks only
        share = f' · <b>{p["usage"]:.1f}%</b> usage' if p.get("usage") is not None else ""
        lines.append(f'<span class="mp-tip-line"><b>#{p["rank"]}</b> in {escape(label)}{share}</span>')
    held = " · ".join(escape(x) for x in (p.get("item"), p.get("ability")) if x)
    if held:
        lines.append(f'<span class="mp-tip-line">{held}</span>')
    lines += [f'<span class="mp-tip-line">{line}</span>' for line in extra]
    name = escape(p["name"])
    return (f'<span class="mp-mate-wrap" tabindex="0" style="--pc:{color}">'
            f'<span class="mp-mate" style="{_sprite_bg(p["name"])}" role="img" aria-label="{name}"></span>'
            f'{f"<span>{name}</span>" if show_name else ""}'
            f'<span class="mp-tip" role="tooltip"><span class="mp-tip-sprite" style="{_sprite_bg(p["name"])}"></span>'
            f'<span class="mp-tip-body"><span class="mp-tip-name">{name}</span>'
            f'<span class="mp-tip-types">{chips}</span>{"".join(lines)}</span></span></span>')


def _delta(card):
    d = card.get("delta")
    if d is None:
        return '<div class="mp-delta mp-up">NEW</div>' if card["kind"] == "newcomer" else ""
    if card.get("usage") is None:
        # A rank format: places climbed (or dropped) since last week
        if d == 0:
            return '<div class="mp-delta mp-flat">–</div>'
        cls, arrow = ("mp-up", "▲") if d > 0 else ("mp-down", "▼")
        return f'<div class="mp-delta {cls}">{arrow} {abs(d)}</div>'
    if abs(d) < 0.05:
        return '<div class="mp-delta mp-flat">±0.0 pts</div>'
    cls, arrow = ("mp-up", "▲") if d > 0 else ("mp-down", "▼")
    return f'<div class="mp-delta {cls}" title="Usage change since last month">{arrow} {meta_pulse.pts(d)}</div>'


def _set_bits(card):
    bits = [b for b in (card.get("item"), card.get("ability")) if b]
    if card.get("tera"):
        bits.append(f"Tera {card['tera']}")
    return "".join(f"<span>{escape(str(b))}</span>" for b in bits)


def _moves(card):
    return "".join(f'<span class="mp-move">{escape(m)}</span>' for m in card.get("moves", []))


def _rank_path(card):
    """Rank month by month, for months without a stored set: '#5 Oct · #4 Nov · ... · #3 Mar'."""
    steps = []
    prev = None
    for m, rank in card.get("rank_series") or []:
        if rank is None:
            steps.append(f'<span class="mp-step off"><b>out</b>{MONTHS[int(m[5:7]) - 1]}</span>')
        else:
            cls = "" if prev is None or rank == prev else (" up" if rank < prev else " down")
            steps.append(f'<span class="mp-step{cls}"><b>#{rank}</b>{MONTHS[int(m[5:7]) - 1]}</span>')
        prev = rank if rank is not None else prev
    return ('<div class="mp-f-kicker" style="margin-bottom:8px">Rank, month by month</div>'
            f'<div class="mp-path">{"".join(steps)}</div>')


def _f_left(card, mates_html):
    """The featured story's left column: its standard set, or its rank path when no set is on record for the month."""
    if card.get("item") or card.get("moves"):
        return (f'<div class="mp-f-set"><div class="mp-set">{_set_bits(card)}</div><div class="mp-moves">{_moves(card)}</div>'
                f'{mates_html}</div>')
    return f'<div class="mp-f-set">{_rank_path(card)}</div>'


def _usual_spread(name, format_id):
    """The featured story's right side for the game's ranked ladder: its usual stat point spread as six bars, with how
    many of its sets run it (real in-game shares, where a usage chart would need numbers the game doesn't publish)."""
    from metamatch.engine.sets import likely_set
    s = likely_set(name, format_id)
    if not s:
        return ""
    labels = (("hp", "HP"), ("atk", "Atk"), ("def", "Def"), ("spa", "SpA"), ("spd", "SpD"), ("spe", "Spe"))
    cap = config.CHAMPIONS_SP_MAX
    bars = "".join(f'<div class="mp-sp-row"><span>{lab}</span><div class="mp-sp-track"><i style="width:{min(s["evs"].get(k, 0), cap) / cap * 100:.0f}%"></i></div>'
                   f'<b>{s["evs"].get(k, 0)}</b></div>' for k, lab in labels)
    held = f' · {escape(s["item"])} on {s["item_share"] * 100:.0f}%' if s.get("item") else ""
    return (f'<div class="mp-sp"><div class="mp-f-kicker" style="margin-bottom:8px">Its usual spread</div>'
            f'<div class="mp-sp-nature">{escape(s["nature"])}<span>{s["spread_share"] * 100:.0f}% of its ranked sets{held}</span></div>'
            f'{bars}</div>')


def _feature(card, type_map, label_fmt="", format_id=None):
    color = _color(card.get("types"), type_map)
    icon, label = card["badge"]
    by_rank = card.get("usage") is None
    pills = [] if by_rank else [f'<span class="mp-pill"><b>{card["usage"]:.1f}%</b>usage</span>']
    rank = f"#{card['rank']}" + (f" (from #{card['prev_rank']})" if card.get("prev_rank") and card["prev_rank"] != card["rank"] else "")
    pills.append(f'<span class="mp-pill"><b>{escape(rank)}</b>{"on the ranked ladder" if by_rank else "rank"}</span>')
    if by_rank and card.get("delta"):
        way = "up" if card["delta"] > 0 else "down"
        pills.append(f'<span class="mp-pill"><b>{abs(card["delta"])}</b>places {way} this week</span>')
    elif card.get("delta") is not None and not by_rank:
        if abs(card["delta"]) < 0.05:
            pills.append('<span class="mp-pill"><b>Same</b>usage as last month</span>')
        else:
            way = "Up" if card["delta"] > 0 else "Down"
            pills.append(f'<span class="mp-pill"><b>{way} {meta_pulse.pts(card["delta"])}</b>since last month</span>')
    if card.get("speed"):
        pills.append(f'<span class="mp-pill"><b>{card["speed"]}</b>Speed</span>')
    if card.get("lead"):
        pills.append(f'<span class="mp-pill"><b>#{card["lead"][0]}</b>lead, {card["lead"][1]:.1f}% of games</span>')
    # The all time peak, when it was a better rank than now
    if card.get("peak") and card["peak"][0] < card["rank"]:
        best, when = card["peak"]
        pills.append(f'<span class="mp-pill"><b>#{best}</b>peak, {escape(meta_pulse.edition_label(format_id, when) if format_id else meta_pulse.month_label(when))}</span>')
    mates = "".join(f'<span class="mp-f-mate">{_partner(p, type_map, label_fmt, show_name=True)}</span>'
                    for p in card.get("partners") or card.get("teammates") or [])
    mates_html = f'<div class="mp-f-mates"><span>Pairs with</span>{mates}</div>' if mates else ""
    return f"""
<div class="mp-panel mp-feature" style="{_vars(color)}">
  <div class="mp-f-top">
    <div class="mp-f-sprite" style="{_sprite_bg(card['name'])}" role="img" aria-label="{escape(card['name'])}"></div>
    <div>
      <div class="mp-f-kicker">{icon} Story of the {"week" if by_rank else "month"} · {escape(label)}</div>
      <div class="mp-f-name">{escape(card['name'])}</div>
      <div class="mp-f-headline">{escape(card['headline'])}</div>
      <div class="mp-pills">{''.join(pills)}</div>
    </div>
  </div>
  <div class="mp-f-body">
    {_f_left(card, mates_html)}
    {_usual_spread(card['name'], format_id) if by_rank and format_id else _chart(card.get('long_series') or card['series'], color)}
  </div>
</div>"""


def _board(rows, type_map, label=""):
    if not rows:
        return ""
    by_rank = rows[0].get("usage") is None
    top = 1 if by_rank else (rows[0]["usage"] or 1)
    items = []
    for r in rows:
        color = _color(r["types"], type_map)
        if not r["has_prev"]:
            move = ""
        elif r["prev_rank"] is None:
            move = '<span class="mp-up">NEW</span>'
        elif r["prev_rank"] > r["rank"]:
            move = f'<span class="mp-up">▲{r["prev_rank"] - r["rank"]}</span>'
        elif r["prev_rank"] < r["rank"]:
            move = f'<span class="mp-down">▼{r["rank"] - r["prev_rank"]}</span>'
        else:
            move = '<span class="mp-flat">·</span>'
        items.append(
            f'<div class="mp-row{" rk" if by_rank else ""}" style="{_vars(color)}"><span class="mp-row-rank">{r["rank"]}</span>'
            f'{_partner(r.get("info") or r["name"], type_map, label)}'
            f'<div style="min-width:0"><div class="mp-row-name">{escape(r["name"])}</div>'
            f'<div class="mp-bar" style="width:{_bar(r, top, len(rows), by_rank):.0f}%"></div></div>'
            f'<span class="mp-row-usage">{_board_value(r, by_rank)}</span><span class="mp-row-move">{move}</span></div>')
    title = (f'Top {len(rows)} this week<span>rank change vs last week</span>' if by_rank else
             f'Top {len(rows)} by usage<span>rank change vs last month</span>')
    return (f'<div class="mp-panel mp-list"><div class="mp-board-title">{title}</div>'
            f'<div>{"".join(items)}</div></div>')


def _bar(r, top, n, by_rank):
    """Bar width in %: usage against the #1's, or for the game's ranked ladder (ranks only) a gentle step per place."""
    if by_rank:
        return 100 - (r["rank"] - 1) * 60 / max(n, 1)
    return max(r["usage"] / top * 100, 4)


def _board_value(r, by_rank):
    """The number beside a leaderboard row: its usage, or on the ranked ladder its usual item's icon and name."""
    if not by_rank:
        return f'{r["usage"]:.1f}%'
    item = (r.get("info") or {}).get("item")
    if not item:
        return ""
    from metamatch.sprites import get_item_icon
    icon = get_item_icon(item)
    # The icon with its name on hover, like the team cards; the name itself where no icon exists
    return (f'<img class="mp-row-icon" src="{escape(icon)}" alt="{escape(item)}" title="{escape(item)}">' if icon
            else f'<span class="mp-row-item" title="{escape(item)}">{escape(item)}</span>')


def _card(card, type_map, label_fmt=""):
    color = _color(card.get("types"), type_map)
    icon, label = card["badge"]
    mates = card.get("partners") or card.get("teammates") or []
    # Partner sprites open a small card on hover: three names never fit the card width as text
    mate_icons = "".join(_partner(p, type_map, label_fmt) for p in mates)
    mates_html = f'<span>Pairs with</span>{mate_icons}' if mates else ""
    speed = f" · {card['speed']} Speed" if card.get("speed") else ""
    by_rank = card.get("usage") is None
    big = f"#{card['rank']}" if by_rank else f"{card['usage']:.1f}%"
    under = (f"{card['speed']} Speed" if card.get("speed") else "ranked") if by_rank else f"#{card['rank']}{speed}"
    # A rank format's sparkline follows its rank week by week (higher is better), once there are two weeks
    spark = (_sparkline([(m, -r if r else None) for m, r in card.get("rank_series") or []], color, what="rank")
             if by_rank else _sparkline(card['series'], color))
    return f"""
<div class="mp-card" style="{_vars(color)}">
  <div class="mp-top">
    <div class="mp-sprite" style="{_sprite_bg(card['name'])}" role="img" aria-label="{escape(card['name'])}"></div>
    <div class="mp-mid">
      <span class="mp-badge {card['kind']}">{icon} {escape(label)}</span>
      <div class="mp-name">{escape(card['name'])}</div>
      <div class="mp-headline">{escape(card['headline'])}</div>
    </div>
    <div class="mp-stat">
      <div class="mp-usage">{big}</div>
      <div class="mp-rank">{under}</div>
      {_delta(card)}
    </div>
  </div>
  <div class="mp-set">{_set_bits(card)}</div>
  <div class="mp-moves">{_moves(card)}</div>
  <div class="mp-foot"><div class="mp-mates">{mates_html}</div>{spark}</div>
</div>"""


@st.cache_data(show_spinner=False)
def _section(format_id, month):
    """(cards, leaderboard) for a format and month, cached since both read the chaos file. Each card also gets
    its lead rank and share that month when it is among the 30 most common leads."""
    cards = meta_pulse.pulse(format_id, n=7, month=month)
    leads = {r["name"]: r for r in meta_trends.leads(format_id, month, n=meta_trends.LEADS_TOP)}
    for c in cards:
        c["lead"] = (leads[c["name"]]["rank"], leads[c["name"]]["share"]) if c["name"] in leads else None
    return cards, meta_pulse.leaderboard(format_id, month=month)


@st.cache_data(show_spinner=False)
def _trends(format_id, month):
    """Leads, top players' picks, set trends and rising cores for a format and month, with each name's types."""
    from metamatch.engine.dex import dex_for_format
    out = {"leads": meta_trends.leads(format_id, month, n=10), "favorites": meta_trends.ladder_favorites(format_id, month),
           "sets": meta_trends.set_trends(format_id, month), "cores": meta_trends.rising_cores(format_id, month)}
    dex = dex_for_format(format_id)
    names = {r["name"] for k in ("leads", "favorites", "sets") for r in out[k]} | {n for c in out["cores"] for n in c["pair"]}
    out["types"] = {n: ((dex.species(n) or {}).get("types", []) if dex else []) for n in names}
    now = meta_pulse._table(meta_pulse.load_history(), format_id, month)
    out["info"] = {r["name"]: meta_pulse._partner(r["name"], format_id, now, month)
                   for k in ("leads", "favorites") for r in out[k]}
    for t in out["sets"]:
        t["text"] = (f"from {t['prev']:.0f}% last month" if not t["new"] else f"from under {max(t['prev'], 1):.0f}% last month")
    return out


def _sec(kicker, title, note=""):
    note_html = f'<div class="mp-sec-note">{note}</div>' if note else ""
    return (f'<div class="mp-sec"><div><div class="mp-sec-kicker">{escape(kicker)}</div>'
            f'<div class="mp-sec-title">{escape(title)}</div></div>{note_html}</div>')


def _move_chip(rank, prev_rank, has_prev):
    if not has_prev:
        return ""
    if prev_rank is None:
        return '<span class="mp-up">NEW</span>'
    if prev_rank > rank:
        return f'<span class="mp-up">▲{prev_rank - rank}</span>'
    if prev_rank < rank:
        return f'<span class="mp-down">▼{rank - prev_rank}</span>'
    return '<span class="mp-flat">·</span>'


def _leads_panel(rows, types, type_map, info=None, label=""):
    if not rows:
        return ""
    top = rows[0]["share"] or 1
    items = "".join(
        f'<div class="mp-row" style="{_vars(_color(types.get(r["name"]), type_map))}"><span class="mp-row-rank">{r["rank"]}</span>'
        f'{_partner((info or {}).get(r["name"]) or {"name": r["name"], "types": types.get(r["name"], [])}, type_map, label)}'
        f'<div style="min-width:0"><div class="mp-row-name">{escape(r["name"])}</div>'
        f'<div class="mp-bar" style="width:{max(r["share"] / top * 100, 4):.0f}%"></div></div>'
        f'<span class="mp-row-usage">{r["share"]:.1f}%</span>'
        f'<span class="mp-row-move">{_move_chip(r["rank"], r["prev_rank"], r["has_prev"])}</span></div>'
        for r in rows)
    return (f'<div class="mp-panel mp-list"><div class="mp-board-title">Leads to expect<span>share of games it leads</span></div>'
            f'<div>{items}</div></div>')


def _favorites_panel(rows, types, type_map, rating, info=None, label=""):
    if not rows:
        return ""
    scale = max(r["top"] for r in rows) or 1
    items = "".join(
        f'<div class="mp-fav" style="{_vars(_color(types.get(r["name"]), type_map))}">'
        f'{_partner((info or {}).get(r["name"]) or {"name": r["name"], "types": types.get(r["name"], [])}, type_map, label)}'
        f'<div style="min-width:0"><div class="mp-row-name">{escape(r["name"])}</div><div class="mp-fav-bars">'
        f'<div class="mp-fav-bar mp-fav-top"><span style="width:{max(r["top"] / scale * 100, 3) * 0.7:.0f}%"></span>{r["top"]:.1f}%</div>'
        f'<div class="mp-fav-bar mp-fav-wide"><span style="width:{max(r["wide"] / scale * 100, 3) * 0.7:.0f}%"></span>{r["wide"]:.1f}%</div>'
        f'</div></div><span class="mp-gap" title="Usage {meta_pulse.pts(r["gap"])} higher among top players than across the ladder">'
        f'{meta_pulse.pts(r["gap"], plus=True)}</span></div>'
        for r in rows)
    legend = (f'<span class="mp-legend"><span title="Rated {rating}+"><i style="background:#00d4ff"></i>Top players</span>'
              f'<span title="Rated 1500+"><i style="background:rgba(170,180,200,0.5)"></i>Everyone</span></span>')
    return (f'<div class="mp-panel mp-list"><div class="mp-board-title">Top players&#39; picks{legend}</div>'
            f'<div>{items}</div></div>')


CAT_LABEL = {"items": "Item", "tera": "Tera", "moves": "Move", "abilities": "Ability"}


def _trend_card(t, types, type_map):
    color = _color(types.get(t["name"]), type_map)
    option = f"Tera {t['option']}" if t["category"] == "tera" else t["option"]
    share = f"&lt;{max(t['share'], 1):.0f}%" if t.get("gone") else f"{t['share']:.0f}%"
    up = t["delta"] > 0
    delta = f'<span class="mp-delta {"mp-up" if up else "mp-down"}">{"▲" if up else "▼"} {abs(t["delta"]):.0f} pts</span>'
    spark = _sparkline([(m, v) for m, v in t["series"]], color, w=84, h=26, what="share of sets")
    return (f'<div class="mp-trend" style="{_vars(color)}"><div class="mp-trend-top">'
            f'<div class="mp-sprite" style="{_sprite_bg(t["name"])}"></div><div style="min-width:0">'
            f'<span class="mp-cat {t["category"]}">{CAT_LABEL[t["category"]]}</span>'
            f'<div class="mp-name">{escape(t["name"])}</div></div></div>'
            f'<div class="mp-option"><span class="mp-option-name">{escape(option)}</span>'
            f'<span class="mp-option-share">{share} {delta}</span></div>'
            f'<div class="mp-trend-foot"><span class="mp-trend-text">{escape(t["text"])}</span>{spark}</div></div>')


def _core_card(c, types, type_map):
    a, b = c["pair"]
    ca, cb = _color(types.get(a), type_map), _color(types.get(b), type_map)
    spark = _sparkline(c["series"], ca, w=84, h=26, what="share of teams")
    since = "climbing pair" if c["new"] else f"from {c['prev']:.1f}% last month"
    return (f'<div class="mp-trend" style="{_vars(ca)}"><div class="mp-trend-top">'
            f'<div class="mp-duo-sprites"><div class="mp-sprite" style="{_sprite_bg(a)};filter:drop-shadow(0 0 8px {ca}88)"></div>'
            f'<div class="mp-sprite" style="{_sprite_bg(b)};filter:drop-shadow(0 0 8px {cb}88)"></div></div>'
            f'</div><div class="mp-core-names"><div>{escape(a)}</div><div><span>+</span>{escape(b)}</div></div>'
            f'<div class="mp-core-stat"><b>{c["share"]:.1f}%</b><small>of teams</small>'
            f'<span class="mp-delta mp-up">▲ {meta_pulse.pts(c["delta"])}</span></div>'
            f'<div class="mp-trend-foot"><span class="mp-trend-text">{escape(since)}</span>{spark}</div></div>')


def _trio_card(t, types, type_map):
    """A popular trio: three sprites in their type colours, the names, and where it comes from (a core in the
    game's teammate data, with the links on hover; how often Showdown players bring it under the same rules)."""
    names = t["trio"]
    colors = [_color(types.get(n), type_map) for n in names]
    sprites = "".join(f'<div class="mp-sprite" style="{_sprite_bg(n)};filter:drop-shadow(0 0 8px {c}88)"></div>'
                      for n, c in zip(names, colors))
    chips = []
    if t["core_rank"]:
        links = "".join(f'<span class="mp-tip-line">{escape(m)} is {escape(of)}&#39;s <b>#{pos}</b> teammate</span>'
                        for m, of, pos in t["evidence"])
        chips.append(f'<span class="mp-trio-chip core" tabindex="0">Core in the game&#39;s data'
                     f'<span class="mp-tip" role="tooltip"><span class="mp-tip-body"><span class="mp-tip-name">How they link</span>'
                     f'{links}<span class="mp-tip-line">From the game&#39;s ranked teammate lists.</span></span></span></span>')
    foot = ""
    if t["games"]:
        stats = [f'<span class="mp-tf" title="Brought together in {t["games"]} Showdown games under the same rules">'
                 f'<b>{t["games"]}</b> games</span>']
        if t.get("lead"):
            stats.append(f'<span class="mp-tf lead" title="Leads most often when the three come together">'
                         f'<i style="{_sprite_bg(t["lead"])}"></i>{escape(t["lead"])} leads</span>')
        foot = f'<div class="mp-trio-foot">{"".join(stats)}</div>'
    return (f'<div class="mp-trend mp-trio" style="{_vars(colors[0])}"><div class="mp-trio-sprites">{sprites}</div>'
            f'<div class="mp-core-names"><div>{escape(names[0])}</div><div><span>+</span>{escape(names[1])}</div>'
            f'<div><span>+</span>{escape(names[2])}</div></div><div class="mp-trio-chips">{"".join(chips)}</div>{foot}</div>')


def _trios_section(format_id, type_map):
    """Popular trios for a bring 3 format with trio data (Champions Ranked), or ''."""
    from metamatch.engine import trios
    from metamatch.engine.dex import dex_for_format
    picks = trios.popular_trios(format_id, n=8)
    if not picks:
        return ""
    dex = dex_for_format(format_id)
    types = {n: ((dex.species(n) or {}).get("types", []) if dex else []) for t in picks for n in t["trio"]}
    return (_sec("Bring 3", "Popular trios")
            + f'<div class="mp-grid4">{"".join(_trio_card(t, types, type_map) for t in picks)}</div>')


def _set_pop(name, format_id, type_map):
    """The usual set of `name` (engine/sets.common_sets), with how often each part is run; '' without data. Where a
    species is run as more than one form (Mega Lucario Z and Mega Lucario), each form gets a row with its share, item
    and ability. The game's data gives moves and spreads once per species, so those show once, under the forms."""
    from metamatch.engine.dex import dex_for_format, mega_label
    from metamatch.engine.sets import STAT_LABELS, common_sets
    from metamatch.sprites import get_item_icon
    variants = common_sets(name, format_id)
    if not variants:
        return ""
    dex = dex_for_format(format_id)
    unit = " SP" if config.format_game(format_id) == "champions" else ""

    def item_row(s, ability=False):
        if not s.get("item"):
            return ""
        icon = get_item_icon(s["item"])
        img = f'<img src="{escape(icon)}" alt="">' if icon else ""
        tail = f' · {escape(s["ability"])}' if ability and s.get("ability") else ""
        return (f'<div class="mp-set-row">{img}<span>{escape(s["item"])}{tail}</span>'
                f'<em>{s["item_share"] * 100:.0f}%</em></div>')

    def head(forme, share=None, size=""):
        pill = f'<span class="mp-set-share">{share * 100:.0f}%</span>' if share is not None else ""
        return (f'<div class="mp-set-h{size}"><span class="mp-set-sp" style="{_sprite_bg(forme)}"></span>'
                f'<b>{escape(mega_label(forme))}</b>{pill}</div>')

    def body(s, with_ability=True):
        meta = " · ".join(x for x in ((s.get("ability") if with_ability else None),
                                      f'{s["nature"]} nature' if s.get("nature") else "") if x)
        spread = " / ".join(f"{v} {STAT_LABELS[k]}" for k, v in sorted(s["evs"].items(), key=lambda kv: -kv[1]) if v)
        spread_line = (f'<div class="mp-set-row"><span class="mp-set-meta"><b>{escape(spread)}{unit}</b></span>'
                       f'<em>{s["spread_share"] * 100:.0f}%</em></div>' if spread else "")
        moves = ""
        for move, pct in s["moves"]:
            mtype = ((dex.move(move) or {}).get("type") if dex else None) or ""
            color = type_map.get(mtype, {}).get("color", "#5a6375")
            moves += f'<div class="mp-set-mv" style="--mc:{color}"><span>{escape(move)}</span><em>{pct * 100:.0f}%</em></div>'
        return (f'<div class="mp-set-meta">{escape(meta)}</div>' if meta else "") + spread_line + f'<div class="mp-set-moves">{moves}</div>'

    first = variants[0][2]
    shared = len(variants) > 1 and all(s["moves"] == first["moves"] and s["evs"] == first["evs"]
                                       and s["nature"] == first["nature"] for _, _, s in variants)
    if shared:
        forms = "".join(f'<div class="mp-set-form">{head(forme, share, " sm")}{item_row(s, ability=True)}</div>'
                        for forme, share, s in variants)
        html = (f'<div class="mp-set-v"><div class="mp-set-k">Run as</div>{forms}'
                f'<div class="mp-set-k">Spread and moves</div>{body(first, with_ability=False)}</div>')
    else:
        html = "".join(f'<div class="mp-set-v">{head(forme, share if len(variants) > 1 else None)}{item_row(s)}{body(s)}</div>'
                       for forme, share, s in variants)
    return f'<div class="mp-set" role="tooltip">{html}</div>'


def _brings_section(format_id, type_map, n=10):
    """How often the most common Pokemon get brought, and lead, once they're in the six: from Showdown games under
    the same rules. '' without replays."""
    from metamatch.engine import trios
    from metamatch.engine.dex import dex_for_format
    rates = trios.bring_rates(format_id)
    if not rates:
        return ""
    dex = dex_for_format(format_id)
    cards = []
    for name, r in sorted(rates.items(), key=lambda kv: -kv[1]["teams"])[:n]:
        color = _color((dex.species(name) or {}).get("types", []) if dex else [], type_map)
        brought, lead = r["brought"] * 100, r["lead"] * 100
        cards.append(
            f'<div class="mp-bring-wrap" tabindex="0" style="{_vars(color)}"><div class="mp-bring">'
            f'<div class="mp-bring-top"><div class="mp-sprite" style="{_sprite_bg(name)}" role="img" '
            f'aria-label="{escape(name)}"></div>'
            f'<div class="mp-bring-big"><b>{brought:.0f}%</b><small>brought</small></div></div>'
            f'<div class="mp-bring-name">{escape(name)}</div><div class="mp-bring-teams">on {r["teams"]} teams</div>'
            f'<div class="mp-bring-bar"><span class="b" style="width:{brought:.0f}%"></span>'
            f'<span class="l" style="width:{lead:.0f}%"></span></div>'
            f'<div class="mp-bring-key"><span><i></i>Leads <b>{lead:.0f}%</b></span><span><i></i>Brought</span></div></div>'
            f'{_set_pop(name, format_id, type_map)}</div>')
    return _sec("Team preview", "Who gets brought") + f'<div class="mp-brings">{"".join(cards)}</div>'


@st.cache_data(show_spinner=False)
def _extras(format_id, month):
    """Speed to beat (the month the stats files are from only), a year ago vs now, and weather on the ladder, with
    a hover card for every name in them."""
    speed = meta_trends.speed_benchmarks(format_id) if month == meta_pulse.current_edition(format_id) else []
    # The game's ranked ladder has weekly ranks only: no year ago month or weather shares to compare
    by_rank = meta_pulse.rank_only(format_id)
    year = None if by_rank else meta_trends.year_compare(format_id, month)
    weather = [] if by_rank else meta_trends.weather_watch(format_id, month)
    names = {r["name"] for r in speed} | {s[0] for w in weather for s in w["setters"] + w["partners"]}
    if year:
        names |= {r[0] for r in year["top_then"] + year["top_now"]} | {c["name"] for c in year["climbs"] + year["drops"]}
    now = meta_pulse._table(meta_pulse.load_history(), format_id, month)
    info = {n: meta_pulse._partner(n, format_id, now, month) for n in names}
    return {"speed": speed, "year": year, "weather": weather, "info": info}


def _item_chip(item, share, speed):
    """An item icon with its share, and what it does to Speed on hover."""
    from metamatch.sprites import get_item_icon
    icon = get_item_icon(item)
    img = f'<img src="{escape(icon)}" alt="">' if icon else ""
    return (f'<span class="mp-spd-item" title="{escape(item)} on {share * 100:.0f}% of its sets, {speed} Speed">'
            f'{img}<b>{share * 100:.0f}%</b></span>')


def _speed_section(rows, info, type_map, format_id, label):
    if not rows:
        return ""
    cards = ""
    for r in rows:
        p = info.get(r["name"]) or {"name": r["name"], "types": []}
        items = ""
        if r["scarf"]:
            items += _item_chip("Choice Scarf", r["scarf"], r["scarf_speed"])
        if r["booster"]:
            items += _item_chip("Booster Energy", r["booster"], r["scarf_speed"])
        nature = f"{escape(r['nature'])} · " if r.get("nature") else ""
        cards += (f'<div class="mp-spd" style="{_vars(_color(p.get("types"), type_map))}">'
                  f'<div class="mp-spd-top">{_partner(p, type_map, label)}<div class="mp-spd-num">{r["speed"]}</div></div>'
                  f'<div class="mp-spd-name">{escape(r["name"])}</div>'
                  f'<div class="mp-spd-sub">{nature}{r["share"] * 100:.0f}% of its sets</div>'
                  f'<div class="mp-spd-items">{items}</div></div>')
    level = " (level 50)" if config.format_game(format_id) == "champions" else ""
    return (_sec("Speed", f"Speed to beat{level}")
            + f'<div class="mp-spd-grid">{cards}</div>')


def _year_row(name, rank, usage, info, type_map, label):
    p = info.get(name) or {"name": name, "types": []}
    return (f'<div class="mp-row" style="{_vars(_color(p.get("types"), type_map))}"><span class="mp-row-rank">{rank}</span>'
            f'{_partner(p, type_map, label)}<div style="min-width:0"><div class="mp-row-name">{escape(name)}</div></div>'
            f'<span class="mp-row-usage">{usage:.1f}%</span><span></span></div>')


def _mover_row(c, info, type_map, label, up):
    p = info.get(c["name"]) or {"name": c["name"], "types": []}
    color = "#5fd38d" if up else "#ff7b7b"
    spark = _sparkline(c["series"], color, w=84, h=26)
    return (f'<div class="mp-mover">{_partner(p, type_map, label)}<div style="min-width:0">'
            f'<div class="mp-row-name">{escape(c["name"])}</div>'
            f'<div class="mp-mover-sub">{c["then"]:.1f}% &rarr; <b>{c["now"]:.1f}%</b> of teams</div></div>{spark}</div>')


def _year_section(year, info, type_map, label):
    if not year:
        return ""
    then, now = meta_pulse.month_label(year["then"]), meta_pulse.month_label(year["now"])
    rows = lambda top: "".join(_year_row(n, r, u, info, type_map, label) for n, r, u in top)
    tops = (f'<div class="mp-panel mp-list"><div class="mp-board-title">Top 5, then and now</div><div class="mp-year-cols">'
            f'<div><div class="mp-year-k">{escape(then)}</div><div>{rows(year["top_then"])}</div></div>'
            f'<div><div class="mp-year-k now">{escape(now)}</div><div>{rows(year["top_now"])}</div></div></div></div>')
    climbs = "".join(_mover_row(c, info, type_map, label, True) for c in year["climbs"])
    drops = "".join(_mover_row(c, info, type_map, label, False) for c in year["drops"])
    movers = (f'<div class="mp-panel mp-list"><div class="mp-board-title">Biggest changes over the year</div>'
              + (f'<div class="mp-year-k up">Climbed</div>{climbs}' if climbs else "")
              + (f'<div class="mp-year-k down">Dropped</div>{drops}' if drops else "") + "</div>")
    return _sec("A year on", f"{then} vs {now}") + f'<div class="mp-duo">{tops}{movers}</div>'


def _weather_section(weather, info, type_map, label):
    if not weather:
        return ""
    from metamatch.sprites import get_type_icon
    cards = ""
    for w in weather:
        color = type_map.get(w["type"], {}).get("color", "#00d4ff")
        glyph = get_type_icon(w["type"])
        icon = f'<span class="mp-wx-ico"><i style="background-image:url({glyph})"></i></span>' if glyph else ""
        weather_word = w["label"].lower()
        setters = ""
        for n, u in w["setters"]:
            sprite = _partner(info.get(n) or n, type_map, label, extra=[f"Sets {weather_word} on <b>{u:.1f}%</b> of teams"])
            setters += (f'<span class="mp-wx-setter">{sprite}'
                        f'<span><b>{escape(n)}</b><small>{u:.1f}% of teams</small></span></span>')
        partners = "".join(
            _partner(info.get(n) or n, type_map, label,
                     extra=[f"On <b>{share * 100:.0f}%</b> of {w['label'].lower()} teams",
                            f"<b>{lift:.0f}x</b> more often than chance"])
            for n, share, lift in w["partners"][:5])
        cards += (f'<div class="mp-trend mp-wx" style="{_vars(color)}"><div class="mp-wx-head">{icon}'
                  f'<span class="mp-name">{escape(w["label"])}</span></div>'
                  f'<div class="mp-wx-setters">{setters}</div>'
                  + (f'<div class="mp-wx-k">Usually with</div><div class="mp-wx-mates">{partners}</div>' if partners else "")
                  + "</div>")
    return _sec("Weather", "Weather on the ladder") + f'<div class="mp-grid3">{cards}</div>'


def _trend_sections(trends, format_id, month, type_map, extras=None):
    fmt = config.format_info(format_id)
    rating = fmt["stats"].rsplit("-", 1)[-1]
    types = trends["types"]
    info, label = trends.get("info") or {}, fmt["label"]
    extras = extras or {}
    more = extras.get("info") or {}
    html = _speed_section(extras.get("speed"), more, type_map, format_id, label)
    leads = _leads_panel(trends["leads"], types, type_map, info, label)
    favs = _favorites_panel(trends["favorites"], types, type_map, rating, info, label)
    if leads and favs:
        html += _sec("Team preview", "Leads and the top of the ladder")
        html += f'<div class="mp-duo">{leads}{favs}</div>'
    elif leads or favs:
        html += _sec("Team preview", "Leads to expect" if leads else "Top players' picks")
        html += f'<div class="mp-solo">{leads or favs}</div>'
    if trends["sets"]:
        html += _sec("Sets", "How sets changed this month")
        html += f'<div class="mp-grid3">{"".join(_trend_card(t, types, type_map) for t in trends["sets"])}</div>'
    if trends["cores"]:
        html += _sec("Teams", "Rising cores")
        html += f'<div class="mp-grid4">{"".join(_core_card(c, types, type_map) for c in trends["cores"])}</div>'
    html += _weather_section(extras.get("weather"), more, type_map, label)
    # Only for months before the set history starts; a format's first months just have nothing to compare yet
    stored = sorted(meta_trends.sets_history().get(format_id, {}))
    if not trends["sets"] and stored and month < stored[0]:
        html += '<div class="mp-quiet">Set changes, top players&#39; picks and rising cores start in ' \
                f'{escape(meta_pulse.month_label(stored[0]))}.</div>'
    html += _year_section(extras.get("year"), more, type_map, label)
    return html


@st.cache_data(show_spinner=False, max_entries=24)
def _team_report(raw_text, format_id, month):
    from metamatch.team import readTeam
    team, _ = readTeam(raw_text, format_id)
    return meta_trends.team_report(team, format_id, month)


def _threat_line(t, ok_word):
    answer = (f'<span class="ok">{escape(ok_word)} {escape(t["answers"][0])}</span>' if t["answers"]
              else '<span class="bad">nobody on the team beats it</span>')
    rank = f'#{t["rank"]}' + (f', up from #{t["prev_rank"]}' if t["prev_rank"] else ", new")
    return (f'<div class="mp-threat"><span class="mp-mate" style="{_sprite_bg(t["name"])}"></span>'
            f'<div style="min-width:0"><b>{escape(t["name"])}</b><small>{rank}</small><br>{answer}</div></div>')


def _team_card(team, report, link=True):
    pct = round(100 * report["answered"] / report["total"]) if report["total"] else 0
    names = team.get("pokemon_names") or []
    strip = "".join(f'<span class="mp-mate" style="{_sprite_bg(n)}"></span>' for n in names[:6])
    lines = []
    if report["new"]:
        lines.append('<div class="mp-team-k">New in the top 12</div>' + "".join(_threat_line(t, "beaten by your") for t in report["new"][:2]))
    if report["rising"]:
        lines.append('<div class="mp-team-k">Rising, and you have one answer at most</div>'
                     + "".join(_threat_line(t, "only beaten by your") for t in report["rising"][:2]))
    if not lines:
        lines.append('<div class="mp-quiet">No new or climbing threats it struggles with this month.</div>')
    title = escape(team.get("name") or ", ".join(names[:3]))
    return (f'<div class="mp-team"><div class="mp-team-top"><div class="mp-ring" style="--p:{pct}"><span>{report["answered"]}/{report["total"]}</span></div>'
            f'<div style="min-width:0"><div class="mp-team-name">{title}</div>'
            f'<div class="mp-team-sub">beats {report["answered"]} of this month&#39;s top {report["total"]} threats</div>'
            f'<div class="mp-strip">{strip}</div></div></div>'
            f'<div class="mp-team-lines">{"".join(lines)}</div>'
            + (f'<a class="mp-team-open" href="team?t={escape(team["id"])}" target="_self">Open its dashboard →</a>' if link else "")
            + '</div>')


@st.fragment
def _teams_section(format_id, month, team_page=None):
    """Saved teams (or recent ones) in this format against this month's top threats. The calc runs on request.
    With team_page each card links to its dashboard through st.page_link, which keeps the session (a plain link
    reloads the page)."""
    from metamatch import storage
    teams = [t for t in storage.list_teams_detailed() if t.get("format") == format_id][:3]
    if not teams:
        teams = [t for t in storage.recent_teams(6) if t.get("format") == format_id][:3]
    if not teams:
        return
    from metamatch import since_visit
    from metamatch.tabs import tab_since_visit
    # The Since your last visit cards at the top of Home already show these teams against this edition
    if tab_since_visit.covers(t["id"] for t in teams):
        return
    st.html(_sec("Run the gauntlet", "Can your teams handle this month's top 12?"))
    key = f"mf_teams_{format_id}_{month}"
    # Teams those cards already ran this edition show straight away, without the button
    done = [since_visit.ready(t["raw_text"], format_id, month) for t in teams]
    if not st.session_state.get(key) and not all(done):
        st.button("Check my teams against this month", icon=":material/shield:", key=f"btn_{key}",
                  on_click=lambda: st.session_state.update({key: True}))
        return
    if all(done):
        reports = done
    else:
        with st.spinner("Running each team against this month's top threats..."):
            reports = [_team_report(t["raw_text"], format_id, month) for t in teams]
    # Each run is the baseline the next edition's Since your last visit card compares with
    tab_since_visit.remember(teams, reports, [month] * len(teams))
    if team_page is None:
        st.html(f'<div class="mp-teams">{"".join(_team_card(t, r) for t, r in zip(teams, reports))}</div>')
        return
    for col, t, r in zip(st.columns(3, gap="small"), teams, reports):
        with col:
            st.html(_team_card(t, r, link=False))
            st.page_link(team_page, label="Open its dashboard", icon=":material/arrow_forward:", query_params={"t": t["id"]})


def render(format_id, type_map, team_page=None):
    months = sorted(meta_pulse.load_history().get(format_id, {}), reverse=True)
    if not months:   # no usage history for this format: nothing to show, and no picker on its own
        return
    by_rank = meta_pulse.rank_only(format_id)
    # The newest edition on record, even if the stats manifest lags behind the history file; the game's ranked ladder
    # has weekly snapshots instead of months
    latest = months[0] if by_rank else max(m for m in (meta_pulse.current_month(), months[0]) if m)
    fmt = config.format_info(format_id)
    rating = fmt["stats"].rsplit("-", 1)[-1]
    period = "week" if by_rank else "month"
    # Title on the left; on the right one row of status chips and the month picker (the paper's edition), lined up
    # with the tagline, and one divider under both
    head_col, pick_col = st.columns([4.4, 4], vertical_alignment="bottom")
    with pick_col:
        with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", gap="small"):
            chip_slot = st.empty()
            st.html('<style>[class*="st-key-mf_month_"]{max-width:170px}'
                    '[class*="st-key-mf_month_"] [data-testid="stSelectbox"] [role="group"]{border-radius:999px !important;'
                    'min-height:32px;padding-left:8px;background:rgba(0,212,255,0.06) !important;'
                    'border:1px solid rgba(0,212,255,0.35) !important;transition:border-color .15s ease}'
                    '[class*="st-key-mf_month_"] [data-testid="stSelectbox"] [role="group"]:hover{border-color:rgba(0,212,255,0.6) !important}'
                    '[class*="st-key-mf_month_"] input{font-weight:700 !important;font-size:0.85rem !important;'
                    'color:#dff9ff !important;background:transparent !important}'
                    '[class*="st-key-mf_month_"] svg{color:#00d4ff}</style>', width="content")
            month = st.selectbox("Edition", months, format_func=lambda m: meta_pulse.edition_label(format_id, m),
                                 key=f"mf_month_{format_id}", label_visibility="collapsed", width=170)
    cards, rows = _section(format_id, month)
    if not cards:
        return
    # How many teams the rating cutoff's numbers rest on (known for the month the stats files are from); a small
    # sample is flagged. Not the format's battle count: that includes every rating, the cutoff weights most of it out
    count = meta_pulse.effective_teams(format_id) if month == meta_pulse.current_month() and not by_rank else None
    # The month itself is in the picker beside them, so the chips don't repeat it
    chips = ['<span class="mp-chip"><span class="mp-live"></span><b>Live</b></span>'] if month == latest else []
    if by_rank:
        chips.append('<span class="mp-chip" title="From the game&#39;s own ranked Battle Data, which ranks Pokémon '
                     'without usage shares"><b>In-game</b> ranked</span>')
    else:
        chips.append(f'<span class="mp-chip" title="Stats from players rated {rating} and up on the Showdown ladder">'
                     f'<b>{rating}+</b> Elo</span>')
    if count:
        chips.append(f'<span class="mp-chip" title="About {meta_pulse.teams_label(count)} teams from players rated {rating} '
                     f'and up this month">about <b>{meta_pulse.teams_label(count)}</b> teams</span>')
        if count < meta_pulse.SMALL_SAMPLE:
            chips.append('<span class="mp-chip mp-chip-warn" title="Few teams at this rating, so a handful of players can '
                         'swing these numbers">Small sample</span>')
    # The format MetaFlash is showing sits beside its title as a badge, so it's clear the Home picker drives it
    shown = ("Gen 9 " if config.format_game(format_id) == "sv" else "") + fmt["label"]
    style = ('<style>.mp-titlerow{display:flex;align-items:center;gap:12px;flex-wrap:wrap}'
             '.mp-fmt{display:inline-flex;align-items:center;padding:3px 12px;border-radius:999px;font-size:0.92rem;'
             'font-weight:700;color:#dff9ff;background:rgba(0,212,255,0.12);border:1px solid rgba(0,212,255,0.5);'
             'box-shadow:0 0 10px rgba(0,212,255,0.14)}'
             '.mp-chips{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:6px}'
             '.mp-chip{display:inline-flex;align-items:center;gap:6px;padding:5px 11px;border-radius:999px;font-size:0.78rem;'
             'color:#aab3c5;background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.1);white-space:nowrap}'
             '.mp-chip b{color:#e8ecf3;font-weight:700}.mp-chip .mp-live{margin-right:0}'
             '.mp-chip-warn{color:#ffd866;border-color:rgba(255,216,102,0.4);background:rgba(255,216,102,0.08);cursor:help}'
             '.mp-head.mp-nl::after{display:none}.mp-rule{height:1px;margin:10px 0 0;background:linear-gradient(90deg, rgba(0,212,255,0.7), rgba(0,255,204,0.25) 40%, transparent)}'
             '</style>')
    chip_slot.html(CSS + style + f'<div class="mp-chips">{"".join(chips)}</div>', width="content")
    with head_col:
        st.html(CSS + style + f'<div class="mp-head mp-nl" style="margin-bottom:0;padding-bottom:0"><div><div class="mp-kicker">'
                f'{f"This {period} on the ladder" if month == latest else f"Past {period}"}</div>'
                f'<div class="mp-titlerow"><div class="mp-title">MetaFlash</div><span class="mp-fmt">{escape(shown)}</span></div>'
                f'<div class="mp-tag">The ladder&#39;s biggest stories {"this" if month == latest else "that"} {period}.</div></div></div>')
    st.html(style + '<div class="mp-rule"></div>')
    lead = meta_pulse.featured_index(cards)
    stories = [c for i, c in enumerate(cards) if i != lead][:6]
    label = fmt["label"]
    mag = (f'<div class="mp-mag" style="margin-top:16px">{_feature(cards[lead], type_map, label, format_id)}'
           f'{_board(rows, type_map, label)}</div>')
    grid = f'<div class="mp-stories">{"".join(_card(c, type_map, label) for c in stories)}</div>'
    credit = ""
    if config.source(format_id) == "ingame":
        from metamatch.ingame import ATTRIBUTION, SITE_URL
        # The source asks for credit; the app and the data are both unofficial
        credit = (f'<div class="mp-credit"><span><span class="k">Data</span>'
                  f'<a href="{SITE_URL}" target="_blank" rel="noopener" title="{escape(ATTRIBUTION)}">'
                  'Pokémon Champions Battle Data ↗</a><i class="dot"></i>'
                  '<span>Unofficial, not affiliated with The Pokémon Company</span></span></div>')
    trio_html = (_trios_section(format_id, type_map) + _brings_section(format_id, type_map)
                 if by_rank and month == latest else "")
    from metamatch.tabs import reg_brief   # Champions: what the live regulation added and who climbed since
    reg_html = reg_brief.section(format_id, month, type_map) if by_rank and month == latest else ""
    st.html(CSS + mag + grid + reg_html + trio_html
            + _trend_sections(_trends(format_id, month), format_id, month, type_map, _extras(format_id, month)) + credit)
    from metamatch import storage
    if storage.enabled() and month == latest:
        _teams_section(format_id, month, team_page)
