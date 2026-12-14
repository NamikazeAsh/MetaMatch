"""
Team banner at the top of the team page: the archetype and the jobs the team covers, one raised card per Pokemon
(sprite with its held item, typing and Tera as icons, ability, moves; spread, matchups and Speed on hover), and
four team stats. Every number comes from the Threat Board, the type chart and real Speed against ladder spreads.
"""
import dataclasses
import json
from html import escape

import streamlit as st

from metamatch import config
from metamatch.sprites import get_item_icon, get_sprite, get_tera_icon, get_type_icon
from metamatch.engine.calc import CalcUnavailable

TYPES = ["Normal", "Fire", "Water", "Electric", "Grass", "Ice", "Fighting", "Poison", "Ground",
         "Flying", "Psychic", "Bug", "Rock", "Ghost", "Dragon", "Dark", "Steel", "Fairy"]
ROLE_CHIPS = [("Hazard Setter", "Hazard setter"), ("Hazard Remover", "Hazard removal"), ("Pivot", "Pivots"),
              ("Priority User", "Priority")]
CORE = {"Hazard Setter", "Hazard Remover", "Pivot"}
FAST = 0.9   # outspeeds at least this share of the top 25's ladder sets

STYLE = """
<style>
.bn { position:relative; border-radius:18px; margin:4px 0 6px; border:1px solid rgba(0,212,255,0.22);
  background:radial-gradient(circle at 85% 15%, rgba(119,102,238,0.16), transparent 45%),
             linear-gradient(135deg, rgba(0,212,255,0.08), rgba(255,255,255,0.015) 55%); }
.bn-top { padding:22px 26px 12px; display:grid; grid-template-columns:minmax(0, 1fr) auto; gap:22px; align-items:center; }
/* Team score: a ring beside the archetype, its eight parts in a fold under the stats */
.bn-score { display:flex; align-items:center; gap:14px; padding:12px 18px 12px 12px; border-radius:20px; min-width:0;
  background:linear-gradient(145deg, #1b2130, #141924); border:1px solid color-mix(in srgb, var(--sc) 35%, transparent);
  box-shadow:10px 10px 24px rgba(0,0,0,0.45), inset 1px 1px 0 rgba(255,255,255,0.05), 0 0 28px -10px var(--sc); }
.bn-gauge { --p:0; width:84px; height:84px; border-radius:50%; flex-shrink:0; display:grid; place-items:center;
  background:conic-gradient(var(--sc) calc(var(--p) * 1%), rgba(255,255,255,0.07) 0); }
.bn-gauge span { width:68px; height:68px; border-radius:50%; background:#141a26; display:grid; place-items:center; align-content:center;
  box-shadow:inset 0 2px 8px rgba(0,0,0,0.5); }
.bn-gauge b { font-weight:900; font-size:1.65rem; line-height:1; color:#fff; font-variant-numeric:tabular-nums; }
.bn-gauge small { font-size:0.62rem; font-weight:700; color:#8a93a6; margin-top:2px; }
.bn-score .bn-txt { max-width:22ch; }
.bn-score .bn-lbl { color:color-mix(in srgb, var(--sc) 70%, #fff); }
.bn-score { position:relative; cursor:help; outline:none; transition:box-shadow .15s ease, border-color .15s ease; }
.bn-score:hover, .bn-score:focus { border-color:color-mix(in srgb, var(--sc) 65%, transparent);
  box-shadow:10px 10px 24px rgba(0,0,0,0.45), inset 1px 1px 0 rgba(255,255,255,0.05), 0 0 34px -8px var(--sc); }
.bn-hint { font-size:0.7rem; font-weight:700; color:color-mix(in srgb, var(--sc) 60%, #8a93a6); margin-top:4px; }
/* The breakdown: a hover card under the ring, opened by tap or keyboard focus too */
.bn-pop { position:absolute; right:0; top:calc(100% + 12px); width:min(500px, 92vw); z-index:60; padding:14px 16px 12px;
  border-radius:18px; cursor:default; text-align:left;
  background:linear-gradient(165deg, color-mix(in srgb, var(--sc) 9%, #151b28), #121722 65%);
  border:1px solid color-mix(in srgb, var(--sc) 38%, transparent); box-shadow:0 20px 44px rgba(0,0,0,0.7);
  opacity:0; visibility:hidden; transform:translateY(6px); transition:opacity .14s ease, transform .14s ease, visibility .14s;
  pointer-events:none; }
.bn-pop::before { content:""; position:absolute; right:46px; bottom:100%; border:8px solid transparent;
  border-bottom-color:color-mix(in srgb, var(--sc) 38%, transparent); }
.bn-score:hover .bn-pop, .bn-score:focus .bn-pop { opacity:1; visibility:visible; transform:translateY(0); pointer-events:auto; }
.bn-g { --gc:#00d4ff; }
.bn-g.build { --gc:#9a8cff; margin-top:12px; padding-top:12px; border-top:1px solid rgba(255,255,255,0.07); }
.bn-gh { display:flex; align-items:center; gap:10px; margin-bottom:6px; }
.bn-gi { width:26px; height:26px; flex-shrink:0; border-radius:8px; background:color-mix(in srgb, var(--gc) 18%, #141924); position:relative; }
.bn-gi::after { content:""; position:absolute; inset:5px; background:var(--gc); -webkit-mask:var(--ic) center / contain no-repeat;
  mask:var(--ic) center / contain no-repeat; }
.bn-gt { font-weight:800; font-size:0.86rem; color:#fff; }
.bn-gp { margin-left:auto; font-weight:900; color:#fff; font-variant-numeric:tabular-nums; }
.bn-gp small { color:#8a93a6; font-weight:700; font-size:0.74rem; }
.bn-r { display:grid; grid-template-columns:minmax(0, 1fr) 96px 54px; gap:10px; align-items:center; padding:4px 0 4px 36px; }
.bn-r .l { font-size:0.8rem; color:#d6dbe6; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.bn-r .bar { height:5px; border-radius:999px; background:rgba(255,255,255,0.08); overflow:hidden; }
.bn-r .bar i { display:block; height:100%; border-radius:999px; }
.bn-r b { font-size:0.8rem; font-weight:800; color:#fff; text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
.bn-r b small { color:#8a93a6; font-weight:700; }
.bn-r.weak .l { color:#ffd866; font-weight:700; }
.bn-rw { padding:0 0 6px 36px; font-size:0.74rem; line-height:1.45; color:#e8d9a8; }
.bn-pn { margin-top:10px; font-size:0.7rem; color:#8a93a6; line-height:1.4; }
.bn-g.fight .bn-gi { --ic:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22black%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M14.5%2017.5%203%206V3h3l11.5%2011.5%22/%3E%3Cpath%20d%3D%22m13%2019%206-6%22/%3E%3Cpath%20d%3D%22m16%2016%204%204%22/%3E%3Cpath%20d%3D%22m19%2021%202-2%22/%3E%3Cpath%20d%3D%22M9.5%206.5%2021%2018v3h-3l-1.5-1.5%22/%3E%3C/svg%3E"); }
.bn-g.build .bn-gi { --ic:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22black%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%223%22%20y%3D%223%22%20width%3D%227%22%20height%3D%227%22%20rx%3D%221.5%22/%3E%3Crect%20x%3D%2214%22%20y%3D%223%22%20width%3D%227%22%20height%3D%227%22%20rx%3D%221.5%22/%3E%3Crect%20x%3D%223%22%20y%3D%2214%22%20width%3D%227%22%20height%3D%227%22%20rx%3D%221.5%22/%3E%3Crect%20x%3D%2214%22%20y%3D%2214%22%20width%3D%227%22%20height%3D%227%22%20rx%3D%221.5%22/%3E%3C/svg%3E"); }
.bn-k { font-size:0.7rem; font-weight:800; letter-spacing:2.4px; text-transform:uppercase; color:#00d4ff; }
.bn-t { font-weight:900; font-size:2.6rem; line-height:1.05; letter-spacing:-0.5px; margin-top:4px;
  background:linear-gradient(90deg, #ffffff 0%, #9cf1ff 55%, #00ffcc 100%); -webkit-background-clip:text; background-clip:text; color:transparent;
  filter:drop-shadow(0 0 18px rgba(0,212,255,0.25)); }
.bn-chips { display:flex; flex-wrap:wrap; gap:6px; margin-top:12px; }
.bn-chips.bn-acts { margin-top:8px; }
.bn-chip { font-size:0.74rem; font-weight:700; padding:3px 10px; border-radius:999px; border:1px solid; }
.bn-chip.ok { color:#5fd38d; background:rgba(95,211,141,0.12); border-color:rgba(95,211,141,0.28); }
.bn-chip.no { color:#ffd866; background:rgba(255,216,102,0.10); border-color:rgba(255,216,102,0.28); }
/* Share: a cyan pill at the end of the chips row; clicking copies the team's share link */
.bn-share { display:inline-flex; align-items:center; gap:6px; font:inherit; font-size:0.74rem; font-weight:800; cursor:pointer;
  padding:3px 12px 3px 9px; border-radius:999px; color:#7fe6ff; background:rgba(0,212,255,0.10); border:1px solid rgba(0,212,255,0.35);
  transition:background .15s ease, border-color .15s ease, color .15s ease; }
.bn-share:hover, .bn-share:focus-visible { color:#fff; background:rgba(0,212,255,0.2); border-color:rgba(0,212,255,0.7); outline:none; }
.bn-share i { width:13px; height:13px; background:currentColor; flex-shrink:0;
  -webkit-mask:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22black%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M10%2013a5%205%200%200%200%207.54.54l3-3a5%205%200%200%200-7.07-7.07l-1.72%201.71%22/%3E%3Cpath%20d%3D%22M14%2011a5%205%200%200%200-7.54-.54l-3%203a5%205%200%200%200%207.07%207.07l1.71-1.71%22/%3E%3C/svg%3E") center / contain no-repeat;
  mask:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22black%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M10%2013a5%205%200%200%200%207.54.54l3-3a5%205%200%200%200-7.07-7.07l-1.72%201.71%22/%3E%3Cpath%20d%3D%22M14%2011a5%205%200%200%200-7.54-.54l-3%203a5%205%200%200%200%207.07%207.07l1.71-1.71%22/%3E%3C/svg%3E") center / contain no-repeat; }
.bn-share.done { color:#5fd38d; background:rgba(95,211,141,0.12); border-color:rgba(95,211,141,0.45); }
.bn-pp { display:inline-flex; margin:0; }
.bn-share.bn-copy i { -webkit-mask-image:var(--ic-copy); mask-image:var(--ic-copy); }
.bn-share.bn-paste i { -webkit-mask-image:var(--ic-out); mask-image:var(--ic-out); }
.bn-team { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:14px; padding:4px 22px 16px; }
.bn-tile { position:relative; display:grid; grid-template-columns:88px minmax(0, 1fr); grid-template-rows:1fr auto; gap:10px 14px;
  align-items:stretch; border-radius:18px;
  padding:14px 14px 12px; min-width:0; outline:none;
  background:radial-gradient(circle at 12% 30%, var(--tc33), transparent 46%), linear-gradient(145deg, #1c2232, #141924);
  border:1px solid rgba(255,255,255,0.06);
  box-shadow:10px 10px 24px rgba(0,0,0,0.45), -6px -6px 16px rgba(255,255,255,0.025), inset 1px 1px 0 rgba(255,255,255,0.05);
  transition:transform .15s ease, box-shadow .15s ease; }
.bn-tile:hover, .bn-tile:focus-visible { transform:translateY(-4px); z-index:20;
  box-shadow:12px 14px 28px rgba(0,0,0,0.5), inset 1px 1px 0 rgba(255,255,255,0.06), 0 0 0 1px var(--tc88); }
.bn-ped { position:relative; width:88px; height:88px; border-radius:50%; display:grid; place-items:center; margin-top:2px;
  background:radial-gradient(circle at 50% 60%, var(--tc33), rgba(0,0,0,0.25) 70%);
  box-shadow:inset 0 -8px 16px rgba(0,0,0,0.35), inset 0 2px 0 rgba(255,255,255,0.05), 0 0 0 1px rgba(255,255,255,0.05); }
.bn-ped > img { width:80px; height:80px; object-fit:contain; transition:transform .15s ease;
  filter:drop-shadow(0 6px 8px rgba(0,0,0,0.55)) drop-shadow(0 0 10px var(--tc88)); }
.bn-tile:hover .bn-ped > img { transform:scale(1.06) translateY(-2px); }
.bn-body { display:flex; flex-direction:column; min-width:0; }
.bn-nm { font-weight:800; color:#fff; font-size:1.02rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.bn-icons { display:flex; align-items:center; gap:6px; margin-top:6px; }
.bn-sep { width:1px; height:20px; background:rgba(255,255,255,0.12); margin:0 3px; }
.bn-ico { position:relative; display:inline-grid; place-items:center; outline:none; cursor:help; flex-shrink:0; }
.bn-tip { position:absolute; bottom:calc(100% + 7px); left:50%; transform:translateX(-50%) translateY(3px); white-space:nowrap;
  font-size:0.68rem; font-weight:700; color:#fff; background:#0b0f17; border:1px solid rgba(255,255,255,0.14); padding:3px 8px;
  border-radius:7px; opacity:0; visibility:hidden; transition:opacity .12s ease, transform .12s ease, visibility .12s; pointer-events:none;
  z-index:45; box-shadow:0 6px 16px rgba(0,0,0,0.5); }
.bn-ico:hover .bn-tip, .bn-ico:focus .bn-tip { opacity:1; visibility:visible; transform:translateX(-50%) translateY(0); }
.bn-type { width:28px; height:28px; border-radius:50%; transition:transform .12s ease;
  background:radial-gradient(circle at 35% 30%, color-mix(in srgb, var(--c) 75%, #fff), var(--c) 60%);
  box-shadow:0 0 12px -3px var(--c), inset 0 -3px 5px rgba(0,0,0,0.25), inset 0 1px 0 rgba(255,255,255,0.3); }
.bn-type:hover { transform:scale(1.12); }
.bn-type i { display:block; width:15px; height:15px; background-size:contain; background-repeat:no-repeat; background-position:center;
  filter:drop-shadow(0 1px 1px rgba(0,0,0,0.35)); }
.bn-type.sm { width:22px; height:22px; } .bn-type.sm i { width:12px; height:12px; }
.bn-tera img { width:32px; height:32px; filter:drop-shadow(0 0 7px var(--c)); transition:transform .12s ease; }
.bn-tera:hover img { transform:scale(1.12) rotate(-6deg); }
.bn-item { position:absolute; right:-6px; bottom:-4px; width:36px; height:36px; border-radius:50%;
  background:radial-gradient(circle at 40% 32%, #58627a, #2e3648 70%); border:1px solid rgba(255,255,255,0.28);
  box-shadow:0 4px 12px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.08); }
.bn-item img { width:26px; height:26px; image-rendering:pixelated; }
.bn-ability { display:inline-flex; align-items:center; gap:6px; align-self:flex-start; font-size:0.74rem; font-weight:600; color:#d6dbe6;
  padding:3px 10px 3px 8px; border-radius:999px; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.08); margin-top:8px;
  max-width:100%; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.bn-ability::before { content:""; width:6px; height:6px; border-radius:50%; background:#7fe6ff; flex-shrink:0; }
.bn-abw { align-self:flex-start; max-width:100%; margin-top:8px; }
.bn-abw .bn-ability { margin-top:0; }
.bn-abw:hover .bn-ability, .bn-abw:focus .bn-ability { border-color:rgba(127,230,255,0.45); color:#fff; }
.bn-tip.wide { left:0; transform:translateY(3px); width:230px; white-space:normal; font-weight:500; line-height:1.4;
  padding:7px 10px; color:#d6dbe6; }
.bn-tip.wide b { display:block; color:#fff; font-weight:800; margin-bottom:2px; }
.bn-abw:hover .bn-tip.wide, .bn-abw:focus .bn-tip.wide { transform:translateY(0); }
.bn-moves { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:4px; margin-top:auto; padding-top:10px; }
.bn-mv { font-size:0.72rem; color:#e6eaf2; padding:4px 8px; border-radius:8px; background:rgba(255,255,255,0.045);
  border:1px solid rgba(255,255,255,0.06); border-left:3px solid var(--mc); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
/* The moves run under both the sprite and the name, so each name has room for one line */
.bn-tile > .bn-moves { grid-column:1 / -1; padding-top:0; margin-top:0; }
.bn-hover { position:absolute; left:14px; right:14px; top:calc(100% + 8px); z-index:30; padding:12px 14px; border-radius:14px;
  background:linear-gradient(160deg, color-mix(in srgb, var(--tcx) 16%, #141a26), #141a26 60%);
  border:1px solid color-mix(in srgb, var(--tcx) 50%, transparent); box-shadow:0 14px 32px rgba(0,0,0,0.6);
  opacity:0; visibility:hidden; transform:translateY(4px); transition:opacity .14s ease, transform .14s ease, visibility .14s; pointer-events:none; }
.bn-hover::before { content:""; position:absolute; left:40px; bottom:100%; border:7px solid transparent;
  border-bottom-color:color-mix(in srgb, var(--tcx) 50%, transparent); }
.bn-tile:hover .bn-hover, .bn-tile:focus-visible .bn-hover { opacity:1; visibility:visible; transform:translateY(0); }
.bn-tile:has(.bn-ico:hover) .bn-hover { opacity:0; visibility:hidden; }
.bn-hk { font-size:0.62rem; font-weight:800; letter-spacing:0.1em; text-transform:uppercase; color:#8a93a6; }
.bn-hl { font-size:0.82rem; color:#d6dbe6; margin:2px 0 8px; }
.bn-hl b { color:#fff; }
.bn-names { display:flex; flex-wrap:wrap; gap:4px; margin:4px 0 8px; }
.bn-names span { font-size:0.7rem; padding:2px 8px; border-radius:999px; background:rgba(95,211,141,0.12); color:#8ff0b5; border:1px solid rgba(95,211,141,0.25); }
.bn-names.bad span { background:rgba(255,123,123,0.10); color:#ffb0b0; border-color:rgba(255,123,123,0.25); }
.bn-sls { display:grid; gap:4px; margin:4px 0 8px; }
.bn-sl { display:flex; align-items:center; gap:7px; font-size:0.78rem; color:#d6dbe6; line-height:1.3; }
.bn-sl .sp-ic { font-family:'Material Symbols Rounded'; font-style:normal; font-weight:normal; font-feature-settings:'liga';
  flex-shrink:0; width:20px; height:20px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center;
  font-size:13px; line-height:1; color:var(--k); background:color-mix(in srgb, var(--k) 16%, transparent); }
.bn-stats { display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:14px; padding:4px 22px 22px; }
.bn-stat { padding:16px 18px; display:flex; gap:14px; align-items:center; min-width:0; border-radius:16px;
  background:linear-gradient(145deg, #1b2130, #141924); border:1px solid rgba(255,255,255,0.06);
  box-shadow:10px 10px 24px rgba(0,0,0,0.45), -6px -6px 16px rgba(255,255,255,0.025), inset 1px 1px 0 rgba(255,255,255,0.05);
  transition:transform .15s ease, box-shadow .15s ease; }
.bn-stat:hover { transform:translateY(-3px); box-shadow:12px 14px 28px rgba(0,0,0,0.5), inset 1px 1px 0 rgba(255,255,255,0.06), 0 0 0 1px rgba(0,212,255,0.18); }
.bn-ring { --p:0; width:56px; height:56px; border-radius:50%; flex-shrink:0; display:grid; place-items:center;
  background:conic-gradient(#5fd38d calc(var(--p) * 1%), rgba(255,255,255,0.08) 0); }
.bn-ring span { width:44px; height:44px; border-radius:50%; background:#141a26; display:grid; place-items:center; font-weight:900; font-size:0.82rem; color:#fff; }
.bn-big { font-weight:900; font-size:1.7rem; color:#fff; line-height:1; flex-shrink:0; font-variant-numeric:tabular-nums; }
.bn-big small { font-size:0.9rem; color:#8a93a6; font-weight:700; }
.bn-lbl { font-size:0.7rem; font-weight:800; letter-spacing:0.1em; text-transform:uppercase; color:#8a93a6; }
.bn-txt { font-size:0.84rem; color:#d6dbe6; margin-top:2px; }
.bn-wk { display:inline-flex; align-items:center; gap:5px; font-size:0.74rem; font-weight:700; color:#e6eaf2; margin:4px 8px 0 0; }
.bn-wk.in { margin:0 2px; }
.bn-fast { display:flex; flex-shrink:0; }
.bn-fast img { width:34px; height:34px; object-fit:contain; margin-right:-6px; }
@media (max-width: 1100px) { .bn-team { grid-template-columns:repeat(2, minmax(0, 1fr)); } .bn-stats { grid-template-columns:repeat(2, minmax(0, 1fr)); } }
@media (max-width: 640px) { .bn-team, .bn-stats { grid-template-columns:minmax(0, 1fr); padding:4px 14px 14px; } .bn-t { font-size:2rem; }
  .bn-top { grid-template-columns:minmax(0, 1fr); padding:18px 16px 10px; }
  .bn-pop { left:0; right:auto; width:auto; min-width:100%; } .bn-pop::before { right:auto; left:40px; }
  .bn-r { grid-template-columns:minmax(0, 1fr) 52px 62px; gap:8px; padding-left:0; } .bn-rw { padding-left:0; } }
@media (prefers-reduced-motion: reduce) { .bn-tile, .bn-stat, .bn-ped > img { transition:none; } .bn-tile:hover, .bn-stat:hover { transform:none; } }
/* The banner is drawn in parts so each card can hold its edit button: the panel and the card grid are keyed
   Streamlit containers, styled like the .bn panel and .bn-team grid */
.st-key-bn_wrap { position:relative; border-radius:18px; margin:4px 0 6px; border:1px solid rgba(0,212,255,0.22); gap:0 !important;
  background:radial-gradient(circle at 85% 15%, rgba(119,102,238,0.16), transparent 45%),
             linear-gradient(135deg, rgba(0,212,255,0.08), rgba(255,255,255,0.015) 55%); }
.st-key-bn_grid { display:grid !important; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:14px !important; padding:4px 22px 16px; }
.st-key-bn_grid > * { min-width:0; }
div[class*="st-key-bn_cell_"] { position:relative; gap:0 !important; height:100%; }
div[class*="st-key-bn_cell_"] > div:first-child, div[class*="st-key-bn_cell_"] > div:first-child > div,
div[class*="st-key-bn_cell_"] .bn-tile { height:100%; }
div[class*="st-key-bn_cell_"] .bn-nm { padding-right:30px; }
/* Edit: a small round pencil in the card's corner, shown on hover or focus (always on touch screens) */
div[class*="st-key-bn_edit_"] { position:absolute !important; top:12px; right:12px; width:auto !important; z-index:4;
  opacity:0; transition:opacity .15s ease, transform .15s ease; }
div[class*="st-key-bn_cell_"]:hover div[class*="st-key-bn_edit_"], div[class*="st-key-bn_edit_"]:has(button:focus-visible) {
  opacity:1; transform:translateY(-4px); z-index:21; }
@media (hover:none) { div[class*="st-key-bn_edit_"] { opacity:1; } }
div[class*="st-key-bn_edit_"] button { width:32px !important; height:32px !important; min-height:32px !important; padding:0 !important;
  border-radius:50% !important; color:#7fe6ff !important; background:rgba(14,19,29,0.88) !important;
  border:1px solid rgba(0,212,255,0.38) !important; box-shadow:0 4px 12px rgba(0,0,0,0.45), 0 0 14px -6px #00d4ff !important; }
div[class*="st-key-bn_edit_"] button:hover { color:#fff !important; background:rgba(0,212,255,0.22) !important;
  border-color:rgba(0,212,255,0.7) !important; }
div[class*="st-key-bn_edit_"] button p, div[class*="st-key-bn_edit_"] button span { font-size:1rem !important; }
/* Add a Pokémon: a dashed card in the next free slot */
div[class*="st-key-bn_add"], div[class*="st-key-bn_add"] > div { height:100%; }
div[class*="st-key-bn_add"] button { width:100% !important; height:100% !important; min-height:150px !important; border-radius:18px !important;
  border:1.5px dashed rgba(0,212,255,0.32) !important; background:rgba(0,212,255,0.03) !important; color:#7fe6ff !important;
  font-weight:700 !important; box-shadow:none !important; }
div[class*="st-key-bn_add"] button:hover { background:rgba(0,212,255,0.08) !important; border-color:rgba(0,212,255,0.6) !important; color:#fff !important; }
/* The Back and Forward listener (team_edit.follow_history) draws nothing; keep it out of the page flow */
.st-key-mm_team_history, .st-key-bn_share_copy { position:absolute !important; width:0 !important; height:0 !important; overflow:hidden; }
@media (max-width: 1100px) { .st-key-bn_grid { grid-template-columns:repeat(2, minmax(0, 1fr)); } }
@media (max-width: 640px) { .st-key-bn_grid { grid-template-columns:minmax(0, 1fr); padding:4px 14px 14px; } }
</style>
"""


