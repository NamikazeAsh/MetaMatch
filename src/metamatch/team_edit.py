"""
Edits to the open team's paste: swap one member for another on its usual set, or give one member a new spread.
Each edit makes a new paste that opens as its own team link, so Back returns to the team before the change.

Tabs can't reach app.open_team (app imports the tabs), so they queue the paste with request_open; app.py opens it
on the next run, before any page draws.
"""
import re

import streamlit as st

PENDING = "mm_open_team"
TOAST = "mm_team_toast"


def _blocks(paste):
    return [b.strip("\n") for b in re.split(r"\n\s*\n", (paste or "").strip()) if b.strip()]


def _index(blocks, team, name):
    """Which paste block is `name`: by position when the paste and the parsed team line up, else by its first line."""
    names = [p.get("Pokemon") for p in (team or {}).values()]
    if len(blocks) == len(names) and name in names:
        return names.index(name)
    low = (name or "").lower()
    return next((i for i, b in enumerate(blocks) if low in b.splitlines()[0].lower()), None)


def swap_paste(paste, team, out_name, in_name, format_id):
    """The paste with `out_name` replaced by `in_name` on its usual set (added when `out_name` is None and there is a
    free slot). Under an item clause the newcomer takes an item nobody else holds. None when it can't be built."""
    from metamatch.engine import builder
    blocks = _blocks(paste)
    i = _index(blocks, team, out_name) if out_name else None
    if out_name and i is None:
        return None
    if not out_name and len(blocks) >= 6:
        return None
    taken = [p.get("Item") for p in (team or {}).values() if p.get("Pokemon") != out_name]
    s = builder.member_set(in_name, format_id, taken_items=taken)
    if not s:
        return None
    block = builder.team_paste([s], format_id)
    if i is None:
        blocks.append(block)
    else:
        blocks[i] = block
    return "\n\n".join(blocks)


def spread_paste(paste, team, name, nature, evs):
    """The paste with `name`'s nature and EVs (stat points in Champions) replaced; everything else kept."""
    from metamatch.engine.spread_lab import LABELS
    blocks = _blocks(paste)
    i = _index(blocks, team, name)
    if i is None:
        return None
    lines = [l for l in blocks[i].splitlines()
             if not re.match(r"\s*EVs\s*:", l) and not re.match(r"\s*\w+ Nature\s*$", l)]
    spread = " / ".join(f"{v} {LABELS[k]}" for k, v in evs.items() if v)
    new = ([f"EVs: {spread}"] if spread else []) + [f"{nature} Nature"]
    at = next((j for j, l in enumerate(lines) if l.lstrip().startswith("- ")), len(lines))
    blocks[i] = "\n".join(lines[:at] + new + lines[at:])
    return "\n\n".join(blocks)


def request_open(paste, format_id, toast=None):
    """Queues a paste to open as the team (app.py opens it on the next run)."""
    if paste:
        st.session_state[PENDING] = (paste, format_id)
        if toast:
            st.session_state[TOAST] = toast


def swap(team, out_name, in_name, format_id):
    """Button callback: swap a member and open the new team."""
    paste = swap_paste(st.session_state.get("pokemon_data"), team, out_name, in_name, format_id)
    if not paste:
        st.session_state[TOAST] = f"Couldn't build a set for {in_name}."
        return
    what = f"Swapped {out_name} for {in_name}" if out_name else f"Added {in_name}"
    request_open(paste, format_id, f"{what}. Back returns to the team before.")


def take_pending():
    """(paste, format_id) queued by a tab, or None; cleared once read."""
    return st.session_state.pop(PENDING, None)


def show_toast():
    msg = st.session_state.pop(TOAST, None)
    if msg:
        st.toast(msg, icon=":material/swap_horiz:")
