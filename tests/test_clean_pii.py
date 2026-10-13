from src.data.clean import clean_brand_reply, clean_text, n_tokens, part_marker, split_signoff
from src.data.pii import mask_pii


def test_leading_mentions_urls_html_removed():
    t = "@AmazonHelp @115712 my order &amp; refund https://t.co/abc123 still missing"
    assert clean_text(t) == "my order & refund <URL> still missing"


def test_mid_text_numeric_mention_anonymised_brand_kept():
    assert clean_text("@AmazonHelp ask @115712 or @AmazonUK") == "ask <USER> or @AmazonUK"


def test_signoff_and_part_marker():
    text, initials, partial = clean_brand_reply("@387414 I'm sorry, please fill your details.1/2^SC")
    assert (text, initials, partial) == ("I'm sorry, please fill your details.", "SC", True)
    # Both orders and bracket styles seen in the real data
    assert clean_brand_reply("@1 Is this about the return? ^OG 1/2") == ("Is this about the return?", "OG", True)
    assert clean_brand_reply("@1 Amazon is a marketplace for sellers [1/2]") == ("Amazon is a marketplace for sellers", None, True)
    assert clean_brand_reply("@1 Happy to help! ^AB") == ("Happy to help!", "AB", False)
    assert split_signoff("No initials here") == ("No initials here", None)
    assert part_marker("first half 1/2") == (1, 2)
    assert part_marker("40/60 split is fine") is None


def test_pii_masks_specific_types():
    t, counts = mask_pii("order 112-8847261-1234567 email jo.doe+x@mail.co.uk call +44 7911 123456")
    assert t == "order <ORDER_ID> email <EMAIL> call <PHONE>"
    assert counts == {"<EMAIL>": 1, "<ORDER_ID>": 1, "<PHONE>": 1}


def test_pii_masks_card_and_long_numbers():
    assert mask_pii("card 4111 1111 1111 1111")[0] == "card <CARD>"
    # Real examples: 13-digit tracking ids and unseparated phone numbers are <NUMBER>, not <CARD>
    assert mask_pii("tracking 5180735251790")[0] == "tracking <NUMBER>"
    assert mask_pii("call 7042259011 my number")[0] == "call <NUMBER> my number"
    assert mask_pii("a call from 206-508-4014 claiming")[0] == "a call from <PHONE> claiming"


def test_pii_keeps_meaningful_short_numbers():
    for s in ["hold the power button for 40 seconds", "it is 3 days late", "part 2/2", "costs $25.99 on 11/23"]:
        assert mask_pii(s)[0] == s


def test_token_count_ignores_placeholders():
    assert n_tokens("<URL> <ORDER_ID> ok") == 1
    assert n_tokens("where is my package") == 4