from metamatch.engine.guide import playstyle as archetype  # noqa: E402  (the chat's game plan names it too)


@st.cache_data(show_spinner=False, max_entries=16)
def _facts(team_json, format_id, stats_month):
    """(Threat Board rows, per member facts) for the banner, cached per team, format and stats month."""
    from metamatch.engine.guide import member_facts
    from metamatch.tabs.tab_threats import _board
    rows = _board(team_json, format_id, stats_month)
    team = json.loads(team_json)
    facts = [dataclasses.asdict(m) for m in member_facts(team, format_id, rows)]
    # A member whose Speed the team's own weather or terrain doubles: Sand Rush Excadrill behind Sand Stream
    # Tyranitar is the team's real fastest, so the Speed tile must not stop at unboosted Speed
    from metamatch.engine.synergy import field_speeds
    boosted = {b["name"]: b for b in field_speeds(team, format_id)}
    for f in facts:
        if f["name"] in boosted:
            f["field"] = boosted[f["name"]]
    return rows, facts


@st.cache_data(show_spinner=False, max_entries=16)
def _score(team_json, format_id, stats_month):
    """The team score (engine/team_score) on the banner's cached Threat Board, as plain data."""
    from types import SimpleNamespace as NS
    from metamatch.engine.team_score import LABELS, WEIGHTS, score_team
    from metamatch.tabs.tab_threats import _board
    rows = [NS(name=r["name"], usage=r["usage"], answers=r["answers"], losses=r["losses"],
               cells={m: NS(verdict=c["verdict"], n=c["n"]) for m, c in r["cells"].items()})
            for r in _board(team_json, format_id, stats_month)]
    if not rows:
        return None
    s = score_team(json.loads(team_json), format_id, rows=rows)
    return {"total": s.total, "percentile": s.percentile, "sample": s.sample, "notes": s.notes,
            "parts": [{"key": p.key, "label": LABELS[p.key], "points": p.points, "weight": WEIGHTS[p.key],
                       "value": p.value, "evidence": p.evidence.replace("Pokemon", "Pokémon"), "hint": p.hint}
                      for p in s.parts]}


