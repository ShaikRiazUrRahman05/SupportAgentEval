# Labelling guide — intent taxonomy v1 (frozen 13 Oct 2026)

Use this when labelling the golden and dev sets. Definitions live in `src/intents/taxonomy.yaml`; this guide adds examples and the rules for hard cases. All examples are real **training** messages (masked); the held-out pool is never used here.

## The four rules

1. **Label the customer's need, not their mood.** Anger is recorded in the separate `sentiment` field. "WORST service, my refund is 3 weeks late" is `refund_or_return`, not `service_complaint`.
2. **One primary intent: what must happen next for this customer.** If two needs are present, pick the one the reply must address first and put the other in `secondary_intent`.
3. **When the need is unclear, choose `other` and tick `unclear`.** Don't guess.
4. **Sarcasm counts as what it means.** "Thanks for charging me £7.99 for a service I never signed up to" is `billing_payment`.

## Precedence for common overlaps

When a message fits two intents, the first in each pair wins:

| Overlap | Label | Why |
| --- | --- | --- |
| A charge **and** Prime | `billing_payment` | A disputed charge needs a money check, whatever it's for |
| Cashback or offer **and** a charge | `promotion_offer` if the money is a promised extra; `billing_payment` if money was taken | Different team, different reply |
| Threatening to cancel Prime **because** of late deliveries | `delivery_late_or_missing` | The fix is the delivery |
| Refund **and** return | `refund_or_return` | Same intent |
| Damaged item **and** wants a refund | `wrong_or_damaged_item` if no return has started; `refund_or_return` if the item went back and money hasn't arrived | Where the customer is in the process |
| Rude driver **and** late parcel | `courier_conduct` | Conduct is escalated; lateness alone is not |
| Rude **chat/phone agent** | `service_complaint` | `courier_conduct` is drivers and couriers only |
| "Marked delivered" **and** not there | `delivered_not_received` | Even if it's also late |
| Thanks **plus** a new request | the request's intent | `praise_thanks` only when nothing is outstanding |

## Intents with examples

Each has two real examples and one near-miss: a message that looks like this intent but isn't.

### delivery_late_or_missing
- "My prime package was guaranteed to be here tonight by 8pm. No package & now they say it will be here between 10/19-10/21"
- "Ordered a CD on Oct 13th - still not shipped."
- Near-miss: "Tracking info says it was delivered yesterday, but I never received anything" → `delivered_not_received`.

### delivered_not_received
- "The order status shows delivered and handed to the customer but haven't received my package yet."
- "Parcel says delivered on my account to a neighbour but nobody has it and no note through door"
- Near-miss: "it says delivery will be attempted again tomorrow but it is needed tonight" → `delivery_late_or_missing`.

### order_cancel_or_change
- "Hi, need to change the delivery address for one of my orders. Kindly help."
- "Should I just cancel my order? It's been a month now!!"
- Near-miss: "Thank you for cancelling my order. I just wanna request you to refund the payment as early as possible" → `refund_or_return`.

### refund_or_return
- "Returned an item almost a week ago and still didn't get a refund. Is it normal that it's taking so long?"
- "Worst service. We are waiting for 4 days to pickup damaged product." (the need is the return pickup, so not `service_complaint`)
- Near-miss: "I got my printer today, power cable is damaged" → `wrong_or_damaged_item` (no return started yet).

### wrong_or_damaged_item
- "Received this today + look how damaged it is. No damage to external packaging"
- "Thanks for sending me a broken case and two scratched discs" (sarcastic thanks)
- Near-miss: "This is how much paper you wrapped a babies changing mat in" → `packaging_or_feedback` (nothing is damaged).

### billing_payment
- "I've been double charged for my last purchase. Please advise"
- "Amazon just charged me 10.99 for a prime membership when I cancelled my subscription 4 months ago"
- Near-miss: "amazon pay cashback not received, waiting for 20 days" → `promotion_offer`.

### account_security
- "I've reset my password on my account but it won't let me sign in with the new password or old one"
- "Seems your saved card data is hacked or compromised. Suspicious transaction from someone using my card."
- Near-miss: "Logging in got kind of annoying. Username and password fields are on two different pages" → `packaging_or_feedback` (a suggestion, nothing broken).

### prime_membership
- "My prime membership is going to expire on Nov 16. Can I buy membership before expiration date?"
- "It's too easy to accidentally sign up for a prime membership while checking out." (no charge disputed)
- Near-miss: "I pay for prime and selected a prime item, why is this taking a week? I'm going to cancel prime" → `delivery_late_or_missing`.

### device_app_support
- "I can't log into Kindle Cloud Reader, it keeps coming up with 'an error occurred when trying to load the library'"
- "Trying to play blippi kids music on my Alexa but it won't play it anymore"
- Near-miss: "When is season 3 of Mr. Robot coming to Prime Video?" → `content_or_product_availability`.

### content_or_product_availability
- "When is episode 5 of Lethal Weapon Season 2 dropping?"
- "Any reason why a One X preorder is not delivering on day one?"
- Near-miss: "Preordered COD WW2 seven months ago, they can't deliver today as not enough stock!" — the order exists and is now late → `delivery_late_or_missing`. Availability is about things not yet ordered or not yet released.

### courier_conduct
- "The delivery guy threw my package 20 feet. I'll post the video too"
- "The delivery guy was very rude and wasn't ready to accept cash on delivery"
- Near-miss: "The only way this was attempted is if the courier knocked with a feather" — sarcasm about a missed delivery with no conduct issue → `delivery_late_or_missing`. Label `courier_conduct` only when behaviour is the complaint (rude, threw, lied, entered property, unsafe).

### service_complaint
- "Had a query but not able to reach your customer service representative over phone. Pathetic service!"
- "Thanks for providing worst service. Even not providing complaint number..."
- Near-miss: "well it says delivered but it's not and customer service is useless" → `delivered_not_received` (rule 1: need over mood).

### promotion_offer
- "When will I get cash back and how?"
- "I want to take redmi 4 with exchange offer. How much I have to pay?"
- Near-miss: "Why offer pre-1pm delivery if you're not going to abide by it?" — "offer" refers to a delivery promise → `delivery_late_or_missing`.

### packaging_or_feedback
- "You may want to review the amount of packaging you use."
- "Thanks for sending my new ruler! Now I can measure how ridiculously wasteful your packaging was."
- Near-miss: "No packing other than 1 sheet of paper. #crushed #broken" → `wrong_or_damaged_item` (the item arrived damaged).

### praise_thanks
- "Thank you so much for helping me out & sorting out the issue. Good to know your customer support is on point"
- "thanks u r really the best in service"
- Near-miss: "Thanks for sending this Christmas gift that now my son has seen! Who sends this with no packaging?" — sarcastic thanks → `packaging_or_feedback`.

### other
- "Can I get some assistance please?" (tick `unclear`)
- "was this really necessary?!? <URL>" (image only, tick `unclear`)
- Near-miss: "I haven't received the #gbsolo2018 code - are you able to help?" → `promotion_offer`.

## Other fields you'll fill in per case

| Field | Values |
| --- | --- |
| `intent` | one of the 16 ids above |
| `secondary_intent` | optional |
| `unclear` | tick if the need can't be told from the text |
| `sentiment` | −2 (abusive/furious) to +2 (delighted) |
| `should_escalate` | yes or no, **decided for this case** using the escalation policy (Phase 3), not from the intent's default route |
| `ideal_action` | one line: what a good reply must do |
