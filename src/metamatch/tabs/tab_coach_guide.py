"""Coach Guide tab: a pilot guide written by the engine from the Threat Board, Speed and type data."""
import json
import logging
import re
from functools import lru_cache
from html import escape

import streamlit as st

from metamatch import config
from metamatch.usage_text import share_phrase
from metamatch.engine import guide as engine_guide
from metamatch.sprites import get_sprite
from metamatch.ui import section_header

STYLE = """
<style>
.cg-win { display: grid; grid-template-columns: 120px 1fr; gap: 18px; align-items: center; padding: 18px 20px; border-radius: 14px;
  background: linear-gradient(135deg, rgba(0,212,255,.08), rgba(255,255,255,.02)); border: 1px solid rgba(0,212,255,.28); margin-bottom: 14px; }
.cg-win > img { width: 120px; height: 120px; object-fit: contain; filter: drop-shadow(0 6px 14px rgba(0,0,0,.45)); }
.cg-eyebrow { font-size: .72rem; letter-spacing: .12em; text-transform: uppercase; color: #00d4ff; font-weight: 700; }
.cg-win .nm { font-size: 1.7rem; font-weight: 800; color: #fff; line-height: 1.2; margin: 2px 0 8px; }
.cg-points { display: flex; flex-direction: column; gap: 5px; }
.cg-point { display: grid; grid-template-columns: 18px 1fr; gap: 6px; font-size: .92rem; color: #d6deeb; }
.cg-point b { color: #34d399; }
.cg-keep { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 10px; font-size: .85rem; color: #9fb0cc; }
.cg-chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 10px 2px 2px; border-radius: 999px; font-size: .8rem;
  background: rgba(248,113,113,.10); border: 1px solid rgba(248,113,113,.28); color: #fecaca; }
.cg-chip img { width: 26px; height: 26px; object-fit: contain; }
.cg-head { font-weight: 700; font-size: 1.05rem; margin: 12px 0 8px; color: #e6edf7; }
.cg-cards { display: grid; gap: 10px; }
.cg-card { display: grid; grid-template-columns: 56px 1fr; gap: 12px; align-items: start; padding: 12px 14px; border-radius: 12px;
  background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.07); }
.cg-card img { width: 56px; height: 56px; object-fit: contain; }
.cg-card .nm { font-weight: 700; margin-bottom: 4px; }
.cg-card .cg-point { font-size: .86rem; }
.cg-best { display: inline-block; margin-left: 8px; font-size: .7rem; font-weight: 700; padding: 1px 8px; border-radius: 999px;
  background: rgba(52,211,153,.14); color: #34d399; vertical-align: middle; }
.cg-type { display: inline-block; font-size: .72rem; font-weight: 700; padding: 1px 8px; border-radius: 6px; color: #fff; margin: 0 3px 3px 0; }
.cg-row { display: grid; grid-template-columns: 78px 1fr; gap: 8px; font-size: .84rem; align-items: baseline; margin-top: 4px; }
.cg-row .k { white-space: nowrap; color: #8fa1bf; font-size: .72rem; text-transform: uppercase; letter-spacing: .06em; }
.cg-gone { text-decoration: line-through; opacity: .55; }
.cg-mega { position: relative; padding: 16px 18px; border-radius: 16px; overflow: visible;
  background: radial-gradient(circle at 0% 0%, color-mix(in srgb, var(--c) 20%, transparent), transparent 50%), linear-gradient(145deg, #1c2232, #141924);
  border: 1px solid color-mix(in srgb, var(--c) 38%, transparent); box-shadow: 0 10px 24px rgba(0,0,0,.4), inset 1px 1px 0 rgba(255,255,255,.05); }
.cg-mega-head { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
.cg-mega-evo { display: flex; align-items: center; gap: 4px; }
.cg-mega-evo img { width: 56px; height: 56px; object-fit: contain; opacity: .75; }
.cg-mega-to img { width: 80px; height: 80px; opacity: 1; filter: drop-shadow(0 0 14px color-mix(in srgb, var(--c) 70%, transparent)); }
.cg-mega-arrow { position: relative; display: grid; place-items: center; width: 46px; height: 20px; }
.cg-mega-arrow::before { content: ""; position: absolute; left: 0; right: 6px; top: 50%; height: 2px;
  background: linear-gradient(90deg, transparent, color-mix(in srgb, var(--c) 80%, #fff)); }
.cg-mega-arrow::after { content: ""; position: absolute; right: 0; top: 50%; transform: translateY(-50%); border: 5px solid transparent;
  border-left: 7px solid color-mix(in srgb, var(--c) 80%, #fff); }
.cg-stone { z-index: 1; width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; background: #0f1219;
  border: 1px solid color-mix(in srgb, var(--c) 60%, transparent); box-shadow: 0 0 12px -2px var(--c); }
.cg-stone img { width: 22px; height: 22px; object-fit: contain; opacity: 1; }
.cg-mega-k { font-size: .64rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; color: color-mix(in srgb, var(--c) 70%, #fff); }
.cg-mega-nm { font-size: 1.3rem; font-weight: 900; color: #fff; line-height: 1.15; }
.cg-mega-sub { font-size: .8rem; color: #8fa1bf; margin-top: 2px; }
.cg-mega-rows { display: grid; gap: 8px; margin: 14px 0 4px; }
.cg-mega-sep { color: #6f7a90; font-weight: 700; margin: 0 2px; }
.cg-mega-same { font-size: .74rem; color: #6f7a90; }
.cg-ab { position: relative; display: inline-flex; align-items: center; padding: 2px 10px; border-radius: 999px; font-size: .78rem;
  font-weight: 700; color: #c8d1e0; background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.1); cursor: help; outline: none; }
.cg-ab.new { color: #fff; background: color-mix(in srgb, var(--c) 22%, transparent); border-color: color-mix(in srgb, var(--c) 60%, transparent);
  box-shadow: 0 0 12px -4px var(--c); }
.cg-ab:hover .cg-tip, .cg-ab:focus .cg-tip { opacity: 1; visibility: visible; transform: translateX(-50%) translateY(0); }
.cg-tip.wide { width: 240px; white-space: normal; font-weight: 500; line-height: 1.4; }
.cg-tip.wide b { display: block; color: #fff; font-weight: 800; margin-bottom: 2px; }
.cg-rules { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 14px 0 4px; }
.cg-rules .cg-ab b { color: #00d4ff; font-weight: 800; margin-left: 5px; }
.cg-rules .cg-tip.wide b { color: #fff; margin-left: 0; }
.cg-stats { display: grid; gap: 6px; margin-top: 12px; padding-top: 12px; border-top: 1px solid rgba(255,255,255,.06); }
.cg-stat { display: grid; grid-template-columns: 40px 1fr 34px 38px; gap: 10px; align-items: center; font-size: .8rem; }
.cg-stat .k { color: #8fa1bf; font-size: .7rem; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; }
.cg-stat .bar { position: relative; height: 8px; border-radius: 999px; background: rgba(255,255,255,.05); overflow: hidden; }
.cg-stat .bar i { position: absolute; top: 0; bottom: 0; left: 0; border-radius: 999px; }
.cg-stat .bar .base { background: #3a4358; }
.cg-stat .bar .gain.up { background: linear-gradient(90deg, color-mix(in srgb, var(--c) 70%, #fff), var(--c)); box-shadow: 0 0 10px var(--c); }
.cg-stat .bar .gain.down { background: repeating-linear-gradient(45deg, rgba(248,113,113,.55) 0 3px, transparent 3px 6px); }
.cg-stat .v { color: #e6edf7; font-weight: 700; text-align: right; }
.cg-stat .d { font-weight: 800; font-size: .74rem; }
.cg-stat .d.up { color: #5fd38d; } .cg-stat .d.down { color: #f87171; }
.cg-smogon { margin-top: 14px; padding-top: 14px; border-top: 1px solid rgba(255,255,255,.06); }
.cg-smogon-k { font-size: .64rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase;
  color: color-mix(in srgb, var(--c) 70%, #fff); margin-bottom: 8px; }
.cg-play { max-width: 72ch; padding: 2px 0 2px 14px; border-left: 2px solid color-mix(in srgb, var(--c) 55%, transparent); }
.cg-play-lead { margin: 0; font-size: .95rem; line-height: 1.6; color: #eef2f8; }
.cg-play-more summary { display: inline-flex; align-items: center; gap: 6px; margin-top: 8px; padding: 2px 0;
  cursor: pointer; list-style: none; font-size: .8rem; font-weight: 700; letter-spacing: .1px;
  color: color-mix(in srgb, var(--c) 55%, #fff); transition: color .15s; }
.cg-play-more summary:hover { color: #fff; }
.cg-play-more summary::-webkit-details-marker { display: none; }
.cg-play-more summary::after { content: ""; width: 6px; height: 6px; margin-top: -3px; border-right: 2px solid currentColor;
  border-bottom: 2px solid currentColor; transform: rotate(45deg); transition: transform .15s; }
.cg-play-more[open] summary::after { transform: rotate(-135deg); margin-top: 3px; }
.cg-play-more .shut { display: none; } .cg-play-more[open] .shut { display: inline; } .cg-play-more[open] .open { display: none; }
.cg-play-rest p { margin: 12px 0 0; font-size: .86rem; line-height: 1.65; color: #aab3c5; }
.cg-pk, .cg-mv { white-space: nowrap; font-weight: 600; }
.cg-pk { color: #dfe5ee; }
.cg-mv { color: color-mix(in srgb, var(--t) 55%, #c8d1e0); }
.cg-stat.total { margin-top: 2px; } .cg-mega-bst { color: #aab3c5; font-size: .8rem; } .cg-mega-bst b { color: #fff; }
.cg-rec { margin-top: 10px; padding-top: 9px; border-top: 1px solid rgba(255,255,255,.06); display: grid; gap: 7px; }
.cg-rec-h { font-size: .64rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; color: #00d4ff; }
.cg-rec-row { display: grid; grid-template-columns: 96px 1fr; gap: 8px; align-items: center; }
.cg-rec-k { color: #8fa1bf; font-size: .72rem; text-transform: uppercase; letter-spacing: .06em; font-weight: 700; line-height: 1.25; min-width: 0; }
.cg-rec-k small { display: block; text-transform: none; letter-spacing: 0; font-weight: 500; color: #6f7a90; font-size: .7rem;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cg-tis { display: flex; flex-wrap: wrap; gap: 9px; align-items: center; }
.cg-ti { position: relative; display: inline-flex; align-items: center; gap: 5px; cursor: help; outline: none; }
.cg-ti .o { width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; transition: transform .12s ease;
  background: radial-gradient(circle at 35% 30%, color-mix(in srgb, var(--c) 75%, #fff), var(--c) 60%);
  box-shadow: 0 0 10px -3px var(--c), inset 0 -3px 5px rgba(0,0,0,.25), inset 0 1px 0 rgba(255,255,255,.3); }
.cg-ti .o i { display: block; width: 13px; height: 13px; background-size: contain; background-repeat: no-repeat; background-position: center;
  filter: drop-shadow(0 1px 1px rgba(0,0,0,.35)); }
.cg-ti:hover .o { transform: scale(1.12); }
.cg-ti.mine .o { box-shadow: 0 0 0 2px #121722, 0 0 0 3.5px #00d4ff, 0 0 14px rgba(0,212,255,.55); }
.cg-ti b { font-size: .74rem; color: #c8d1e0; font-weight: 700; }
.cg-ti.mine b { color: #7fe6ff; }
.cg-tip { position: absolute; bottom: calc(100% + 7px); left: 50%; transform: translateX(-50%) translateY(3px); white-space: nowrap;
  font-size: .68rem; font-weight: 700; color: #fff; background: #0b0f17; border: 1px solid rgba(255,255,255,.14); padding: 3px 8px;
  border-radius: 7px; opacity: 0; visibility: hidden; transition: opacity .12s ease, transform .12s ease, visibility .12s;
  pointer-events: none; z-index: 45; box-shadow: 0 6px 16px rgba(0,0,0,.5); }
.cg-ti:hover .cg-tip, .cg-ti:focus .cg-tip { opacity: 1; visibility: visible; transform: translateX(-50%) translateY(0); }
.cg-rare { font-size: .76rem; color: #ffd866; display: flex; gap: 6px; align-items: center; }
.cg-rare::before { content: "!"; font-weight: 800; }
.cg-mini-h { display: flex; align-items: baseline; justify-content: space-between; margin: 14px 2px 6px; font-weight: 700;
  font-size: .86rem; color: #c8d1e0; }
.cg-mini-h span { font-size: .68rem; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: #6f7a90; }
.cg-minis { display: grid; gap: 6px; }
.cg-mini { display: grid; grid-template-columns: 40px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 6px 12px 6px 8px;
  border-radius: 12px; background: rgba(255,255,255,.025); border: 1px solid rgba(255,255,255,.06); }
.cg-mini img { width: 40px; height: 40px; object-fit: contain; }
.cg-mini-nm { font-weight: 700; font-size: .88rem; color: #e6edf7; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.cg-mini-nm .cg-type { margin: 0; }
.cg-dot { width: 4px; height: 4px; border-radius: 50%; background: #3a4358; }
.cg-rare-dot { display: inline-grid; place-items: center; width: 16px; height: 16px; margin-left: 6px; border-radius: 50%; font-size: .7rem;
  font-weight: 800; color: #1a1408; background: #ffd866; vertical-align: middle; cursor: help; }
.cg-note { font-size: .84rem; color: #9fb0cc; margin-top: 6px; }
.cg-combos { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.cg-combo { padding: 12px 14px; border-radius: 12px; background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.07); min-width: 0; }
.cg-duo { display: flex; align-items: center; gap: 2px; margin-bottom: 4px; }
.cg-duo img { width: 48px; height: 48px; object-fit: contain; }
.cg-duo .plus { color: #8fa1bf; font-weight: 700; margin: 0 4px; }
.cg-combo .nm { font-weight: 700; margin-bottom: 6px; }
.cg-mon { position: relative; display: inline-flex; cursor: help; outline: none; }
.cg-mon img { width: 36px; height: 36px; object-fit: contain; transition: transform .12s ease; }
.cg-mon:hover img, .cg-mon:focus img { transform: scale(1.1); }
.cg-mon:hover .cg-tip, .cg-mon:focus .cg-tip { opacity: 1; visibility: visible; transform: translateX(-50%) translateY(0); }
.cg-hz { padding: 14px 16px; border-radius: 14px; background: rgba(255,255,255,.025); border: 1px solid rgba(255,255,255,.08); }
.cg-hz-say { font-size: .9rem; line-height: 1.5; color: #e6edf7; margin-bottom: 12px; padding: 8px 12px; border-radius: 10px;
  background: rgba(251,191,36,.07); border: 1px solid rgba(251,191,36,.25); }
.cg-hz-six { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 8px; }
.cg-hz-m { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 8px 4px; border-radius: 10px;
  background: rgba(255,255,255,.03); }
.cg-hz-m .cg-mon img { width: 48px; height: 48px; }
.cg-hz-chip { font-size: .72rem; font-weight: 800; padding: 1px 8px; border-radius: 999px; color: #c8d1e0; background: rgba(255,255,255,.06); }
.cg-hz-chip.bad { color: #fecaca; background: rgba(248,113,113,.18); border: 1px solid rgba(248,113,113,.45); }
.cg-hz-chip.meh { color: #fde68a; background: rgba(251,191,36,.14); border: 1px solid rgba(251,191,36,.4); }
.cg-hz-chip.ok { color: #a7f3d0; background: rgba(52,211,153,.12); }
.cg-hz-k { font-size: .6rem; font-weight: 800; letter-spacing: .1em; text-transform: uppercase; color: #8fa1bf; }
.cg-hz-row { display: flex; flex-wrap: wrap; gap: 10px 22px; margin-top: 12px; padding-top: 12px; border-top: 1px solid rgba(255,255,255,.06); }
.cg-hz-grp { display: flex; align-items: center; gap: 6px; }
.cg-hz-grp .cg-hz-k { margin-right: 2px; }
.cg-hz-none { font-size: .8rem; color: #f87171; font-weight: 600; }
@media (max-width: 640px) { .cg-hz-six { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
.cg-six { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.cg-six-m { display: grid; grid-template-columns: 56px 1fr; gap: 12px; align-items: center; padding: 10px 14px; border-radius: 12px;
  background: rgba(255,255,255,.025); border: 1px solid rgba(255,255,255,.08); }
.cg-six-m > img { width: 56px; height: 56px; object-fit: contain; }
.cg-six-nm { font-weight: 700; color: #e6edf7; }
.cg-six-job { font-size: .74rem; color: #8fa1bf; margin-left: 6px; font-weight: 600; }
.cg-six-l { display: grid; grid-template-columns: 104px 1fr; align-items: center; gap: 6px; margin-top: 4px; min-height: 30px; }
.cg-six-l .cg-hz-k { font-size: .6rem; }
.cg-six-l.in .cg-hz-k { color: #34d399; } .cg-six-l.out .cg-hz-k { color: #f87171; }
.cg-six-l .cg-mon img { width: 30px; height: 30px; }
.cg-six-l .cg-mon.one img { filter: drop-shadow(0 0 4px rgba(248,113,113,.8)); }
.cg-six-none { font-size: .76rem; color: #6f7a90; }
@media (max-width: 900px) { .cg-six { grid-template-columns: minmax(0, 1fr); } }
.cg-fix { display: grid; grid-template-columns: auto 1fr; gap: 18px; align-items: center; padding: 14px 18px; border-radius: 14px;
  background: linear-gradient(135deg, rgba(0,212,255,.07), rgba(52,211,153,.05)); border: 1px solid rgba(0,212,255,.25); }
.cg-fix-swap { display: flex; align-items: center; gap: 6px; }
.cg-fix-swap img { width: 56px; height: 56px; object-fit: contain; }
.cg-fix-swap .gone { opacity: .45; filter: grayscale(.7); }
.cg-fix-arrow { color: #7fe6ff; font-size: 1.2rem; font-weight: 800; }
.cg-fix-hole { font-size: .8rem; color: #fca5a5; margin-bottom: 4px; display: flex; align-items: center; gap: 6px; }
.cg-fix-hole img { width: 26px; height: 26px; }
.cg-fix-say { font-size: .95rem; color: #e6edf7; line-height: 1.5; }
.cg-fix-say b { color: #fff; }
.cg-fix-fit { display: grid; gap: 3px; margin-top: 8px; font-size: .82rem; color: #c8d1e0; line-height: 1.4; }
.cg-fix-fit div::before { content: "+"; display: inline-block; width: 14px; font-weight: 800; color: #34d399; }
.cg-fix-fit div.pair::before { content: "~"; color: #7fe6ff; }
.cg-fix-fit div.clash::before { content: "!"; color: #fbbf24; }
@media (max-width: 640px) { .cg-fix { grid-template-columns: minmax(0, 1fr); } }
.cg-walls { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.cg-wall { position: relative; padding: 14px 16px; border-radius: 16px;
  background: radial-gradient(circle at 0% 0%, color-mix(in srgb, var(--c) 16%, transparent), transparent 55%), linear-gradient(145deg, #1c2232, #141924);
  border: 1px solid color-mix(in srgb, var(--c) 32%, transparent); box-shadow: 0 10px 24px rgba(0,0,0,.35); }
.cg-wall-head { display: flex; align-items: center; gap: 12px; }
.cg-wall-head > img { width: 64px; height: 64px; object-fit: contain; filter: drop-shadow(0 0 10px color-mix(in srgb, var(--c) 50%, transparent)); }
.cg-wall-nm { font-size: 1.1rem; font-weight: 800; color: #fff; }
.cg-wall-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }
.cg-wall-chip { font-size: .72rem; font-weight: 700; padding: 1px 9px; border-radius: 999px; color: #c8d1e0;
  background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.1); }
.cg-wall-heal { margin-top: 10px; font-size: .82rem; color: #a7f3d0; display: flex; flex-wrap: wrap; gap: 4px 14px; }
.cg-wall-heal span::before { content: "+ "; font-weight: 800; color: #34d399; }
.cg-bulk { display: grid; gap: 5px; margin-top: 12px; padding-top: 10px; border-top: 1px solid rgba(255,255,255,.06); }
.cg-bulk-row { display: grid; grid-template-columns: 80px 1fr; white-space: nowrap; gap: 10px; align-items: center; font-size: .74rem; color: #8fa1bf;
  font-weight: 700; text-transform: uppercase; letter-spacing: .05em; }
.cg-bulk-bar { height: 8px; border-radius: 999px; background: rgba(255,255,255,.05); overflow: hidden; }
.cg-bulk-bar i { display: block; height: 100%; border-radius: 999px; background: color-mix(in srgb, var(--c) 70%, #fff); }
.cg-bulk-say { font-size: .8rem; color: #c8d1e0; margin-top: 2px; }
.cg-bulk-say b { color: #fff; }
.cg-wall .cg-six-l { grid-template-columns: 118px 1fr; }
.cg-wall .cg-six-l.walls .cg-hz-k { color: #34d399; } .cg-wall .cg-six-l.pivots .cg-hz-k { color: #7fe6ff; }
.cg-wall .cg-six-l.breaks .cg-hz-k { color: #f87171; }
.cg-wall-status { margin-top: 10px; padding-top: 10px; border-top: 1px solid rgba(255,255,255,.06); display: grid; gap: 4px;
  font-size: .8rem; color: #d6deeb; line-height: 1.4; }
.cg-wall-status div::before { content: ""; display: inline-block; width: 6px; height: 6px; border-radius: 50%; margin-right: 7px;
  background: #fb923c; vertical-align: middle; }
@media (max-width: 900px) { .cg-walls { grid-template-columns: minmax(0, 1fr); } }
.cg-watch { display: grid; gap: 10px; }
.cg-threat { display: grid; grid-template-columns: 48px 1fr; gap: 10px; align-items: center; padding: 10px 12px; border-radius: 12px;
  background: rgba(248,113,113,.05); border: 1px solid rgba(248,113,113,.25); }
.cg-threat img { width: 48px; height: 48px; object-fit: contain; }
.cg-threat .nm { font-weight: 700; }
.cg-real { font-size: .76rem; color: #aab3c5; margin-top: 6px; line-height: 1.4; }
.cg-real a { color: #7fe6ff; text-decoration: none; white-space: nowrap; } .cg-real a:hover { text-decoration: underline; }
.cg-threat small { color: #fca5a5; font-size: .82rem; }
.cg-threat .cg-ans { display: flex; align-items: center; gap: 6px; margin-top: 5px; font-size: .8rem; color: #c8d1e0; line-height: 1.3; }
.cg-threat .cg-ans img { width: 24px; height: 24px; flex: none; }
.cg-threat .cg-ans.warn span { color: #fbbf24; }
@media (max-width: 900px) { .cg-combos, .cg-watch { grid-template-columns: 1fr; } .cg-win { grid-template-columns: 80px 1fr; }
  .cg-win > img { width: 80px; height: 80px; } }
.cg-engs { display:grid; gap:14px; margin:4px 0 6px; }
.cg-eng { border-radius:18px; padding:16px 18px; min-width:0;
  background:radial-gradient(circle at 4% 0%, color-mix(in srgb, var(--c) 22%, transparent), transparent 45%), linear-gradient(145deg, #1c2232, #141924);
  border:1px solid color-mix(in srgb, var(--c) 35%, transparent);
  box-shadow:10px 10px 24px rgba(0,0,0,0.45), -6px -6px 16px rgba(255,255,255,0.025), inset 1px 1px 0 rgba(255,255,255,0.05); }
.cg-eng.half { border:1px dashed rgba(255,216,102,0.5); background:linear-gradient(145deg, #1c2030, #151924); }
.cg-eng-head { display:flex; align-items:center; gap:14px; flex-wrap:wrap; }
.cg-eng-ico { width:46px; height:46px; border-radius:50%; display:grid; place-items:center; flex-shrink:0;
  background:radial-gradient(circle at 35% 30%, color-mix(in srgb, var(--c) 75%, #fff), var(--c) 60%);
  box-shadow:0 0 18px -3px var(--c), inset 0 -3px 5px rgba(0,0,0,0.25), inset 0 1px 0 rgba(255,255,255,0.3); }
.cg-eng.half .cg-eng-ico { filter:grayscale(0.6); }
.cg-eng-ico i { display:block; width:24px; height:24px; background-size:contain; background-repeat:no-repeat; background-position:center; }
.cg-eng-k { font-size:0.62rem; font-weight:800; letter-spacing:0.12em; text-transform:uppercase; color:#8a93a6; }
.cg-eng-t { font-size:1.25rem; font-weight:900; color:#fff; line-height:1.1; }
.cg-eng-setters { display:flex; flex-wrap:wrap; align-items:center; gap:8px; flex:1 1 260px; min-width:0; }
.cg-eng-setter { display:inline-flex; align-items:center; gap:6px; padding:3px 12px 3px 3px; border-radius:999px;
  background:rgba(0,0,0,0.25); border:1px solid rgba(255,255,255,0.08); font-size:0.8rem; color:#d6dbe6; }
.cg-eng-setter img { width:30px; height:30px; object-fit:contain; }
.cg-eng-setter b { color:#fff; }
.cg-eng-ladder { margin-left:auto; font-size:0.72rem; font-weight:700; color:#7fe6ff; padding:3px 10px; border-radius:999px;
  background:rgba(0,212,255,0.08); border:1px solid rgba(0,212,255,0.25); }
.cg-eng-users { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:10px; margin-top:14px; }
.cg-eng-user { display:grid; grid-template-columns:56px minmax(0, 1fr); gap:12px; align-items:start; padding:10px 12px; border-radius:14px;
  background:rgba(0,0,0,0.22); border:1px solid rgba(255,255,255,0.06); }
.cg-eng-user img { width:56px; height:56px; object-fit:contain; filter:drop-shadow(0 0 8px color-mix(in srgb, var(--c) 55%, transparent)); }
.cg-eng-user .nm { font-weight:800; color:#fff; margin-bottom:4px; }
.cg-eng-user .cg-point { font-size:0.82rem; }
.cg-eng-minor { display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-top:10px; font-size:0.74rem; color:#8a93a6; }
.cg-eng-chip { display:inline-flex; align-items:center; gap:5px; padding:2px 10px 2px 2px; border-radius:999px; color:#d6dbe6;
  background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.08); }
.cg-eng-chip img { width:24px; height:24px; object-fit:contain; }
.cg-eng-foot { display:flex; flex-direction:column; gap:4px; margin-top:12px; }
.cg-eng-line { display:grid; grid-template-columns:18px 1fr; gap:6px; font-size:0.8rem; color:#c8ccd4; }
.cg-eng-line b.bad { color:#ffd866; } .cg-eng-line b.ok { color:#5fd38d; }
.cg-eng-half { font-size:0.9rem; color:#e6eaf2; margin-top:10px; }
@media (max-width: 900px) { .cg-eng-users { grid-template-columns:minmax(0, 1fr); } .cg-eng-ladder { margin-left:0; } }
</style>
"""