# The score's two halves: how the team does against the top threats, and how it is built
GROUPS = (
    ("fight", "Against the top threats", ("coverage", "switchins", "mutual_cover")),
    ("build", "How the team is built", ("hazards", "weaknesses", "speed", "roles", "cores")),
)

def _score_color(fraction):
    return "#5fd38d" if fraction >= 0.75 else "#00d4ff" if fraction >= 0.5 else "#ffd866" if fraction >= 0.3 else "#ff7b7b"


def _score_ring(score):
    """The score ring, with its breakdown as a hover card: the two halves, their eight parts, and why the two with
    the most points to gain scored what they did."""
    if not score:
        return ""
    total, pct, n = score["total"], score["percentile"], score["sample"]
    # The colour follows where the team stands among ladder teams, the same thing the line under it says, so a 75
    # that most ladder teams beat never shows green
    if pct is not None:
        where = (f"Better than all {n} ladder teams" if pct >= 0.995 else
                 f"Below all {n} ladder teams" if pct < 0.005 else
                 f"Better than {pct * 100:.0f}% of {n} ladder teams")
        color = _score_color(pct)
    else:
        where, color = "Out of 100", _score_color(total / 100)
    return (f'<div class="bn-score" tabindex="0" style="--sc:{color}"><div class="bn-gauge" style="--p:{total:.0f}">'
            f'<span><b>{total:.0f}</b><small>/ 100</small></span></div>'
            f'<div><div class="bn-lbl">Team score</div><div class="bn-txt">{escape(where)}</div>'
            f'<div class="bn-hint">Hover or tap for the breakdown</div></div>{_score_pop(score)}</div>')


