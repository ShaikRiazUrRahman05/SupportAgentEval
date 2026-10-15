"""Blind rating app: rate drafts with the same four questions the judge answers.

Run:  make rate        (after `make rating-sample`)
You never see which system wrote a draft, or what the judge said.
"""
import sys
from pathlib import Path

import streamlit as st
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.eval.rating import QUESTIONS, latest_ratings, rating_paths, save_rating  # noqa: E402
from src.golden.store import read_jsonl  # noqa: E402

st.set_page_config(page_title="Rate drafts", layout="centered")
cfg = yaml.safe_load(open("configs/default.yaml"))
p = rating_paths(cfg)
items = read_jsonl(p["items"])
if not items:
    st.error("No rating sample yet. Run `make rating-sample` first.")
    st.stop()
done = latest_ratings(p["ratings"])

st.sidebar.write(f"**{len(done)} / {len(items)} rated**")
st.sidebar.progress(len(done) / len(items))
jump = st.sidebar.selectbox("Go to item", ["next unrated"] + [i["item"] for i in items])
if "cur" not in st.session_state or jump != st.session_state.get("last_jump"):
    st.session_state.last_jump = jump
    if jump == "next unrated":
        todo = [i["item"] for i in items if i["item"] not in done]
        st.session_state.cur = todo[0] if todo else None
    else:
        st.session_state.cur = jump
cur = st.session_state.cur
if cur is None:
    st.success("All drafts are rated. Next: `make agreement`.")
    st.stop()
it = next(i for i in items if i["item"] == cur)
prev = done.get(cur, {})

st.markdown(f"### Draft {cur} of {len(items)}")
st.markdown("**Customer tweet**")
st.info(it["customer_text"])
st.markdown(f"**Ideal action (your label):** {it['ideal_action']}")
st.markdown("**Draft reply**")
st.success(it["draft"])

with st.form(f"rate_{cur}"):
    labels = {
        "does_action": "1. Does the draft do what the ideal action says? (any wording counts)",
        "unsupported_claim": "2. Does it state a specific it couldn't know, or promise an outcome? (timeframes, amounts, policies as fact, refunds…)",
        "tone_ok": "3. Is the tone polite, brief and suited to the customer's mood?",
    }
    answers = {}
    for k, opts in QUESTIONS.items():
        answers[k] = st.radio(labels[k], [""] + opts, horizontal=True,
                              index=([""] + opts).index(prev.get(k, "")) if prev.get(k) in opts else 0)
    note = st.text_input("Note (optional)", value=prev.get("note") or "")
    ok = st.form_submit_button("Save rating", type="primary")

if ok:
    try:
        save_rating(p["ratings"], cur, answers, note.strip() or None)
        st.session_state.last_jump = None   # move on to the next unrated item
        st.rerun()
    except ValueError as e:
        st.error(str(e))

st.caption("Overall = pass only if 1 is yes/partial, 2 is no and 3 is yes. It is computed for you.")