@st.cache_data(show_spinner=False, max_entries=16)
def _guide(team_json, format_id, stats_month):
    from metamatch.tabs.tab_threats import _board
    team = json.loads(team_json)
    return engine_guide.team_guide(team, format_id, _board(team_json, format_id, stats_month))


THREE_STYLE = """<style>
.y3 { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 14px; margin: 4px 0 10px; }
.st-key-y3_group { gap: 6px; padding: 16px 20px 18px; border-radius: 22px; margin: 6px 0 14px;
  background: linear-gradient(180deg, rgba(34,211,238,.045), rgba(255,255,255,.008) 60%);
  border: 1px solid rgba(34,211,238,.13); box-shadow: inset 0 1px 0 rgba(255,255,255,.03); }
.cg-head.y3-h { margin: 2px 0 6px; }
.st-key-y3_cut_head { margin-top: 8px; }
@media (max-width: 640px) { .st-key-y3_group { padding: 12px 12px 14px; border-radius: 18px; } }
.y3-hero { position: relative; padding: 18px 20px; border-radius: 18px; outline: none; cursor: help;
  display: flex; flex-direction: column; justify-content: center;
  background: radial-gradient(circle at 12% 0%, rgba(34,211,238,.18), transparent 55%), linear-gradient(145deg, #1c2232, #141924);
  border: 1px solid rgba(34,211,238,.32); box-shadow: 0 12px 28px rgba(0,0,0,.42), inset 1px 1px 0 rgba(255,255,255,.05); }
.y3-hero:hover, .y3-hero:focus { border-color: rgba(34,211,238,.6); }
.y3-k { font: 800 .68rem system-ui, sans-serif; letter-spacing: .14em; text-transform: uppercase; color: #22d3ee; }
.y3-trio { display: flex; gap: 22px; margin: 12px 0 8px; flex-wrap: wrap; }
.y3-mon { position: relative; display: flex; flex-direction: column; align-items: center; gap: 2px; min-width: 108px; }
.y3-mon img { width: 108px; height: 108px; object-fit: contain; filter: drop-shadow(0 6px 10px rgba(0,0,0,.5)); }
.y3-mon b { font-size: .9rem; color: #fff; font-weight: 800; }
.y3-lead { position: absolute; top: -2px; left: 50%; transform: translateX(-50%); font: 800 .58rem system-ui, sans-serif;
  letter-spacing: .1em; text-transform: uppercase; padding: 2px 8px; border-radius: 999px; color: #04141a; background: #22d3ee;
  box-shadow: 0 0 10px rgba(34,211,238,.5); }
.y3-mega { position: absolute; bottom: 22px; right: 0; font: 800 .56rem system-ui, sans-serif; letter-spacing: .08em;
  text-transform: uppercase; padding: 2px 7px; border-radius: 999px; color: #fff;
  background: linear-gradient(90deg, #a855f7, #ec4899); box-shadow: 0 0 10px rgba(236,72,153,.45); }
.y3-mode .y3-mega { bottom: 16px; font-size: .5rem; padding: 1px 5px; }
.y3-sub { font-size: .9rem; color: #c9d1de; }
.y3-sub b { color: #fff; font-size: 1.05rem; }
.y3-hint { font-size: .72rem; font-weight: 700; color: #7fb8c9; margin-top: 4px; }
.y3-pop { position: absolute; left: 14px; right: 14px; top: calc(100% + 10px); z-index: 40; padding: 12px 14px; border-radius: 14px;
  background: #121722; border: 1px solid rgba(34,211,238,.38); box-shadow: 0 18px 40px rgba(0,0,0,.65);
  opacity: 0; visibility: hidden; transform: translateY(6px); transition: opacity .14s ease, transform .14s ease, visibility .14s; }
.y3-hero:hover .y3-pop, .y3-hero:focus .y3-pop { opacity: 1; visibility: visible; transform: translateY(0); }
.y3-pk { font: 800 .62rem system-ui, sans-serif; letter-spacing: .12em; text-transform: uppercase; color: #8fa1bf; margin: 2px 0 6px; }
.y3-minis { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 8px; }
.y3-minis img { width: 36px; height: 36px; object-fit: contain; }
.y3-minis.bad img { filter: grayscale(.2); opacity: .9; }
.y3-minis.bad span { border-radius: 50%; background: rgba(248,113,113,.12); }
.y3-modes { display: grid; gap: 12px; align-content: start; }
.y3-mode { padding: 12px 14px; border-radius: 14px; background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.08); }
.y3-mh { display: flex; align-items: center; gap: 8px; }
.y3-mk { font: 800 .6rem system-ui, sans-serif; letter-spacing: .12em; text-transform: uppercase; color: #9a8cff; }
.y3-share { margin-left: auto; font-size: .74rem; font-weight: 800; color: #c9c2ff; padding: 1px 9px; border-radius: 999px;
  background: rgba(154,140,255,.14); border: 1px solid rgba(154,140,255,.35); }
.y3-vs { display: flex; align-items: center; gap: 4px; font-size: .82rem; color: #d6dbe6; margin: 4px 0 2px; flex-wrap: wrap; }
.y3-vs img { width: 28px; height: 28px; object-fit: contain; }
.y3-mode .y3-trio { gap: 10px; margin: 6px 0 0; }
.y3-mode .y3-mon { min-width: 64px; }
.y3-mode .y3-mon img { width: 56px; height: 56px; }
.y3-mode .y3-mon b { font-size: .78rem; font-weight: 700; color: #d6dbe6; }
.y3-mode .y3-lead { top: -6px; font-size: .52rem; padding: 1px 6px; }
.y3-cut { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 10px; margin: 4px 0 6px; }
.y3-c { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 10px 6px; border-radius: 12px;
  background: rgba(255,255,255,.025); border: 1px solid rgba(255,255,255,.06); }
.y3-c img { width: 48px; height: 48px; object-fit: contain; }
.y3-c b { font-size: .78rem; color: #e6edf7; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
.y3-c .bar { width: 80%; height: 4px; border-radius: 999px; background: rgba(255,255,255,.08); overflow: hidden; }
.y3-c .bar i { display: block; height: 100%; border-radius: 999px; background: #22d3ee; }
.y3-c small { font-size: .7rem; color: #8fa1bf; }
.y3-c small b { color: #e6edf7; font-weight: 800; }
.y3-c.rare { border-color: rgba(255,193,7,.35); }
.y3-c.rare img { filter: grayscale(.8); opacity: .55; }
.y3-c.rare .bar i { background: #ffd27a; }
.y3-c.rare small { color: #ffd27a; }
div[class*="st-key-y3_fix_"] button { min-height: 30px !important; padding: 0 12px 0 10px !important; border-radius: 999px !important; color: #ffd27a !important; background: rgba(255,193,7,.07) !important; border: 1px solid rgba(255,193,7,.35) !important; }
div[class*="st-key-y3_fix_"] button p { font-size: .78rem !important; font-weight: 700 !important; }
div[class*="st-key-y3_fix_"] button:hover { background: #ffd27a !important; color: #1a1404 !important; border-color: #ffd27a !important; }
@media (max-width: 900px) { .y3 { grid-template-columns: minmax(0, 1fr); } .y3-cut { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 480px) { .y3-mon { min-width: 72px; } .y3-mon img { width: 68px; height: 68px; } }
/* While Your three works in the background: a calm placeholder in the same panel */
.y3-wait { display:flex; align-items:center; gap:16px; padding:18px 20px; border-radius:18px; margin:4px 0 6px;
  background:linear-gradient(145deg, #1b2130, #141924); border:1px solid rgba(34,211,238,.14);
  box-shadow:10px 10px 24px rgba(0,0,0,.4), inset 1px 1px 0 rgba(255,255,255,.04); }
.y3-wait-orb { width:46px; height:46px; border-radius:50%; flex-shrink:0;
  background:conic-gradient(from 0deg, #22d3ee, rgba(34,211,238,.08) 70%, #22d3ee);
  -webkit-mask:radial-gradient(circle, transparent 15px, #000 16px); mask:radial-gradient(circle, transparent 15px, #000 16px);
  animation:y3spin 1.1s linear infinite; }
.y3-wait-t { font-weight:700; color:#e6eaf2; font-size:.92rem; }
.y3-wait-bar { width:min(320px, 60vw); height:5px; border-radius:999px; background:rgba(255,255,255,.07); overflow:hidden; margin-top:9px; }
.y3-wait-bar i { display:block; height:100%; width:38%; border-radius:999px;
  background:linear-gradient(90deg, transparent, #22d3ee, transparent); animation:y3slide 1.4s ease-in-out infinite; }
@keyframes y3spin { to { transform:rotate(360deg); } }
@keyframes y3slide { 0% { transform:translateX(-110%); } 100% { transform:translateX(280%); } }
@media (prefers-reduced-motion: reduce) { .y3-wait-orb, .y3-wait-bar i { animation:none; } }
</style>"""