def _score_pop(score):
    gain = lambda p: p["weight"] - p["points"]
    # The engines part is a bonus most teams lack, so it is never one to chase first
    weakest = {p["key"] for p in sorted((p for p in score["parts"] if p["key"] != "cores"), key=gain, reverse=True)[:2]
               if gain(p) > 0}
    by_key = {p["key"]: p for p in score["parts"]}
    out = ""
    for cls, title, keys in GROUPS:
        parts = [by_key[k] for k in keys if k in by_key]
        got, out_of = sum(p["points"] for p in parts), sum(p["weight"] for p in parts)
        rows = ""
        for p in parts:
            weak = p["key"] in weakest
            rows += (f'<div class="bn-r{" weak" if weak else ""}" title="{escape(p["evidence"])}">'
                     f'<span class="l">{escape(p["label"])}</span>'
                     f'<span class="bar"><i style="width:{p["value"] * 100:.0f}%;background:{_score_color(p["value"])}"></i></span>'
                     f'<b>{p["points"]:g}<small> / {p["weight"]}</small></b></div>')
            if weak and p.get("hint"):
                rows += f'<div class="bn-rw">{escape(p["hint"])}</div>'
        out += (f'<div class="bn-g {cls}"><div class="bn-gh"><span class="bn-gi"></span><span class="bn-gt">{escape(title)}</span>'
                f'<span class="bn-gp">{got:.1f}<small> / {out_of}</small></span></div>{rows}</div>')
    notes = " ".join(score["notes"])
    if score["percentile"] is not None:
        notes = (f"Compared with {score['sample']} recent ladder teams of every rating, each member on its usual set. "
                 + notes).strip()
    return f'<div class="bn-pop">{out}<div class="bn-pn">{escape(notes)}</div></div>'


