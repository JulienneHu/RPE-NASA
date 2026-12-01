"""RPE + NASA-TLX rating app.

Run:  streamlit run app.py
"""
import io
import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from storage import COLUMNS, INT_COLS, KEY, TLX_COLS, TLX_KEYS, SQLiteStore

BASE = Path(__file__).parent
DB_PATH = BASE / "data" / "ratings.db"
ORDERS_PATH = BASE / "task_orders.json"

SESSIONS = ["Session 1", "Session 2"]
DEFAULT_ORDERS = {  # used when a participant ID is not in task_orders.json
    "Session 1": ["20MVC", "35MVC", "50MVC", "1-back", "2-back", "3-back"],
    "Session 2": [f"{n}-back_{m}MVC" for n in (1, 2, 3) for m in (20, 35, 50)],
}

# full-width buttons on both old (use_container_width) and new (width="stretch") Streamlit
import inspect
FULL = ({"width": "stretch"} if "width" in inspect.signature(st.button).parameters
        else {"use_container_width": True})

rating_widget = components.declare_component("rating_widget", path=str(BASE / "components" / "rating"))

st.set_page_config(page_title="RPE & NASA-TLX", page_icon="📝", layout="wide")
st.markdown(
    """<style>
    section[data-testid="stSidebar"] [data-testid="stDownloadButton"] button {
        min-height: 4.5rem; font-size: 1.4rem; font-weight: 700; border-radius: 12px;
    }
    section[data-testid="stSidebar"] [data-testid="stDownloadButton"] button p { font-size: 1.4rem; }
    </style>""",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------- storage
# Local SQLite database: data/ratings.db
@st.cache_resource
def get_store():
    return SQLiteStore(DB_PATH)


@st.cache_data(ttl=30, show_spinner=False)
def load_all():
    return get_store().load_all()


try:
    STORE = get_store()
    STORE_ERROR = None
except Exception as e:      # keep the app usable; ratings are still kept for the Finish CSV
    STORE, STORE_ERROR = None, str(e)

# Every confirmed task is also kept in this browser session, so the Finish CSV
# works even if the database fails. (Lost if the page is reloaded.)
st.session_state.setdefault("backup", [])


def save_rating(pid, session, task, base_task, is_retake, rpe, tlx):
    """Returns None on success, or an error message if the database save failed."""
    rec = {"participant_id": pid, "session": session, "task": task, "base_task": base_task,
           "is_retake": int(is_retake), "RPE": int(rpe),
           **{c: int(tlx[k]) for c, k in zip(TLX_COLS, TLX_KEYS)},
           "saved_at": datetime.now().isoformat(timespec="seconds")}
    st.session_state.backup.append(rec)
    if STORE is None:
        return "storage is not connected"
    try:
        STORE.save(rec)
        load_all.clear()
    except Exception as e:
        return str(e)
    return None


def load_ratings(pid=None):
    stored = pd.DataFrame(columns=COLUMNS)
    if STORE is not None:
        try:
            stored = load_all()
        except Exception as e:
            st.session_state.load_error = str(e)
    frames = [f for f in (stored, pd.DataFrame(st.session_state.backup, columns=COLUMNS)) if not f.empty]
    df = (pd.concat(frames).drop_duplicates(KEY, keep="last") if frames else stored).reset_index(drop=True)
    for c in INT_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    df = df.sort_values(["participant_id", "session", "saved_at"]).reset_index(drop=True)
    return df[df["participant_id"] == pid].reset_index(drop=True) if pid else df


# ---------------------------------------------------------------- helpers
@st.cache_data
def load_orders():
    return json.loads(ORDERS_PATH.read_text()) if ORDERS_PATH.exists() else {}


def normalise_pid(raw):
    pid = (raw or "").strip().upper()
    m = re.fullmatch(r"P(\d)", pid)
    return f"P0{m.group(1)}" if m else pid


def export_frame(df):
    return df[COLUMNS]


# ---------------------------------------------------------------- header
orders = load_orders()
title_col, export_col = st.columns([3, 1.3])
with title_col:
    st.title("RPE & NASA-TLX")
    c1, c2 = st.columns([1, 1])
    pid = normalise_pid(c1.text_input("Participant ID", placeholder="e.g. P01"))
    session = c2.selectbox("Session", SESSIONS)

with export_col:
    st.markdown("##### Export")
    fmt = st.selectbox("Format", ["CSV", "Excel (.xlsx)"], index=0)
    scope = st.selectbox("Rows", ["Current participant", "All participants"], index=0)
    data = load_ratings(pid if scope == "Current participant" and pid else None)
    if data.empty:
        st.caption("Nothing recorded yet.")
    else:
        out = export_frame(data)
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        name = f"ratings_{pid if scope == 'Current participant' and pid else 'all'}_{stamp}"
        if fmt == "CSV":
            st.download_button("⬇ Download CSV", out.to_csv(index=False).encode(), f"{name}.csv",
                               "text/csv", **FULL, type="primary")
        else:
            buf = io.BytesIO()
            out.to_excel(buf, index=False)
            st.download_button("⬇ Download Excel", buf.getvalue(), f"{name}.xlsx",
                               **FULL, type="primary")
        st.caption(f"{len(out)} task row(s)")

if STORE_ERROR:
    st.error("⚠ Could not open the local database — ratings are NOT being saved to it. "
             "They are kept in this browser tab only: click **Finish** in the sidebar before closing or "
             f"reloading the page.\n\n{STORE_ERROR}")
flash_slot = st.empty()   # fixed slot so the widgets below never shift (shifting would reload them)
for msg in st.session_state.pop("flash", []):
    (flash_slot.success if msg.startswith("Saved") else flash_slot.error)(msg)

if not pid:
    st.info("Enter a participant ID to start.")
    st.stop()

# ---------------------------------------------------------------- task order
if pid in orders and session in orders[pid]:
    order = orders[pid][session]
else:
    order = DEFAULT_ORDERS[session]
    st.warning(f"{pid} has no {session} order in task_orders.json — showing the default order.")

done = load_ratings(pid)
done = done[done["session"] == session]
done_tasks = set(done["base_task"])

# reset / apply pending task index (set by Next or Confirm on the previous run)
ctx = (pid, session)
if st.session_state.get("ctx") != ctx:
    st.session_state.ctx = ctx
    first_open = next((i for i, t in enumerate(order) if t not in done_tasks), 0)
    st.session_state.task_idx = first_open
if "pending_idx" in st.session_state:
    st.session_state.task_idx = st.session_state.pop("pending_idx")

st.divider()
form_col = st.container()

with st.sidebar:
    st.caption(f"💾 Saving to: **{STORE.label if STORE else 'this browser tab only'}**")
    st.subheader(f"{session} task order")
    if session == "Session 1":
        st.caption("Physical single tasks first, then cognitive single tasks.")
    for i, t in enumerate(order):
        mark = "✅" if t in done_tasks else "⬜"
        here = " ◀" if i == st.session_state.task_idx else ""
        group = ""
        if session == "Session 1":
            group = " · physical" if "MVC" in t else " · cognitive"
        st.markdown(f"{mark} **{i + 1}. {t}**{group}{here}")
    retakes = done[done["is_retake"] == 1]
    if not retakes.empty:
        st.caption("Retakes saved: " + ", ".join(retakes["task"]))

    st.divider()
    n_done = sum(t in done_tasks for t in order)
    st.markdown(f"**{n_done} / {len(order)} tasks done**")
    if n_done < len(order):
        st.caption("Not all tasks are done yet — you can still download what's recorded.")
    finish_df = export_frame(load_ratings(pid))
    finish_df = finish_df[finish_df["session"] == session]
    st.download_button(
        "🏁 Finish", finish_df.to_csv(index=False).encode(),
        f"{pid}_{session.replace(' ', '')}_{datetime.now():%Y%m%d_%H%M}.csv", "text/csv",
        type="primary", disabled=finish_df.empty, key="finish", **FULL,
    )
    st.caption("Downloads this participant's ratings for this session as a CSV backup.")

with form_col:
    sel_col, next_col = st.columns([4, 1])
    with sel_col:
        idx = st.selectbox(
            "Task", range(len(order)), key="task_idx",
            format_func=lambda i: f"{i + 1}. {order[i]}" + ("  ✅" if order[i] in done_tasks else ""),
        )
    with next_col:
        st.write("")
        st.write("")
        if st.button("Next ▶", **FULL, disabled=idx >= len(order) - 1):
            st.session_state.pending_idx = idx + 1
            st.rerun()

    task = order[idx]
    retake = st.checkbox("Retake / rename (something happened and this task is being redone)",
                         key=f"retake|{pid}|{session}|{task}")
    save_as = task
    if retake:
        n = sum(1 for t in done["task"] if t.startswith(f"{task}_retake")) + 1
        save_as = st.text_input("Save this attempt as", value=f"{task}_retake{n}",
                                key=f"name|{pid}|{session}|{task}").strip() or f"{task}_retake{n}"
    elif task in done_tasks:
        st.info("This task is already recorded. Confirming again will overwrite it — tick Retake to keep both.")

    wkey = f"{pid}|{session}|{task}|{int(retake)}"

    st.markdown(f"### 1 · RPE — {save_as}")
    st.markdown("**How much physical effort are you currently exerting?** (6–20)")
    rpe = rating_widget(kind="rpe", value=st.session_state.get(f"rpe|{wkey}"), key=f"rpe|{wkey}", default=None)

    st.markdown("### 2 · NASA-TLX")
    st.caption("Place an “X” along each scale at the point that best indicates your experience. Click a vertical line.")
    tlx = rating_widget(kind="tlx", value=st.session_state.get(f"tlx|{wkey}"), key=f"tlx|{wkey}", default=None) or {}

    missing = (["RPE"] if rpe is None else []) + [k.capitalize() for k in TLX_KEYS if not tlx.get(k)]
    if missing:
        st.caption("Still to answer: " + ", ".join(missing))

    if st.button("✔ Confirm", type="primary", disabled=bool(missing), **FULL):
        clash = retake and save_as in set(done["task"])
        if clash:
            st.error(f"'{save_as}' already exists — choose another name.")
        else:
            err = save_rating(pid, session, save_as, task, retake, rpe, tlx)
            st.session_state.flash = [
                f"Saved {pid} · {session} · {save_as}" if err is None else
                f"⚠ {save_as} was NOT saved to the database ({err}). It is kept for the Finish CSV — "
                "click Finish before closing this page."
            ]
            if idx < len(order) - 1:
                st.session_state.pending_idx = idx + 1
            st.rerun()

with st.expander(f"Recorded data for {pid}"):
    mine = load_ratings(pid)
    if mine.empty:
        st.caption("Nothing yet.")
    else:
        st.dataframe(export_frame(mine), hide_index=True)
