"""Quick profile used to choose the brand (13 Oct 2026). Keyword-based, approximate.

Usage: python scripts/profile_brands.py   (expects data/raw/twcs_<Brand>.csv[.gz])
"""
import os
import pandas as pd
def prof(brand, path):
    df = pd.read_csv(path, dtype={"response_tweet_id": str})
    df["in_resp"] = df["in_response_to_tweet_id"].astype("Int64")
    by_id = df.set_index("tweet_id")
    brand_t = df[df.author_id == brand]
    cust = df[df.inbound]
    # opening customer tweets: inbound with no parent
    roots = cust[cust.in_resp.isna()]
    # first brand reply to a root
    rep = brand_t[brand_t.in_resp.isin(roots.tweet_id)]
    answered = rep.in_resp.nunique()
    txt = brand_t.text.fillna("")
    dm = txt.str.contains(r"\b(?:DM|direct message|send us a (?:DM|message)|reach out (?:to us )?(?:here|via)|https://t\.co)\b", case=False)
    strip = txt.str.replace(r"@\w+", "", regex=True).str.replace(r"https?://\S+","",regex=True).str.replace(r"\^\w+","",regex=True).str.strip()
    # "DM only": mentions DM and is short with no troubleshooting verbs
    steps = txt.str.contains(r"\b(?:try|restart|update|reinstall|clear|go to|settings|log out|sign out|check|tap|select|navigate|turn off|reset)\b", case=False)
    dm_only = dm & ~steps
    rt = roots.text.fillna("")
    eng = rt.apply(lambda t: sum(ord(c)<128 for c in t)/max(len(t),1) > 0.9)
    sign = txt.str.contains(r"\^\w+|-\w{1,3}$").mean()
    lo = pd.to_datetime(df.created_at, format="%a %b %d %H:%M:%S %z %Y", errors="coerce")
    return dict(brand=brand, opening_msgs=len(roots), answered_openings=answered,
        pct_english=round(eng.mean()*100,1), brand_replies=len(brand_t),
        pct_mention_dm=round(dm.mean()*100,1), pct_dm_only=round(dm_only.mean()*100,1),
        pct_with_steps=round(steps.mean()*100,1), median_reply_chars=int(strip.str.len().median()),
        pct_signoff=round(sign*100,1), date_min=str(lo.min())[:10], date_max=str(lo.max())[:10])
def path(b):
    p = f"data/raw/twcs_{b}.csv"
    return p if os.path.exists(p) else p + ".gz"

rows = [prof(b, path(b)) for b in ["AmazonHelp", "AppleSupport", "SpotifyCares"]]
print(pd.DataFrame(rows).set_index("brand").T.to_string())