def _type_icon(t, type_map, small=False):
    color = type_map.get(t, {}).get("color", "#777")
    glyph = get_type_icon(t)
    inner = f'<i style="background-image:url({glyph})"></i>' if glyph else ""
    return (f'<span class="bn-ico bn-type{" sm" if small else ""}" tabindex="0" style="--c:{color}">{inner}'
            f'<span class="bn-tip">{escape(t)}</span></span>')


def _spread(p, game):
    raw = (p.get("SP") if game == "champions" else p.get("EVs")) or {}
    return ", ".join(f"{v} {k}" for k, v in raw.items() if v)


def _tile(p, facts, type_map, game, spread=""):
    name = p["Pokemon"]
    color = type_map.get((p.get("Type") or ["Normal"])[0], {}).get("color", "#00d4ff")
    item_icon = get_item_icon(p.get("Item"))
    item = (f'<span class="bn-ico bn-item" tabindex="0"><img src="{escape(item_icon)}" alt="">'
            f'<span class="bn-tip">{escape(p.get("Item") or "")}</span></span>') if item_icon else ""
    tera_type = p.get("Tera Type") if game != "champions" else None
    tera_icon = get_tera_icon(tera_type)
    tera = (f'<span class="bn-sep"></span><span class="bn-ico bn-tera" tabindex="0" style="--c:{type_map.get(tera_type, {}).get("color", "#777")}">'
            f'<img src="{escape(tera_icon)}" alt=""><span class="bn-tip">Tera {escape(tera_type)}</span></span>') if tera_icon else ""
    moves = "".join(f'<span class="bn-mv" title="{escape(m["name"])}" style="--mc:{type_map.get(m.get("type"), {}).get("color", "#5a6375")}">{escape(m["name"])}</span>'
                    for m in p.get("Moves", []))
    from metamatch.engine.guide import JOB_ORDER
    jobs = [j for j in JOB_ORDER if j in p.get("Roles", [])][:2] or p.get("Roles", [])[:2]
    beats = "".join(f"<span>{escape(n)}</span>" for n in facts["beats"])
    loses = facts["loses"]
    lose_html = "".join(f"<span>{escape(n)}</span>" for n in loses[:4]) + (f"<span>+{len(loses) - 4} more</span>" if len(loses) > 4 else "")
    set_line = " · ".join(escape(x) for x in (p.get("Item"), p.get("Nature"), _spread(p, game)) if x)
    hover = (f'<div class="bn-hover" role="tooltip"><div class="bn-hk">Set</div>'
             f'<div class="bn-hl">{set_line}<br><span style="color:#7fe6ff">{escape(" · ".join(jobs))}</span></div>'
             + spread +
             f'<div class="bn-hk">Against the {facts["n"]} most used</div><div class="bn-hl">Beats <b>{len(facts["beats"])}</b> one on one</div>'
             + (f'<div class="bn-names">{beats}</div>' if beats else "")
             + (f'<div class="bn-hk">Loses to</div><div class="bn-names bad">{lose_html}</div>' if loses else "")
             + f'<div class="bn-hk">Speed</div><div class="bn-hl" style="margin-bottom:0"><b>{facts["speed"]}</b> with its item, outspeeds '
               f'<b>{facts["outspeeds"] * 100:.0f}%</b> of the top 25&#39;s ladder sets</div></div>')
    return (f'<div class="bn-tile" tabindex="0" style="--tc33:{color}40;--tc88:{color}88;--tcx:{color}">'
            f'<div class="bn-ped"><img src="{escape(get_sprite(name) or "")}" alt="">{item}</div>'
            f'<div class="bn-body"><div class="bn-nm">{escape(name)}</div>'
            f'<div class="bn-icons">{"".join(_type_icon(t, type_map) for t in p.get("Type") or [])}{tera}</div>'
            + _ability_pill(p.get("Ability"))
            + f'</div><div class="bn-moves">{moves}</div>{hover}</div>')