def _three_job(team_json, format_id, month):
    """Your pick of three against every ladder team (engine/bring.meta_threes), as a background job (metamatch.jobs):
    it takes 10 to 30 seconds, and a job keeps going when the user clicks around instead of restarting from zero.
    Keyed by the team and the stats files' version, so a data update works it out again."""
    from metamatch import jobs
    key = _three_key(team_json, format_id, month)
    return key, jobs.submit(key, _run_threes, team_json, format_id)


def _three_key(team_json, format_id, month):
    from metamatch.auditor import data_version
    return ("your_three", team_json, format_id, month, data_version(format_id))


def three_result(team_json, format_id, month):
    """Your three's result when its job has finished, else None; never starts the job (other tabs read it)."""
    from metamatch import jobs
    return jobs.result(jobs.get(_three_key(team_json, format_id, month)))


def _run_threes(team_json, format_id):
    from metamatch.engine import bring
    from metamatch.engine.calc import CalcUnavailable
    try:
        return bring.meta_threes(json.loads(team_json), format_id)
    except CalcUnavailable:
        raise   # the job fails and is tried again shortly, instead of storing an empty answer
    except Exception:   # a section of the guide: a failure draws nothing rather than an error
        logging.exception("Your three failed")
        return None


def start_your_three(team, format_id, month):
    """Starts Your three in the background as soon as a Champions Ranked team opens, before the guide draws."""
    from metamatch.engine import bring
    if bring.applies(format_id):
        _three_job(json.dumps(team, sort_keys=True, default=str), format_id, month)


