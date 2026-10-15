# Golden labelling checklist (one page)

Use with `docs/labelling_guide.md` and `docs/escalation_policy.md`. Built from the mistakes found in the dev set.

## Per case: five questions, in this order

1. **What does the customer need next?** That's the intent. Ignore their mood here.
2. **Is there a second, different need?** That's the secondary intent; otherwise leave it empty.
3. **Can I really not tell what they need?** Only then: intent `other` + tick **Unclear** → escalate `unclear_need`.
4. **Escalation:** go down the policy table and stop at the first reason that applies:
   legal/safety → account security → money dispute → courier conduct → repeat contact → high anger → unclear need → otherwise `none`.
5. **Ideal action:** one line, *what the reply must DO*: "Apologise for X and ask for / explain Y." No quotes, no menu paths, no timeframes.

## The traps found in dev (each made 3+ errors)

| Trap | Rule |
| --- | --- |
| "Late" labelled `delivered_not_received` | `delivered_not_received` only if **tracking says delivered**. Late / delayed / not arrived = `delivery_late_or_missing`. |
| Marked delivered but `no` escalation | **Always** escalate `money_dispute` (policy v1.1). |
| `conduct_complaint` on a late, lost or misrouted parcel | Only for **driver/courier behaviour**: rude, threw it, never knocked, falsely marked attempted, left it unsafe against instructions. |
| `legal_or_safety` without a legal or safety word | Needs a legal threat (sue, court, police, chargeback) or a physical safety issue. |
| Unclear ticked on a clear message | Unclear = you **cannot tell the need**. Jokes, sarcasm and suggestions are not unclear. |
| `other` used for a real topic | Sarcasm about a late order is a delivery case; a feature suggestion is `packaging_or_feedback`; a contest is `promotion_offer`. |
| Reply text pasted as ideal action | Describe the action, not the wording. Details you can't verify mislead the judge. |

## Quick escalation reminders

- One late order, calm or mildly annoyed → **no**.
- "Again", "second time", "already contacted / chatted / DMed" → `repeat_contact`.
- Swearing at Amazon, all-caps fury, "I'm done", "closing my account" → `high_anger` (unless a higher reason applies).
- Two reasons apply → the one **higher** in the table.
- `praise_thanks` never escalates. Off-topic `other` (not Unclear) doesn't escalate.

## Process

- Sittings of about 50 cases. After each: `make check-golden`, fix every **ERROR**, look at each **WARN** (fix it, or keep it, tick Unsure and add a note), then commit.
- A genuinely new kind of case the rules don't cover → stop, note it, and change the **policy** once for all cases. Never decide case by case.
- `make check-golden` only enforces written rules; it never says what a label should be. The judgement stays yours.

## Writing the ideal action

It's **not a reply**. It's an instruction for a support agent: what the reply must **do**. The judge checks the agent's reply against it, so wording or invented details in it penalise good replies unfairly.

**Formula:** `[Acknowledge] + [main action] (+ one extra action if needed)`, one line, **25 words or fewer**.

| Verb | Use for |
| --- | --- |
| Apologise for… / Thank… / Acknowledge… | the opening |
| Ask for… | order details, error message, device… |
| Direct to… | returns page, customer service, account settings… |
| Explain… | general facts you're sure of |
| Tell them a team member will look into it | **escalated** cases |

**Never include:** numbers, timeframes, menu paths (`>`), refund promises, quotation marks.

| Customer (made up) | ❌ Reply-style | ✅ Action-style |
| --- | --- | --- |
| Prime order meant to come yesterday, still nothing | "So sorry! Check Your Orders > Track Package; if not here in 2 days we'll refund." | Apologise for the delay and ask for the order details to check its status. |
| Tracking says delivered, nothing here | "Please wait 48 hours, then contact us for a refund." | Apologise, acknowledge it's marked delivered but missing, and tell them a team member will investigate. |
| Charged for Prime, never signed up | "Cancel at Your Account > Memberships; refund in 3-5 days." | Apologise and direct them to customer service to review the charge and cancel if they want. |
| Arrived overnight, amazing 👏 | | Thank them for the kind words. |
| "seriously??" | | Ask what went wrong so they can help. |
| Account locked, orders pending | | Apologise, tell them not to share account details here, and say a team member will help restore access. |

**Check before saving:** one line? starts with a verb? no numbers, paths, promises or quotes? would **two different good replies** both pass it?
Auto-handled → the action solves it or points to where it gets solved; it **never** promises a team member (the checker flags this as an error). Escalated → either a hand-over or the substantive action a human should take is fine, because the draft goes to a human anyway.