def _ability_pill(ability):
    """The ability pill, with Showdown's description of the ability on hover."""
    if not ability:
        return ""
    from metamatch.engine.abilities import describe
    text = describe(ability)
    if not text:
        return f'<span class="bn-ability">{escape(ability)}</span>'
    return (f'<span class="bn-ico bn-abw" tabindex="0"><span class="bn-ability">{escape(ability)}</span>'
            f'<span class="bn-tip wide"><b>{escape(ability)}</b>{escape(text)}</span></span>')


def _stats(team, rows, facts, coverage, weakness, type_map):
    answered, total = sum(1 for r in rows if r["answers"]), len(rows)
    pct = round(100 * answered / total) if total else 0
    threats_txt = (f"Something on the team beats each of the {total} most used Pokémon" if answered == total
                   else f"{total - answered} of the {total} most used Pokémon have no answer on the team")
    missing = [t.capitalize() for t, ok in coverage.items() if not ok]
    covered = len(coverage) - len(missing)
    cov_txt = ("Nothing hits " + "".join(f'<span class="bn-wk in">{_type_icon(t, type_map, True)}{escape(t)}</span>' for t in missing)
               + " super effectively") if missing else "Something hits every type super effectively"
    worst = max((v["weak"] for v in weakness.values()), default=0)
    shared = [t.capitalize() for t, v in weakness.items() if v["weak"] == worst and worst >= 2]
    weak_html = ("".join(f'<span class="bn-wk">{_type_icon(t, type_map, True)}{escape(t)}</span>' for t in shared)
                 + f'<div class="bn-txt">{worst} members weak to {"each" if len(shared) > 1 else "it"}</div>') if shared \
        else '<div class="bn-txt">No type hits more than one member hard</div>'
    fast = [f for f in facts if f["outspeeds"] >= FAST]
    if fast:
        names = [f["name"] for f in fast]
        joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        speed_txt = f"{escape(joined)} {'outspeeds' if len(names) == 1 else 'outspeed'} {min(f['outspeeds'] for f in fast) * 100:.0f}% of the top 25"
    else:
        top = max(facts, key=lambda f: f["speed"]) if facts else None
        fast = [top] if top else []
        speed_txt = (f"{escape(top['name'])} is your fastest, outspeeding {top['outspeeds'] * 100:.0f}% of the top 25" if top
                     else "No Speed data")
    # The team's own weather or terrain can make another member the real fastest (Sand Rush behind Sand Stream)
    boosted = max((f for f in facts if f.get("field")), key=lambda f: f["field"]["outspeeds"], default=None)
    if boosted and boosted["field"]["outspeeds"] > max((f["outspeeds"] for f in fast), default=0):
        fld = boosted["field"]
        cond = f"{fld['setter']}'s {fld['label']}" if fld.get("setter") else f"its own {fld['label']}"
        # Rounded down: 99.7% must not read as 100%
        lead = f"With {escape(cond)} up, {escape(boosted['name'])} outspeeds {int(fld['outspeeds'] * 100)}% of the top 25"
        rest = [f for f in fast if f["name"] != boosted["name"]]
        speed_txt = lead + (f"; {escape(rest[0]['name'])} {rest[0]['outspeeds'] * 100:.0f}% without it" if rest else "")
        fast = [boosted] + rest
    sprites = "".join(f'<img src="{escape(get_sprite(f["name"]) or "")}" alt="">' for f in fast[:3])
    return (f'<div class="bn-stats">'
            f'<div class="bn-stat"><div class="bn-ring" style="--p:{pct}"><span>{answered}/{total}</span></div>'
            f'<div><div class="bn-lbl">Top threats</div><div class="bn-txt">{threats_txt}</div></div></div>'
            f'<div class="bn-stat"><div class="bn-big">{covered}<small>/{len(coverage)}</small></div>'
            f'<div style="min-width:0"><div class="bn-lbl">Types hit hard</div><div class="bn-txt">{cov_txt}</div></div></div>'
            f'<div class="bn-stat"><div style="min-width:0"><div class="bn-lbl">Shared weaknesses</div>{weak_html}</div></div>'
            f'<div class="bn-stat"><div class="bn-fast">{sprites}</div>'
            f'<div style="min-width:0"><div class="bn-lbl">Speed</div><div class="bn-txt">{speed_txt}</div></div></div></div>')


