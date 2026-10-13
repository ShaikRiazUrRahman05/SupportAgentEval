"""Load a brand extract and turn tweets into cases.

A *case* = the customer's opening message to the brand (their consecutive
tweets before the first brand reply, merged) + the brand's first reply
+ thread statistics.

Split brand replies ("1/2", "2/2") are NOT merged: in this dataset the two parts
are often threaded to different tweets with inconsistent timestamps, so they
cannot be paired reliably. They are flagged as partial downstream instead.

Only customer-initiated threads count: the root tweet is inbound and replies
to nothing. Customer tweets from the middle of a thread are never treated as
opening messages, because "yes, I did that already" is not a new request.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import pandas as pd


TIME_FORMAT = "%a %b %d %H:%M:%S %z %Y"


def load_tweets(path: str) -> pd.DataFrame:
    df = pd.read_csv(
        path,
        dtype={"tweet_id": "int64", "author_id": str, "text": str, "response_tweet_id": str},
    )
    df["in_response_to_tweet_id"] = df["in_response_to_tweet_id"].astype("Int64")
    df["inbound"] = df["inbound"].astype(str).str.lower().eq("true")
    df["created_at"] = pd.to_datetime(df["created_at"], format=TIME_FORMAT, utc=True)
    df["text"] = df["text"].fillna("")
    return df.sort_values(["created_at", "tweet_id"]).reset_index(drop=True)


@dataclass
class ThreadIndex:
    author: dict[int, str]
    text: dict[int, str]
    time: dict[int, pd.Timestamp]
    children: dict[int, list[int]]  # parent -> replies, oldest first

    @classmethod
    def build(cls, df: pd.DataFrame) -> "ThreadIndex":
        children: dict[int, list[int]] = defaultdict(list)
        for tid, parent in zip(df["tweet_id"], df["in_response_to_tweet_id"]):
            if pd.notna(parent):
                children[int(parent)].append(int(tid))
        return cls(
            author=dict(zip(df["tweet_id"], df["author_id"])),
            text=dict(zip(df["tweet_id"], df["text"])),
            time=dict(zip(df["tweet_id"], df["created_at"])),
            children=children,
        )

    def subtree(self, root: int) -> list[int]:
        out, stack = [], [root]
        while stack:
            t = stack.pop()
            out.append(t)
            stack.extend(self.children.get(t, []))
        return out


def build_raw_cases(df: pd.DataFrame, brand: str, max_opening: int) -> pd.DataFrame:
    """One row per customer-initiated thread addressed to the brand. Text is still raw here."""
    idx = ThreadIndex.build(df)
    roots = df[df["inbound"] & df["in_response_to_tweet_id"].isna()]
    names_brand = roots["text"].str.contains("@" + brand, case=False, regex=False)

    rows = []
    for root, customer, named in zip(roots["tweet_id"], roots["author_id"], names_brand):
        root = int(root)
        thread = idx.subtree(root)
        # The dataset anonymises many brand handles to numbers ("@115821"), so a root counts
        # as addressed to the brand if it names the brand OR the brand replied in its thread.
        if not named and not any(idx.author[t] == brand for t in thread):
            continue
        chain, reply = [root], None
        while True:
            kids = idx.children.get(chain[-1], [])
            brand_kids = [k for k in kids if idx.author[k] == brand]
            if brand_kids:
                reply = brand_kids[0]
                break
            own = [k for k in kids if idx.author[k] == customer]
            if own and len(chain) < max_opening:
                chain.append(own[0])
                continue
            break

        reply_parts = [reply] if reply is not None else []

        rows.append(
            {
                "case_id": f"c{root}",
                "root_tweet_id": root,
                "customer_id": customer,
                "created_at": idx.time[root],
                "opening_tweet_ids": chain,
                "n_opening_tweets": len(chain),
                "customer_text_raw": " ".join(idx.text[t] for t in chain),
                "brand_reply_ids": reply_parts,
                "n_reply_parts": len(reply_parts),
                "brand_reply_raw": " ".join(idx.text[t] for t in reply_parts),
                "reply_delay_min": (
                    (idx.time[reply] - idx.time[chain[-1]]).total_seconds() / 60 if reply else None
                ),
                "thread_n_tweets": len(thread),
                "thread_n_customer_tweets": sum(idx.author[t] == customer for t in thread),
                "thread_n_brand_tweets": sum(idx.author[t] == brand for t in thread),
                "answered": reply is not None,
            }
        )
    return pd.DataFrame(rows)
