import pandas as pd

from src.data.threads import build_raw_cases

B = "AmazonHelp"


def _df(rows):
    df = pd.DataFrame(rows, columns=["tweet_id", "author_id", "inbound", "t", "text", "in_response_to_tweet_id"])
    df["created_at"] = pd.to_datetime("2017-11-01", utc=True) + pd.to_timedelta(df["t"], unit="m")
    df["in_response_to_tweet_id"] = df["in_response_to_tweet_id"].astype("Int64")
    return df.drop(columns="t")


def test_opening_merges_customer_followups_first_brand_reply_only():
    df = _df([
        (1, "111", True, 0, "@AmazonHelp my package is late", None),
        (2, "111", True, 1, "@AmazonHelp and the box is damaged", 1),
        (3, B, False, 5, "@111 Sorry! Please reach out here 1/2", 2),
        (4, B, False, 6, "@111 so we can help ^AB", 3),
        (5, "111", True, 9, "@AmazonHelp thanks", 4),
    ])
    case = build_raw_cases(df, B, max_opening=5).iloc[0]
    assert case["opening_tweet_ids"] == [1, 2]
    # Split replies are not merged (unreliable threading in the dataset); flagged in clean.py
    assert case["brand_reply_ids"] == [3]
    assert case["answered"] and case["reply_delay_min"] == 4
    assert case["thread_n_tweets"] == 5 and case["thread_n_customer_tweets"] == 3


def test_mid_thread_customer_tweets_are_not_openings_and_unanswered_kept():
    df = _df([
        (10, "222", True, 0, "@AmazonHelp where is my refund", None),
        (11, B, False, 3, "@222 Let us check ^CD", 10),
        (12, "222", True, 4, "@AmazonHelp yes I did that already", 11),
        (20, "333", True, 0, "@AmazonHelp hello??", None),
        (30, "444", True, 0, "@OtherBrand not for amazon", None),
        (40, "555", True, 0, "@115821 anonymised handle, brand answers", None),
        (41, B, False, 2, "@555 Happy to help ^EF", 40),
    ])
    cases = build_raw_cases(df, B, max_opening=5).set_index("root_tweet_id")
    # 12 is mid-thread, 30 is another brand, 40 has an anonymised handle but the brand answered
    assert list(cases.index) == [10, 20, 40]
    assert cases.loc[10, "answered"] and not cases.loc[20, "answered"]