# Copies the share link in the browser, with no rerun: "Link copied" for two seconds, or a prompt to copy by hand
# where the clipboard is blocked. Streamlit strips onclick from st.html, so one listener on the page handles the pill
_COPY_JS = """
export default function () {
  const g = window.__mmShare || (window.__mmShare = {})
  if (g.on) return
  g.on = true
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest && ev.target.closest(".bn-share")
    if (!b || !b.dataset.link) return
    const text = b.dataset.link, label = b.querySelector("span")
    const done = () => {
      b.classList.add("done"); label.textContent = b.dataset.done || "Copied"
      setTimeout(() => { b.classList.remove("done"); label.textContent = b.dataset.label || "Share" }, 2000)
    }
    // Where the clipboard API is blocked, copy through a hidden text box (keeps a paste's line breaks)
    const fallback = () => {
      const t = document.createElement("textarea")
      t.value = text; t.style.position = "fixed"; t.style.opacity = "0"
      document.body.appendChild(t); t.select()
      const ok = document.execCommand && document.execCommand("copy")
      t.remove()
      if (ok) done(); else window.prompt("Copy this", text)
    }
    const copy = navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()
    copy.then(done).catch(fallback)
  })
}
"""
_COPY = None


def _svg_mask(body):
    """A CSS url() of a 24px stroked icon, for the pills' mask images."""
    from urllib.parse import quote
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="2.4" '
           f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
    return f'url("data:image/svg+xml,{quote(svg)}")'