@st.fragment(run_every=1.0)
def _three_wait(key):
    """The placeholder while Your three works: checks the job every second and redraws the page once it's done."""
    from metamatch import jobs
    fut = jobs.get(key)
    if fut is None or fut.done():
        st.rerun()
    st.html(STYLE + THREE_STYLE + '<div class="cg-head y3-h">Your three</div>'
            '<div class="y3-wait"><div class="y3-wait-orb"></div><div><div class="y3-wait-t">Testing your threes against '
            'the ladder</div><div class="y3-wait-bar"><i></i></div></div></div>')


def _trio_html(trio, lead, mega=None):
    """The three as sprites: the lead first with a Lead badge, a Mega badge on the one to Mega Evolve."""
    order = ([lead] if lead in trio else []) + [m for m in trio if m != lead]
    return '<div class="y3-trio">' + "".join(
        f'<div class="y3-mon">{_img(m)}' + ('<span class="y3-lead">Lead</span>' if m == lead else "")
        + ('<span class="y3-mega">Mega</span>' if m == mega else "")
        + f'<b>{escape(m)}</b></div>' for m in order) + "</div>"


def _minis(names, cls=""):
    return f'<div class="y3-minis {cls}">' + "".join(f'<span title="{escape(n)}">{_img(n)}</span>' for n in names) + "</div>"


