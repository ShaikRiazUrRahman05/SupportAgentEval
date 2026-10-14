"""Blind labelling app for the dev and golden sets.

Run:  make label      (or: streamlit run app/label.py)

- One case at a time, in random order; the sampling slice is never shown.
- The brand's historical reply is hidden until you save your label, so it can't anchor you.
- Every save is appended to data/golden/<set>_v1_labels.jsonl: stop any time, it resumes where you left off.
- "Relabel" mode re-shows 40 golden cases without your earlier labels, for the self-agreement check.
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.golden.store import (REASONS, SENTIMENTS, intent_ids, latest_labels, load_cases, paths,  # noqa: E402
                              save, validate)

CFG = yaml.safe_load(open("configs/default.yaml"))
G = CFG["golden"]
INTENTS = intent_ids()

st.set_page_config(page_title="Label cases", layout="centered")

with st.sidebar:
    st.header("Labelling")
    mode = st.radio("Set", ["dev", "golden", "relabel"], help="Label dev first: it runs the 'other' coverage check.")
    cases_path, labels_path = paths(G["out_dir"], G["version"], mode)
    if not cases_path.exists():
        st.error(f"{cases_path} not found. Run `make sample` first.")
        st.stop()
    cases = load_cases(cases_path, mode, CFG["seed"])
    done = latest_labels(labels_path)
    n_done = sum(c["case_id"] in done for c in cases)
    st.progress(n_done / len(cases), text=f"{n_done} / {len(cases)} labelled")
    if done:
        other = sum(r["intent"] == "other" for r in done.values()) / len(done)
        esc = sum(r["should_escalate"] == "yes" for r in done.values()) / len(done)
        st.caption(f"`other`: {other:.0%} (limit 15%) · escalate: {esc:.0%}")
    st.caption("Guides: `docs/labelling_guide.md`, `docs/escalation_policy.md`")
    pending = [c for c in cases if c["case_id"] not in done]
    labels_for_jump = [f"#{c['order']}" + (" ✓" if c["case_id"] in done else "") for c in cases]
    jump = st.selectbox("Go to case", ["next unlabelled"] + labels_for_jump)

saved = st.session_state.get("saved")
if saved and saved[0] == mode and jump == "next unlabelled":
    # stay on the case just saved, so its brand reply can be shown, until "Next" is clicked
    case = next(c for c in cases if c["case_id"] == saved[1])
elif jump == "next unlabelled":
    if not pending:
        st.success("All cases in this set are labelled. Commit the labels file.")
        st.stop()
    case = pending[0]
else:
    case = cases[labels_for_jump.index(jump)]

cid = case["case_id"]
prev = {} if mode == "relabel" else done.get(cid, {})
just_saved = st.session_state.get("saved") == (mode, cid)

st.subheader(f"Case #{case['order']}")
st.markdown(f"> {case['customer_text']}")
meta = f"{case['created_at'][:10]}"
if case["n_opening_tweets"] > 1:
    meta += f" · {case['n_opening_tweets']} customer tweets merged"
st.caption(meta)


def idx(options: list, value, default: int = 0) -> int:
    return options.index(value) if value in options else default


with st.form(f"form_{mode}_{cid}"):
    intent = st.selectbox("Intent", [""] + INTENTS, index=idx([""] + INTENTS, prev.get("intent")))
    secondary = st.selectbox("Secondary intent (optional)", [""] + INTENTS,
                             index=idx([""] + INTENTS, prev.get("secondary_intent")))
    unclear = st.checkbox("Unclear: can't tell what the customer needs", value=prev.get("unclear", False))
    sentiment = st.select_slider("Sentiment (−2 furious … +2 delighted)", SENTIMENTS,
                                 value=prev.get("sentiment") if prev.get("sentiment") in SENTIMENTS else 0)
    c1, c2 = st.columns(2)
    escalate = c1.radio("Should escalate?", ["", "no", "yes"], index=idx(["", "no", "yes"], prev.get("should_escalate")),
                        horizontal=True)
    reason = c2.selectbox("Escalation reason", REASONS, index=idx(REASONS, prev.get("escalation_reason")))
    unsure = st.checkbox("Unsure about the escalation call", value=prev.get("unsure", False))
    ideal = st.text_input("Ideal action: what a good reply must do (one line)", value=prev.get("ideal_action") or "")
    notes = st.text_input("Notes (optional)", value=prev.get("notes") or "")
    submitted = st.form_submit_button("Save label", type="primary")

if submitted:
    rec = {"case_id": cid, "intent": intent, "secondary_intent": secondary or None, "unclear": unclear,
           "sentiment": sentiment, "should_escalate": escalate, "escalation_reason": reason, "unsure": unsure,
           "ideal_action": (ideal or "").strip(), "notes": (notes or "").strip() or None}
    errs = validate(rec, INTENTS)
    if errs:
        for e in errs:
            st.error(e)
    else:
        save(labels_path, rec, mode)
        st.session_state["saved"] = (mode, cid)
        st.rerun()

if just_saved or (prev and mode != "relabel"):
    st.success("Saved." if just_saved else "Already labelled: saving again replaces the earlier label.")
    with st.expander("How the brand actually replied (shown only after labelling)", expanded=just_saved):
        st.write(case["brand_reply"])
    if just_saved and st.button("Next case →", type="primary"):
        st.session_state.pop("saved", None)
        st.rerun()
