"""
Cut the Kaggle "Customer Support on Twitter" file (twcs.csv, ~500 MB) down to one brand
so it is small enough to upload / iterate on.

Usage:
    python extract_brand.py twcs.csv --list-brands          # show the biggest brands
    python extract_brand.py twcs.csv --brand SpotifyCares   # writes twcs_SpotifyCares.csv

Columns kept as-is: tweet_id, author_id, inbound, created_at, text,
                    response_tweet_id, in_response_to_tweet_id
Needs only pandas.
"""
import argparse
import pandas as pd

CHUNK = 200_000


def list_brands(path, top=30):
    counts = None
    for ch in pd.read_csv(path, chunksize=CHUNK, usecols=["author_id", "inbound"]):
        c = ch.loc[~ch["inbound"], "author_id"].value_counts()
        counts = c if counts is None else counts.add(c, fill_value=0)
    print(counts.sort_values(ascending=False).head(top).astype(int).to_string())


def extract(path, brand):
    handle = "@" + brand.lower()
    keep, wanted_parents = [], set()

    # Pass 1: brand's own tweets + any customer tweet that @mentions the brand.
    for ch in pd.read_csv(path, chunksize=CHUNK, dtype={"response_tweet_id": str}):
        mask = (ch["author_id"] == brand) | ch["text"].str.lower().str.contains(handle, regex=False, na=False)
        sel = ch[mask]
        keep.append(sel)
        wanted_parents.update(sel["in_response_to_tweet_id"].dropna().astype("int64").tolist())
    df = pd.concat(keep)

    # Pass 2: pull in thread parents that did not mention the brand (rare, but keeps threads whole).
    missing = wanted_parents - set(df["tweet_id"])
    if missing:
        extra = []
        for ch in pd.read_csv(path, chunksize=CHUNK, dtype={"response_tweet_id": str}):
            extra.append(ch[ch["tweet_id"].isin(missing)])
        df = pd.concat([df] + extra)

    df = df.drop_duplicates("tweet_id").sort_values("tweet_id")
    out = f"twcs_{brand}.csv"
    df.to_csv(out, index=False)
    print(f"wrote {out}: {len(df):,} tweets "
          f"({(~df['inbound']).sum():,} brand, {df['inbound'].sum():,} customer)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--brand")
    ap.add_argument("--list-brands", action="store_true")
    a = ap.parse_args()
    if a.list_brands:
        list_brands(a.csv)
    elif a.brand:
        extract(a.csv, a.brand)
    else:
        ap.error("pass --brand NAME or --list-brands")