_COPY_SVG = "<rect x='9' y='9' width='12' height='12' rx='2'/><path d='M5 15V5a2 2 0 0 1 2-2h10'/>"
_OUT_SVG = ("<path d='M14 4h6v6'/><path d='M10 14 20 4'/>"
            "<path d='M20 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h5'/>")
_ICONS = f"--ic-copy:{_svg_mask(_COPY_SVG)};--ic-out:{_svg_mask(_OUT_SVG)}"


def _share_pill(format_id):
    """The team's action pills: Share (a link that opens this team and its analysis for anyone, share.py), Copy
    for Showdown (the paste, ready for the teambuilder's Import from text) and PokéPaste (a new pokepast.es link)."""
    from metamatch import share
    paste = st.session_state.get("pokemon_data")
    if not paste:
        return ""
    pill = lambda cls, data, label, done, tip: (
        f'<button type="button" class="bn-share{cls}" title="{tip}" data-link="{escape(data)}" data-label="{label}" '
        f'data-done="{done}"><i></i><span>{label}</span></button>')
    # The browser posts the team to PokéPaste itself, as Showdown's own upload does, and opens the new link in a tab
    paste_form = ('<form class="bn-pp" action="https://pokepast.es/create" method="post" target="_blank">'
                  f'<input type="hidden" name="paste" value="{escape(paste)}"><input type="hidden" name="author" value="">'
                  '<button type="submit" class="bn-share bn-paste" title="Open this team as a new PokéPaste">'
                  '<i></i><span>PokéPaste</span></button></form>')
    return (f'<style>.bn-chips {{ {_ICONS} }}</style>'
            + pill("", share.link(paste, format_id), "Share", "Link copied", "Copy a link that opens this team")
            + pill(" bn-copy", paste.strip() + "\n", "Copy for Showdown", "Copied",
                   "Copy the team, then use Import from text in Showdown")
            + paste_form)


def _mount_copy():
    """The page's listener for the Share pill (draws nothing)."""
    global _COPY
    if _COPY is None:
        _COPY = st.components.v2.component("mm_share_copy", html="<span></span>", js=_COPY_JS)
    _COPY(key="bn_share_copy", height=0)


EDIT = "bn_editing"   # the member whose pencil was clicked ("" for Add a Pokémon)


def _edit(name):
    st.session_state[EDIT] = name


def render(team, coverage, weakness, type_map, team_name=None):
    from metamatch.tabs.tab_threats import _stats_month
    format_id = config.team_format(team)
    game = config.format_game(format_id)
    team_json = json.dumps(team, sort_keys=True, default=str)
    with st.spinner("Sizing up your team..."):
        rows, facts = _facts(team_json, format_id, _stats_month())
        try:
            score = _score(team_json, format_id, _stats_month())
        except CalcUnavailable:
            raise   # a passing calc outage: fail the whole section so nothing half done is cached
        except Exception as e:   # the score is a summary: never let it break the banner
            print(f"Team score failed: {e}")
            score = None
        from metamatch.tabs import tab_spreads
        try:
            spreads = tab_spreads.reads(team_json, format_id, _stats_month())
        except CalcUnavailable:
            raise   # a passing calc outage: fail the whole section so nothing half done is cached
        except Exception as e:   # the spread lines are extra: never let them break the banner
            print(f"Spread reads failed: {e}")
            spreads = {}
    by_name = {f["name"]: dict(f, n=len(rows)) for f in facts}
    roles = {r for p in team.values() for r in p.get("Roles", [])}
    chips = "".join(f'<span class="bn-chip ok">✓ {label}</span>' for role, label in ROLE_CHIPS if role in roles)
    chips += "".join(f'<span class="bn-chip no">! No {label.lower()}</span>' for role, label in ROLE_CHIPS
                     if role in CORE and role not in roles)
    from metamatch.tabs import reg_brief   # Champions: the live regulation's newcomer this team answers worst
    chips += reg_brief.banner_chip(team, format_id, rows)
    label = config.format_info(format_id)["label"]
    kicker = f"{label} team" + (f" · saved as {team_name}" if team_name else "")
    from metamatch.tabs import edit_member
    from metamatch.tabs.tab_coach_guide import start_your_three
    # Your three (Champions Ranked) takes a while: it starts in the background now, before any tab draws
    start_your_three(team, format_id, _stats_month())
    # The pencil's callback names the member before the page draws, so the editor opens on that member even when a
    # click lands while an earlier run is still drawing
    editing = st.session_state.pop(EDIT, None)
    with st.container(key="bn_wrap"):
        st.html(STYLE + f'<div class="bn-top"><div><div class="bn-k">{escape(kicker)}</div>'
                        f'<div class="bn-t">{escape(archetype(team))}</div><div class="bn-chips">{chips}</div><div class="bn-chips bn-acts">{_share_pill(format_id)}</div></div>'
                        f'{_score_ring(score)}</div>')
        _mount_copy()
        with st.container(key="bn_grid"):
            for i, p in enumerate(team.values()):
                with st.container(key=f"bn_cell_{i}"):
                    st.html(_tile(p, by_name.get(p["Pokemon"], {"beats": [], "loses": [], "speed": p.get("Speed", 0),
                                                                "outspeeds": 0, "n": len(rows)}), type_map, game,
                                  tab_spreads.banner_html(spreads.get(p["Pokemon"]))))
                    st.button(":material/edit:", key=f"bn_edit_{i}", on_click=_edit, args=(p["Pokemon"],))
            if len(team) < 6:
                st.button("Add a Pokémon", icon=":material/add:", key="bn_add", on_click=_edit, args=("",))
        st.html(_stats(team, rows, facts, coverage, weakness, type_map))
    names = [p["Pokemon"] for p in team.values()]
    if editing == "" or editing in names:
        edit_member.open_editor(team, editing or None, format_id, team_name)