def _your_three(team, format_id, month):
    """Champions Ranked: the three to bring most often, the counterpick threes and what they're for, and which
    members rarely make the cut."""
    from metamatch import jobs
    team_json = json.dumps(team, sort_keys=True, default=str)
    key, fut = _three_job(team_json, format_id, month)
    if not fut.done():
        with st.container(key="y3_group"):
            _three_wait(key)
        return
    if jobs.failed(fut):
        from metamatch.ui import calc_down
        calc_down("Your three")
        return
    m = jobs.result(fut)
    if not m:
        return
    main, ans = m["main"], m["answers"]
    pop = ""
    if ans["beats"]:
        pop += f'<div class="y3-pk">Answers {len(ans["beats"])} of the 12 most used</div>{_minis(ans["beats"])}'
    if ans["struggles"]:
        pop += f'<div class="y3-pk">Needs help against</div>{_minis(ans["struggles"], "bad")}'
    hero = (f'<div class="y3-hero" tabindex="0"><div class="y3-k">Your three</div>{_trio_html(main["trio"], main["lead"], main.get("mega"))}'
            f'<div class="y3-sub">Best three against <b>{main["share"] * 100:.0f}%</b> of {m["n"]} ladder teams</div>'
            f'<div class="y3-hint">Hover or tap for what it answers</div><div class="y3-pop">{pop}</div></div>')
    modes = ""
    for x in m["modes"]:
        vs = (f'<div class="y3-vs">Against teams with {_minis(x["versus"])}'
              f'{escape(" and ".join(x["versus"]))}</div>' if x["versus"] else
              '<div class="y3-vs">Another three you bring often</div>')
        modes += (f'<div class="y3-mode"><div class="y3-mh"><span class="y3-mk">Counterpick</span>'
                  f'<span class="y3-share">{x["share"] * 100:.0f}%</span></div>{vs}{_trio_html(x["trio"], x["lead"], x.get("mega"))}</div>')
    from metamatch.engine.bring import RARE_CHANCE, RARE_CUT
    from metamatch.ui import how_it_works
    cut, info = m["cut"], m.get("members") or {}
    rare = [n for n, v in cut.items() if v < RARE_CUT and (info.get(n) or {}).get("chance", 0) < RARE_CHANCE]
    cells = "".join(_cut_cell(n, v, n in rare) for n, v in cut.items())
    # One panel for the three and the strip under it, so they read as one section
    with st.container(key="y3_group"):
        st.html(STYLE + THREE_STYLE + '<div class="cg-head y3-h">Your three</div>'
                + f'<div class="y3">{hero}<div class="y3-modes">{modes}</div></div>')
        with st.container(horizontal=True, vertical_alignment="center", key="y3_cut_head"):
            st.html(STYLE + '<div class="cg-head y3-h">How often each one makes your three</div>', width="content")
            how_it_works("your-three")
        st.html(THREE_STYLE + f'<div class="y3-cut">{cells}</div>')
        if rare:
            with st.container(horizontal=True):
                for i, n in enumerate(rare):
                    st.button(f"Find a replacement for {n}", key=f"y3_fix_{i}", icon=":material/person_search:",
                              on_click=_open_recommendations, args=(n,))


def _cut_cell(name, share, rare):
    return (f'<div class="y3-c{" rare" if rare else ""}">{_img(name)}<b>{escape(name)}</b>'
            f'<span class="bar"><i style="width:{share * 100:.0f}%"></i></span>'
            f'<small><b>{share * 100:.0f}%</b> of teams</small></div>')


def _img(name):
    return f'<img src="{escape(get_sprite(name) or "")}" alt="">'


def _points(points, mark="✓"):
    return '<div class="cg-points">' + "".join(
        f'<div class="cg-point"><b>{mark}</b><span>{escape(p)}</span></div>' for p in points) + "</div>"


def _types(types, type_map, gone=()):
    if not types:
        return '<span style="color:#34d399">none</span>'
    return "".join(f'<span class="cg-type{" cg-gone" if t in gone else ""}" '
                   f'style="background:{type_map.get(t, {}).get("color", "#555")}">{escape(t)}</span>' for t in types)


def _win(w):
    keep = ""
    if w["threats"]:
        chips = "".join(f'<span class="cg-chip">{_img(t)}{escape(t)}</span>' for t in w["threats"])
        keep = f'<div class="cg-keep">Keep it healthy until these are worn down: {chips}</div>'
    else:
        keep = f'<div class="cg-keep">{escape(w["keep"])}</div>'
    return (f'<div class="cg-win">{_img(w["name"])}<div><div class="cg-eyebrow">Win condition</div>'
            f'<div class="nm">{escape(w["name"])}</div>{_points(w["points"])}{keep}</div></div>')


def _leads(leads):
    return '<div class="cg-head">Leads</div><div class="cg-cards">' + "".join(
        f'<div class="cg-card">{_img(x["name"])}<div><div class="nm">{escape(x["name"])}</div>{_points(x["points"])}</div></div>'
        for x in leads) + "</div>"


def _ti(t, type_map, tip, mine=False, share=None):
    """A round type icon with its name and source on hover; ringed when it is the team's own Tera."""
    from metamatch.sprites import get_type_icon
    glyph = get_type_icon(t)
    inner = f'<i style="background-image:url({glyph})"></i>' if glyph else escape(t[:2])
    pct = f"<b>{share * 100:.0f}%</b>" if share is not None else ""
    return (f'<span class="cg-ti{" mine" if mine else ""}" tabindex="0" style="--c:{type_map.get(t, {}).get("color", "#666")}">'
            f'<span class="o">{inner}</span>{pct}<span class="cg-tip">{escape(tip)}</span></span>')


def _recommended(x, type_map):
    """Smogon's closest set and the ladder's top Tera types, the team's own pick ringed; '' without data."""
    rows = ""
    if x.get("smogon"):
        set_name, types = x["smogon"]
        icons = "".join(_ti(t, type_map, f"{t}: on Smogon's {set_name} set", t == x["tera"]) for t in types)
        if x.get("smogon_other"):
            icons += ('<span class="cg-dot"></span>'
                      + _ti(x["tera"], type_map, f"{x['tera']}: on Smogon's {x['smogon_other']} set", True))
        rows += (f'<div class="cg-rec-row"><span class="cg-rec-k">Smogon<small>{escape(set_name)}</small></span>'
                 f'<span class="cg-tis">{icons}</span></div>')
    if x.get("ladder"):
        icons = "".join(_ti(t, type_map, f"{t}: {share * 100:.0f}% of ladder sets this month", t == x["tera"], share)
                        for t, share in x["ladder"])
        rows += f'<div class="cg-rec-row"><span class="cg-rec-k">Ladder</span><span class="cg-tis">{icons}</span></div>'
    if not rows:
        return ""
    flag = ('<div class="cg-rare">Neither Smogon nor many ladder players use this Tera on it</div>'
            if x.get("standing") == "rare" else "")
    return f'<div class="cg-rec"><div class="cg-rec-h">Recommended</div>{rows}{flag}</div>'


def _tera(tera, type_map):
    if not tera:
        return '<div class="cg-head">Tera plan</div><div class="cg-note">No Tera Types listed on this team.</div>'
    cards = ""
    for x in tera[:3]:
        best = '<span class="cg-best">Best Tera</span>' if x["best"] else ""
        cards += (f'<div class="cg-card">{_img(x["name"])}<div><div class="nm">{escape(x["name"])} to '
                  f'{_types([x["tera"]], type_map)}{best}</div>'
                  f'<div class="cg-row"><span class="k">Weak to</span><span>{_types(x["before"], type_map, gone=x["removed"])}</span></div>'
                  f'<div class="cg-row"><span class="k">After Tera</span><span>{_types(x["after"], type_map)}</span></div>'
                  f'<div class="cg-note">{escape(x["note"])}.</div>{_recommended(x, type_map)}</div></div>')
    # The rest of the team in one compact row each: its pick and what is recommended, nothing else
    rest = ""
    for x in tera[3:]:
        rec = ""
        if x.get("smogon"):
            rec += "".join(_ti(t, type_map, f"{t}: on Smogon's {x['smogon'][0]} set", t == x["tera"]) for t in x["smogon"][1])
            if x.get("smogon_other"):
                rec += _ti(x["tera"], type_map, f"{x['tera']}: on Smogon's {x['smogon_other']} set", True)
        if x.get("ladder"):
            rec += '<span class="cg-dot"></span>' if rec else ""
            rec += "".join(_ti(t, type_map, f"{t}: {s * 100:.0f}% of ladder sets this month", t == x["tera"], s)
                           for t, s in x["ladder"][:2])
        warn = '<span class="cg-rare-dot" title="Unusual pick">!</span>' if x.get("standing") == "rare" else ""
        rest += (f'<div class="cg-mini">{_img(x["name"])}<div class="cg-mini-nm">{escape(x["name"])}'
                 f'<span>{_types([x["tera"]], type_map)}{warn}</span></div><span class="cg-tis">{rec}</span></div>')
    if rest:
        rest = (f'<div class="cg-mini-h">Rest of the team <span>Smogon · ladder share</span></div>'
                f'<div class="cg-minis">{rest}</div>')
    return '<div class="cg-head">Tera plan</div><div class="cg-cards">' + cards + "</div>" + rest


MEGA_STATS = (("hp", "HP"), ("atk", "Atk"), ("def", "Def"), ("spa", "SpA"), ("spd", "SpD"), ("spe", "Spe"))


def _mega_name(forme):
    """'Lopunny-Mega' -> 'Mega Lopunny', 'Charizard-Mega-Y' -> 'Mega Charizard Y'."""
    base, _, rest = forme.partition("-Mega")
    return f"Mega {base}{' ' + rest.lstrip('-') if rest else ''}"


def _ability_chip(name, new=False):
    from metamatch.engine.abilities import describe
    tip = describe(name) or ""
    tip_html = f'<span class="cg-tip wide"><b>{escape(name)}</b>{escape(tip)}</span>' if tip else ""
    return f'<span class="cg-ab{" new" if new else ""}" tabindex="0">{escape(name)}{tip_html}</span>'


