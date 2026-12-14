"""
Edits to the open team's paste: swap one member for another on its usual set, give one member a new spread, or
rewrite, add or remove a member from the team card editor.
Each edit makes a new paste that opens as its own team link, so Back returns to the team before the change.

Tabs can't reach app.open_team (app imports the tabs), so they queue the paste with request_open; app.py opens it
on the next run, before any page draws.
"""
import re

import streamlit as st

PENDING = "mm_open_team"
TOAST = "mm_team_toast"
SAVE_AS = "mm_save_as"    # the saved team name an edit should move to the new paste
GO_PAGE = "mm_go_page"    # a tool page a dialog asks app.py to open on the next run
REPLACES = "mm_replaces"  # the team id an edit replaces, taken off the recent list once the edit opens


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


# Lines the editor's form owns; every other line of a member's block (IVs, Shiny, Happiness...) is carried over
_FORM_LINE = re.compile(r"\s*(Ability|Level|Tera Type|EVs)\s*:|\s*\w+ Nature\s*$|\s*-\s")


def member_block(old_block, fields, format_id):
    """One member's Showdown text from the editor's fields: species, item, ability, tera, nature, evs ({stat key:
    value} in the format's units) and moves. With the same species as `old_block`, its nickname, gender, Level and
    every line the form doesn't cover are kept; a new species keeps only the Level."""
    from metamatch import config
    from metamatch.engine.spread_lab import LABELS
    from metamatch.utils import parse_header
    old = (old_block or "").splitlines()
    species, item = fields["species"], fields.get("item") or ""
    same = bool(old) and parse_header(old[0])[0] == species
    head = old[0].partition("@")[0].rstrip() if same else species
    level = next((l.strip() for l in old if re.match(r"\s*Level\s*:", l)), None)
    if config.format_game(format_id) == "champions":
        level = "Level: 50"
    extra = [l.strip() for l in old[1:] if l.strip() and not _FORM_LINE.match(l)] if same else []
    ivs = [l for l in extra if l.startswith("IVs:")]
    rest = [l for l in extra if not l.startswith("IVs:")]
    lines = [head + (f" @ {item}" if item else "")]
    lines += [f"Ability: {fields['ability']}"] if fields.get("ability") else []
    lines += [level] if level else []
    lines += rest
    lines += [f"Tera Type: {fields['tera']}"] if fields.get("tera") else []
    spread = " / ".join(f"{v} {LABELS[k]}" for k, v in (fields.get("evs") or {}).items() if v)
    lines += [f"EVs: {spread}"] if spread else []
    lines += [f"{fields['nature']} Nature"] if fields.get("nature") else []
    lines += ivs
    lines += [f"- {m}" for m in fields.get("moves") or [] if m]
    return "\n".join(lines)


def member_paste(paste, team, name, fields, format_id):
    """The paste with `name`'s block rewritten from `fields` (added as a new member when `name` is None and there's
    a free slot); every other block kept as it was. None when `name` isn't found or the team is full."""
    blocks = _blocks(paste)
    if name is None:
        if len(blocks) >= 6:
            return None
        return "\n\n".join(blocks + [member_block("", fields, format_id)])
    i = _index(blocks, team, name)
    if i is None:
        return None
    blocks[i] = member_block(blocks[i], fields, format_id)
    return "\n\n".join(blocks)


def remove_paste(paste, team, name):
    """The paste without `name`, or None when it isn't found or is the only member."""
    blocks = _blocks(paste)
    i = _index(blocks, team, name)
    if i is None or len(blocks) < 2:
        return None
    return "\n\n".join(blocks[:i] + blocks[i + 1:])


def request_open(paste, format_id, toast=None, save_as=None, edit=False):
    """Queues a paste to open as the team (app.py opens it on the next run). save_as: the saved team name to move
    to the new paste, so editing a saved team updates it. edit: the paste is an edit of the open team, so the version
    it replaces leaves the recent list (it stays stored, so Back still opens it)."""
    if paste:
        st.session_state[PENDING] = (paste, format_id)
        if edit and st.session_state.get("team_id"):
            st.session_state[REPLACES] = st.session_state["team_id"]
        if toast:
            st.session_state[TOAST] = toast
        if save_as:
            st.session_state[SAVE_AS] = save_as


def request_page(page):
    """Queues a tool page (a TOOL_PAGES key) for app.py to open on the next run."""
    st.session_state[GO_PAGE] = page


def swap(team, out_name, in_name, format_id):
    """Button callback: swap a member and open the new team."""
    paste = swap_paste(st.session_state.get("pokemon_data"), team, out_name, in_name, format_id)
    if not paste:
        st.session_state[TOAST] = f"Couldn't build a set for {in_name}."
        return
    # A Mega forme as players say it, holding its stone: "Mega Latios", never "Latios-Mega"
    from metamatch.engine.dex import mega_label
    shown = mega_label(in_name).replace("-", " ") if "-Mega" in in_name else in_name
    what = f"Swapped {out_name} for {shown}" if out_name else f"Added {shown}"
    request_open(paste, format_id, f"{what}. Back returns to the team before.", edit=True)


# Back and Forward between two team links change only ?t=, which Streamlit doesn't rerun for; the page would keep
# showing the team it had. This listener reloads the page when history lands on a team other than the one on screen,
# and the team page then opens the linked version.
_HISTORY_JS = """
export default function (component) {
  const g = window.__mmHistory || (window.__mmHistory = {})
  g.t = (component.data || {}).t
  if (g.on) return
  g.on = true
  window.addEventListener("popstate", () => {
    const t = new URLSearchParams(window.location.search).get("t")
    if (window.location.pathname.endsWith("/team") && t && t !== g.t) window.location.reload()
  })
}
"""
_HISTORY = None


def follow_history(team_id):
    """Mounts the Back and Forward listener on the team page, told which team is on screen."""
    global _HISTORY
    if _HISTORY is None:
        _HISTORY = st.components.v2.component("mm_team_history", html="<span></span>", js=_HISTORY_JS)
    _HISTORY(data={"t": team_id}, key="mm_team_history", height=0)


def take_pending():
    """(paste, format_id) queued by a tab, or None; cleared once read."""
    return st.session_state.pop(PENDING, None)


def take_save_as():
    return st.session_state.pop(SAVE_AS, None)


def take_replaces():
    return st.session_state.pop(REPLACES, None)


def take_page():
    return st.session_state.pop(GO_PAGE, None)


def show_toast():
    msg = st.session_state.pop(TOAST, None)
    if msg:
        st.toast(msg, icon=":material/swap_horiz:")