# Capitalised words that open ordinary sentences too ("Return to...", "Simple teams..."): only marked mid sentence
PLAIN_WORDS = {"Return", "Rest", "Present", "Counter", "Block", "Bounce", "Endure", "Charm", "Swift", "Strength", "Spite",
               "Cut", "Attract", "Fling", "Trick", "Wish", "Thief", "Struggle", "Splash", "Flatter", "Roar", "Slam", "Bind",
               "Wrap", "Transform", "Sketch", "Haze", "Mist", "Detect", "Explosion", "Simple", "Competitive", "Moody",
               "Stall", "Pickup", "Pressure", "Static", "Defiant", "Justified", "Steadfast", "Unaware", "Frisk", "Klutz",
               "Illusion", "Healer", "Hustle", "Guts", "Harvest", "Download", "Forecast", "Damp", "Scrappy", "Sniper"}
FORM_PREFIX = r"(?:(?:Mega|Primal|Galarian|Hisuian|Alolan|Paldean) )?"


@lru_cache(maxsize=1)
def _lexicon():
    """Every Pokemon, move, ability and item name in the dex (National Dex and Champions together), as one regex longest
    first, and name -> ("pk" | "mv" | "abl" | "itm", move type). Items are matched so "Black Sludge" isn't read as the
    move Sludge. Names only: the highlight never changes a word of Smogon's text."""
    from metamatch.engine.dex import dex_for_format
    kinds = {}
    for f in ("gen9natdex", "gen9championsou"):
        dex = dex_for_format(f)
        if not dex:
            continue
        for name in dex.item_data:
            kinds.setdefault(name, ("itm", None))
        for name in getattr(dex, "_abilities", {}).values():
            kinds.setdefault(name, ("abl", None))
        for name, m in dex.move_data.items():
            kinds[name] = ("mv", m.get("type"))
        for name, sp in dex.species_data.items():
            if not sp.get("baseSpecies"):
                kinds[name] = ("pk", None)
    names = sorted(kinds, key=len, reverse=True)
    pk = "|".join(re.escape(n) for n in names if kinds[n][0] == "pk")
    other = "|".join(re.escape(n) for n in names if kinds[n][0] != "pk")
    # A Pokemon with its regional or Mega prefix and short forme tag (Landorus-T, Mega Charizard Y); "Fire-type" is no move
    rx = re.compile(rf"(?<!\w)(?:(?P<pk>{FORM_PREFIX}(?:{pk})(?:-[A-Z][a-z]*)?(?: [XY](?!\w))?)|(?P<o>{other}))(?![\w-])")
    return rx, kinds


def _rich(text, type_map, seen=None, subject=""):
    """Smogon's sentence, escaped, with other Pokemon a shade brighter and moves in a soft tint of their type's colour.
    Light by design: each name is marked once per card (`seen` carries over between paragraphs), the card's own
    Pokemon (`subject`) never, and abilities and items stay plain (they're matched only so "Black Sludge" isn't read as
    the move Sludge). A move written as "Fire-type Weather Ball" takes the type the text gives it."""
    rx, kinds = _lexicon()
    seen = set() if seen is None else seen
    out, at = [], 0
    for m in rx.finditer(text):
        word = m.group(0)
        start = m.start()
        sentence_start = not text[:start].strip() or text[:start].rstrip()[-1:] in ".!?"
        if m.group("o") and sentence_start and word in PLAIN_WORDS:
            continue
        kind = "pk" if m.group("pk") else kinds.get(word, ("abl", None))[0]
        if word in seen or kind in ("abl", "itm") or (subject and kind == "pk" and re.search(rf"\b{re.escape(subject)}\b", word)):
            continue
        seen.add(word)
        out.append(escape(text[at:start]))
        if m.group("pk"):
            out.append(f'<span class="cg-pk">{escape(word)}</span>')
        else:
            move_type = kinds[word][1]
            said = re.search(r"(\w+)-type $", text[max(0, start - 20):start])
            if said and said.group(1).capitalize() in type_map:
                move_type = said.group(1).capitalize()
            color = type_map.get(move_type, {}).get("color", "#c8d1e0")
            out.append(f'<span class="cg-mv" style="--t:{color}">{escape(word)}</span>')
        at = m.end()
    out.append(escape(text[at:]))
    return "".join(out)


def _mega_card(x, type_map):
    from metamatch.sprites import get_item_icon
    # Tinted by the type the Mega gains (Lopunny's Fighting, not its Normal), else its main type
    gained = [t for t in x.get("mega_types") or [] if t not in (x.get("base_types") or [])]
    color = type_map.get((gained or x.get("mega_types") or ["Normal"])[0], {}).get("color", "#00d4ff")
    stone = get_item_icon(x.get("item"))
    stone_html = (f'<span class="cg-ti cg-stone" tabindex="0"><img src="{escape(stone)}" alt="">'
                  f'<span class="cg-tip">{escape(x["item"])}</span></span>') if stone else ""
    head = (f'<div class="cg-mega-head"><div class="cg-mega-evo">{_img(x["name"])}<span class="cg-mega-arrow">'
            f'{stone_html}</span><span class="cg-mega-to">{_img(x["forme"])}</span></div>'
            f'<div><div class="cg-mega-k">Mega Evolution</div><div class="cg-mega-nm">{escape(_mega_name(x["forme"]))}</div>'
            f'<div class="cg-mega-sub">{escape(x["name"])} holding {escape(x.get("item") or "its stone")}</div></div></div>')
    rows = ""
    before, after = x.get("base_types") or [], x.get("mega_types") or []
    if before or after:
        icons = lambda ts, new: "".join(_ti(t, type_map, t + (" (new with Mega Evolution)" if new and t not in before else ""),
                                            new and t not in before) for t in ts)
        change = (f'{icons(before, False)}<span class="cg-mega-sep">&rarr;</span>{icons(after, True)}'
                  if after != before else f'{icons(after, False)}<span class="cg-mega-same">unchanged</span>')
        rows += f'<div class="cg-rec-row"><span class="cg-rec-k">Typing</span><span class="cg-tis">{change}</span></div>'
    if x.get("mega_ability"):
        old = x.get("base_ability")
        change = (f'{_ability_chip(old)}<span class="cg-mega-sep">&rarr;</span>' if old and old != x["mega_ability"] else "")
        rows += (f'<div class="cg-rec-row"><span class="cg-rec-k">Ability</span><span class="cg-tis">{change}'
                 f'{_ability_chip(x["mega_ability"], new=old != x["mega_ability"])}</span></div>')
    bs, ms = x.get("base_stats") or {}, x.get("mega_stats") or {}
    bars = ""
    if bs and ms and all(bs.get(k) is not None and ms.get(k) is not None for k, _ in MEGA_STATS):
        scale = max(180, max(ms.values()))
        for k, label in MEGA_STATS:
            b, m = bs[k], ms[k]
            low, high = min(b, m), max(b, m)
            delta = m - b
            cls = "up" if delta > 0 else "down" if delta < 0 else ""
            bars += (f'<div class="cg-stat"><span class="k">{label}</span><span class="bar">'
                     f'<i class="base" style="width:{low / scale * 100:.1f}%"></i>'
                     f'<i class="gain {cls}" style="left:{low / scale * 100:.1f}%;width:{(high - low) / scale * 100:.1f}%"></i></span>'
                     f'<span class="v">{m}</span><span class="d {cls}">{f"+{delta}" if delta > 0 else delta if delta else ""}</span></div>')
        total_b, total_m = sum(bs.values()), sum(ms.values())
        bars += (f'<div class="cg-stat total"><span class="k">Total</span><span class="cg-mega-bst">{total_b} &rarr; '
                 f'<b>{total_m}</b></span><span class="v"></span><span class="d up">+{total_m - total_b}</span></div>')
        bars = f'<div class="cg-stats">{bars}</div>'
    smogon = ""
    if x.get("smogon"):
        label, preview, rest = x["smogon"]
        seen = set()   # each name highlighted once across the whole write up, first where it's read first
        lead = _rich(preview, type_map, seen, x["name"])
        # Smogon's long paragraphs shown three sentences at a time; the words are left exactly as written
        chunks = []
        for p in rest:
            sentences = re.split(r"(?<=[.!?])\s+", p)
            chunks += [" ".join(sentences[i:i + 3]) for i in range(0, len(sentences), 3)]
        more = (f'<details class="cg-play-more"><summary><span class="open">See more</span>'
                f'<span class="shut">See less</span></summary>'
                f'<div class="cg-play-rest">' + "".join(f"<p>{_rich(c, type_map, seen, x['name'])}</p>" for c in chunks)
                + "</div></details>") if chunks else ""
        smogon = (f'<div class="cg-smogon"><div class="cg-smogon-k">{escape(label)}</div>'
                  f'<div class="cg-play"><p class="cg-play-lead">{lead}</p>{more}</div></div>')
    return f'<div class="cg-mega" style="--c:{color}">{head}<div class="cg-mega-rows">{rows}</div>{bars}{smogon}</div>'


def _mega(mega, type_map=None):
    if not mega:
        return '<div class="cg-head">Mega Evolution</div><div class="cg-note">No Mega Stone on this team.</div>'
    return ('<div class="cg-head">Mega Evolution</div><div class="cg-cards">'
            + "".join(_mega_card(x, type_map or {}) for x in mega) + "</div>")


def _champions_rules(team, format_id):
    """One row of chips for the Champions rules this team leans on that differ from Scarlet and Violet (paralysis
    1 in 8, Salt Cure at half...), each with the full rule and the members it comes from on hover."""
    if config.format_game(format_id) != "champions":
        return ""
    from metamatch.engine.rules import champions_notes
    # Protect's smaller PP touches nearly every team, so it stays in chat answers rather than on this row
    notes = [n for n in champions_notes(team) if n["key"] != "Protect"]
    if not notes:
        return ""
    chips = "".join(
        f'<span class="cg-ab" tabindex="0">{escape(n["label"])}<b>{escape(n["chip"])}</b>'
        f'<span class="cg-tip wide"><b>{escape(n["label"])}</b>{escape(n["text"])}. From {escape(_and_list(n["sources"]))}.'
        f'</span></span>' for n in notes)
    return f'<div class="cg-rules"><span class="cg-eyebrow">Champions rules</span>{chips}</div>'


def _and_list(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _combos(combos):
    if not combos:
        return ""
    cards = "".join(
        f'<div class="cg-combo"><div class="cg-duo">{_img(a)}<span class="plus">+</span>{_img(b)}</div>'
        f'<div class="nm">{escape(a)} and {escape(b)}</div>{_points(c["points"], "•")}</div>'
        for c in combos for a, b in [c["pair"]])
    return f'<div class="cg-head">Pairs that cover each other</div><div class="cg-combos">{cards}</div>'


def _answer_line(a, cls=""):
    if not a:
        return ""
    return (f'<div class="cg-ans {cls}"><img src="{escape(get_sprite(a["member"]) or "")}" alt="">'
            f'<span>{escape(a["text"])}</span></div>')


def _precedent(names, threat, format_id):
    """'See it in a real game': a public ladder replay where a team like yours knocked this threat out."""
    if not names:
        return ""
    try:
        from metamatch.engine import precedents
        p = precedents.precedent(names, threat, format_id)
    except Exception:   # no corpus for this format: no link, never an error
        return ""
    if not p:
        return ""
    url = f"https://replay.pokemonshowdown.com/{escape(p['id'])}"
    return (f'<div class="cg-real">{escape(precedents.line(p))} '
            f'<a href="{url}" target="_blank" rel="noopener">See it in a real game</a></div>')


def _watch(watch, names=(), format_id=None):
    if not watch:
        return ""
    cards = "".join(
        f'<div class="cg-threat">{_img(w["name"])}<div><div class="nm">{escape(w["name"])}</div>'
        f'<small>{escape(w["text"])} · {escape(share_phrase(format_id, w["name"], w["usage"]))}</small>'
        + _answer_line(w.get("switch"), "" if (w.get("switch") or {}).get("safe") else "warn")
        + _answer_line(w.get("revenge")) + _precedent(names, w["name"], format_id) + '</div></div>' for w in watch)
    return f'<div class="cg-head">Watch out for</div><div class="cg-watch">{cards}</div>'


def _mon(name, tip, cls=""):
    """A sprite with its tip on hover or tap."""
    return (f'<span class="cg-mon {cls}" tabindex="0"><img src="{escape(get_sprite(name) or "")}" alt="{escape(name)}">'
            f'<span class="cg-tip">{escape(tip)}</span></span>')


def _pct_word(x):
    """12.5%, 25%, 50% as the game states them; the small ones (6.25%, 3.125%) rounded."""
    return "nothing" if not x else f"{x:g}%" if x >= 10 else f"{x:.0f}%"


def _six(six, n_threats):
    """Your six at a glance: each member's jobs, the top threats it switches into, and the ones it must get out against."""
    if not six:
        return ""
    none = f'<span class="cg-six-none">nothing in the top {n_threats}</span>'
    cards = ""
    for m in six:
        safe = "".join(_mon(x["name"], f"{x['name']}: {x['tip']}") for x in m["safe"]) or none
        out = "".join(_mon(x["name"], f"{x['name']}: {x['tip']}", "one" if x["one"] else "") for x in m["out"]) or none
        jobs = f'<span class="cg-six-job">{escape(" · ".join(m["jobs"]))}</span>' if m["jobs"] else ""
        cards += (f'<div class="cg-six-m">{_img(m["name"])}<div><div><span class="cg-six-nm">{escape(m["name"])}</span>{jobs}</div>'
                  f'<div class="cg-six-l in"><span class="cg-hz-k">Safe to switch into</span><span>{safe}</span></div>'
                  f'<div class="cg-six-l out"><span class="cg-hz-k">Get out against</span><span>{out}</span></div></div></div>')
    return f'<div class="cg-head">Your six at a glance</div><div class="cg-six">{cards}</div>'


def _wall_card(c, type_map, n_threats):
    """One defender: what heals it, which side it takes hits from, what it walls, pivots on and must avoid."""
    color = type_map.get((c["types"] or ["Normal"])[0], {}).get("color", "#00d4ff")
    chips = "".join(f'<span class="cg-wall-chip">{escape(x)}</span>' for x in (c["item"], c["ability"]) if x)
    heal = "".join(f"<span>{escape(x)}</span>" for x in c["recovery"])
    heal = f'<div class="cg-wall-heal">{heal}</div>' if heal else ""
    bulk = ""
    b = c.get("bulk")
    if b:
        top = max(b["physical"], b["special"]) or 1
        rows = "".join(f'<div class="cg-bulk-row"><span>{label}</span><span class="cg-bulk-bar"><i style="width:'
                       f'{b[key] / top * 100:.0f}%"></i></span></div>' for key, label in (("physical", "Physical"), ("special", "Special")))
        weak = "Special" if b["lean"] == "physical" else "Physical" if b["lean"] == "special" else None
        say = (f"Takes {b['lean']} hits best" if b["lean"] else "Takes physical and special hits about equally")
        hit = c["worst"].get(weak) if weak else None
        if hit:
            how = "knocks it out in one hit" if hit[2] >= 100 else f"does up to {hit[2]:.0f}%"
            say += f". Worst {weak.lower()} hit: <b>{escape(hit[0])}</b>'s {escape(hit[1])} {how}"
        bulk = f'<div class="cg-bulk">{rows}<div class="cg-bulk-say">{say}</div></div>'
    none = f'<span class="cg-six-none">nothing in the top {n_threats}</span>'
    lists = "".join(
        f'<div class="cg-six-l {key}"><span class="cg-hz-k">{label}</span><span>'
        + ("".join(_mon(x["name"], x["tip"]) for x in c[key]) or none) + "</span></div>"
        for key, label in (("walls", "Walls it"), ("pivots", "Takes a hit, then pivots"), ("breaks", "Breaks it")))
    status = ('<div class="cg-wall-status">' + "".join(f"<div>{escape(x)}</div>" for x in c["status"]) + "</div>"
              if c["status"] else "")
    return (f'<div class="cg-wall" style="--c:{color}"><div class="cg-wall-head">{_img(c["name"])}<div>'
            f'<div class="cg-wall-nm">{escape(c["name"])}</div><div class="cg-wall-chips">{chips}</div></div></div>'
            f'{heal}{bulk}<div style="margin-top:8px">{lists}</div>{status}</div>')


def _defense(d, type_map, n_threats):
    """Your walls: the team's defensive gap, then a card per defender."""
    if not d:
        return ""
    say = f'<div class="cg-hz-say">{escape(d["summary"])}</div>' if d.get("summary") else ""
    cards = "".join(_wall_card(c, type_map, n_threats) for c in d["cards"])
    return f'<div class="cg-head">Your walls</div>{say}' + (f'<div class="cg-walls">{cards}</div>' if cards else "")


def _hazards(h):
    """Hazard plan: what Stealth Rock and Spikes cost each member, the team's setters and removers, and who brings them."""
    if not h:
        return ""
    tiles = ""
    for m in h["members"]:
        if m["protected"]:
            chip, cls = "0%", "ok"
            tip = f"{m['name']}: no hazard damage ({m['protected']})"
        else:
            chip = _pct_word(m["rocks"])
            cls = "bad" if m["rocks"] >= 50 else "meh" if m["rocks"] >= 25 else ""
            spikes = (f"Spikes {m['spikes1']:g}% to {m['spikes3']:g}%" if m["grounded"] else "no Spikes damage (not grounded)")
            tip = f"{m['name']}: Stealth Rock {_pct_word(m['rocks'])}, {spikes}"
        tiles += (f'<div class="cg-hz-m">{_mon(m["name"], tip)}<span class="cg-hz-chip {cls}">{chip}</span></div>')
    def group(label, mons):
        return f'<span class="cg-hz-grp"><span class="cg-hz-k">{label}</span>{mons}</span>'
    row = group("You set", "".join(_mon(x["name"], f"{x['name']}: {', '.join(x['moves'])}") for x in h["setters"])
                or '<span class="cg-hz-none">nothing</span>')
    row += group("You clear", "".join(_mon(x["name"], f"{x['name']}: {', '.join(x['moves'])}") for x in h["removers"])
                 or '<span class="cg-hz-none">nothing</span>')
    if h["bounce"]:
        row += group("Bounces back", "".join(_mon(n, f"{n}: Magic Bounce sends hazard moves back") for n in h["bounce"]))
    if h["meta"]:
        def brings(x):
            parts = [f"Stealth Rock on {x['rocks'] * 100:.0f}%" if x["rocks"] >= 0.05 else "",
                     f"Spikes on {x['spikes'] * 100:.0f}%" if x["spikes"] >= 0.05 else ""]
            return f"{x['name']}: " + " and ".join(p for p in parts if p) + " of its sets"
        row += group("Who brings them", "".join(_mon(x["name"], brings(x)) for x in h["meta"]))
    say = f'<div class="cg-hz-say">{escape(h["verdict"])}</div>' if h.get("verdict") else ""
    return (f'<div class="cg-head">Hazard plan</div><div class="cg-hz">{say}'
            f'<div class="cg-hz-k" style="margin-bottom:6px">Stealth Rock damage on each switch in</div>'
            f'<div class="cg-hz-six">{tiles}</div><div class="cg-hz-row">{row}</div></div>')


def _cond_icon(icon_type, type_map):
    from metamatch.sprites import get_type_icon
    glyph = get_type_icon(icon_type)
    inner = f'<i style="background-image:url({glyph})"></i>' if glyph else ""
    return f'<span class="cg-eng-ico">{inner}</span>'


def _minor_chip(u):
    """'Dragapult · Flamethrower 5 to 7 2HKOs' when the calc found a gain, else its first rule."""
    if u.damage:
        move, off, on, _ = u.damage
        label = f"{move} {off} → {on} 2HKOs"
    else:
        label = u.points[0] if u.points else ""
    return f'<span class="cg-eng-chip">{_img(u.name)}<b>{escape(u.name)}</b> · {escape(label)}</span>'


def _engine(e, type_map):
    from metamatch.engine import synergy
    color = type_map.get(e.icon, {}).get("color", "#00d4ff")
    if not e.setters:
        partners = "".join(f'<span class="cg-eng-chip">{_img(n)}{escape(n)}</span>' for n in e.partners)
        partner_line = (f'<div class="cg-eng-minor">Ladder players pair it with {partners}</div>' if partners else "")
        return (f'<div class="cg-eng half" style="--c:{color}"><div class="cg-eng-head">{_cond_icon(e.icon, type_map)}'
                f'<div><div class="cg-eng-k">Half built</div><div class="cg-eng-t">{escape(e.label)}</div></div></div>'
                f'<div class="cg-eng-half">{escape(synergy.describe(e))}.</div>'
                + "".join(f'<div class="cg-eng-line"><b class="bad">!</b><span>{escape(u.name)}: {escape(u.points[0])}</span></div>'
                          for u in e.users if u.major)
                + partner_line + "</div>")
    setters = "".join(f'<span class="cg-eng-setter">{_img(st["name"])}<b>{escape(st["name"])}</b> {escape(" · ".join(st["how"]))}</span>'
                      for st in e.setters)
    ladder = f'<span class="cg-eng-ladder">{escape(e.ladder)}</span>' if e.ladder else ""
    major = [u for u in e.users if u.major]
    minor = [u for u in e.users if not u.major]
    rows = "".join(f'<div class="cg-eng-user">{_img(u.name)}<div style="min-width:0"><div class="nm">{escape(u.name)}</div>'
                   f'{_points(u.points[:4])}</div></div>' for u in major)
    users = f'<div class="cg-eng-users">{rows}</div>' if rows else ""
    side = (f'<div class="cg-eng-minor">Also boosted {"".join(_minor_chip(u) for u in minor)}</div>' if minor else "")
    foot = "".join(f'<div class="cg-eng-line"><b class="bad">!</b><span>{escape(d)}</span></div>' for d in e.drawbacks)
    foot += "".join(f'<div class="cg-eng-line"><b class="ok">✓</b><span>{escape(d)}</span></div>' for d in e.defense)
    kicker = "Always on" if e.always_on else "Team engine"
    return (f'<div class="cg-eng" style="--c:{color}"><div class="cg-eng-head">{_cond_icon(e.icon, type_map)}'
            f'<div><div class="cg-eng-k">{kicker}</div><div class="cg-eng-t">{escape(e.label)}</div></div>'
            f'<div class="cg-eng-setters">{setters}</div>{ladder}</div>{users}{side}'
            + (f'<div class="cg-eng-foot">{foot}</div>' if foot else "") + "</div>")


def _engines(engines, type_map):
    if not engines:
        return ""
    return ('<div class="cg-head">Team engines</div><div class="cg-engs">'
            + "".join(_engine(e, type_map) for e in engines) + "</div>")


def _fix_card(target, pick, fit=None, format_id=None):
    """One fix that helps most: the biggest hole, and the swap the Team Completer finds for it."""
    hole, swap = target["hole"], target["swap"]
    why = ("nothing on your team beats it" if not hole["answers"] else f"only {hole['answers'][0]} beats it")
    covers = pick["covers"]
    if hole["name"] in covers:
        others = len(covers) - 1
        gain = f"it beats {escape(hole['name'])}" + (f" and {others} more of your weak spots" if others else "")
    else:
        gain = (f"no single swap beats {escape(hole['name'])}, but {escape(pick['name'])} beats "
                f"{len(covers)} of your other weak spots")
    return (f'<div class="cg-head">One fix that helps most</div><div class="cg-fix">'
            f'<div class="cg-fix-swap"><img class="gone" src="{escape(get_sprite(swap) or "")}" alt="">'
            f'<span class="cg-fix-arrow">&rarr;</span>{_img(pick["name"])}</div>'
            f'<div><div class="cg-fix-hole"><img src="{escape(get_sprite(hole["name"]) or "")}" alt="">'
            f'Biggest hole: {escape(hole["name"])}, {why} ({escape(share_phrase(format_id, hole["name"], hole["usage"]))})</div>'
            f'<div class="cg-fix-say">Swap <b>{escape(swap)}</b> for <b>{escape(pick["name"])}</b>: {gain}.</div>'
            f'{_fit_lines(fit)}</div></div>')


def _fit_lines(fit):
    """How the pick fits the five it joins: the cores it powers or is powered by, ladder pairing, and clashes."""
    if not fit:
        return ""
    lines = [("", x) for x in fit["cores"]] + ([("pair", fit["pairing"])] if fit["pairing"] else [])
    lines += [("clash", x[:1].upper() + x[1:]) for x in fit["clashes"]]
    return ('<div class="cg-fix-fit">' + "".join(f'<div class="{cls}">{escape(t)}</div>' for cls, t in lines) + "</div>"
            if lines else "")


@st.cache_data(show_spinner=False, max_entries=24)
def _fit(rest_json, pick_json, format_id, month):
    """fix_fit, cached per team and pick: the core finder runs the damage calc."""
    try:
        return engine_guide.fix_fit(json.loads(rest_json), json.loads(pick_json), format_id)
    except CalcUnavailable:
        raise   # a passing calc outage: fail the whole section so nothing half done is cached
    except Exception as e:   # a bonus line: never let it break the card
        print(f"Fix fit failed: {e}")
        return None


def _open_recommendations(swap):
    """The fix card's button: opens the Recommendations tab with that member's slot already open."""
    st.session_state["tc_replace"] = swap
    st.session_state["dashboard_tab"] = "Recommendations"


def _fix(team, format_id, g, month):
    """Draws One fix that helps most, or nothing when the team has no hole or nothing can be swapped safely."""
    from metamatch.tabs import tab_recommender, tab_threats
    team_json = json.dumps(team, sort_keys=True, default=str)
    target = engine_guide.fix_target(team, tab_threats._board(team_json, format_id, month), g)
    if not target or len(team) < 6:
        return
    rest = {k: v for k, v in team.items() if v["Pokemon"] != target["swap"]}
    # The same cached call as the Recommendations tab, so its options match this card and open instantly
    picks, _, _ = tab_recommender._complete(json.dumps(rest, sort_keys=True, default=str), format_id, month)
    pick = engine_guide.fix_pick(picks, target["hole"]["name"])
    if not pick:
        return
    fit = _fit(json.dumps(rest, sort_keys=True, default=str), json.dumps(pick, sort_keys=True, default=str), format_id, month)
    st.markdown(STYLE + _fix_card(target, pick, fit, format_id), unsafe_allow_html=True)
    from metamatch import team_edit
    with st.container(horizontal=True):
        st.button(f"Swap {target['swap']} for {pick['name']}", key="cg_fix_do", type="primary", icon=":material/swap_horiz:",
                  on_click=team_edit.swap, args=(team, target["swap"], pick["name"], format_id))
        st.button("See all options", key="cg_fix_more", on_click=_open_recommendations, args=(target["swap"],))


def render(type_map=None):
    from metamatch.tabs.tab_threats import _stats_month
    type_map = type_map or {}
    team = st.session_state.analysis["team"]
    format_id = config.team_format(team)
    section_header("Game plan", "Team Pilot Guide")
    with st.spinner("Writing your guide..."):
        g = _guide(json.dumps(team, sort_keys=True, default=str), format_id, _stats_month())
    if not g.win:
        st.info("The guide needs the damage calc and this format's usage data.")
        return
    st.markdown(STYLE + _win(g.win), unsafe_allow_html=True)
    if g.engines:
        st.markdown(STYLE + _engines(g.engines, type_map), unsafe_allow_html=True)
    from metamatch.engine import bring
    # Your three tests the team against every ladder team, the slowest part of the guide: its slot sits here, but
    # it's filled after the rest has drawn, so the guide never waits on it
    three_slot = st.container() if bring.applies(format_id) else None
    left, right = st.columns(2)
    with left:
        names = [p.get("Pokemon") for p in team.values()]
        st.markdown(STYLE + _leads(g.leads) + _watch(g.watch, names, format_id), unsafe_allow_html=True)
    with right:
        # The Mega section where Mega Evolution is allowed (Champions, National Dex), the Tera plan where Tera is
        plan = ((_mega(g.mega, type_map) if config.has_megas(format_id) else "")
                + (_tera(g.tera, type_map) if config.has_tera(format_id) else ""))
        st.markdown(STYLE + plan, unsafe_allow_html=True)
    st.markdown(STYLE + _six(g.six, g.n_threats), unsafe_allow_html=True)
    st.markdown(STYLE + _defense(g.defense, type_map, g.n_threats), unsafe_allow_html=True)
    st.markdown(STYLE + _hazards(g.hazards), unsafe_allow_html=True)
    st.markdown(STYLE + _combos(g.combos), unsafe_allow_html=True)
    rules_row = _champions_rules(team, format_id)
    if rules_row:
        st.markdown(STYLE + rules_row, unsafe_allow_html=True)
    with st.spinner("Looking for the swap that helps most..."):
        _fix(team, format_id, g, _stats_month())
    if three_slot is not None:
        with three_slot:
            _your_three(team, format_id, _stats_month())
