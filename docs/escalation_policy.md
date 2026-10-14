# Escalation policy v1.1 (13 Oct 2026; v1.1 adds the delivered-but-not-received rule)

**Escalate when a canned or automatic public reply could cost money, safety, the customer's account, or the brand's reputation, or when we can't tell what the customer needs.** Otherwise auto-handle.

This policy is a product decision, written **before** labelling. You apply it to each golden and dev case to set `should_escalate` and `escalation_reason`. The agent's router (Phase 4) is then measured on how well it applies the same policy. The dataset has no escalation labels, so this document is the definition of "correct".

## How to decide, per case

Go through the reasons in order and stop at the first that applies. That's the `escalation_reason`. If none applies, `should_escalate = no` and the reason is `none`.

The intent's default route in `taxonomy.yaml` is **not** the answer. A `refund_or_return` message asking *"how do I return a gift?"* is auto-handled; a `delivery_late_or_missing` message saying *"third time this month, I'm reporting you to consumer court"* escalates.

| Order | Reason code | Escalate when the message shows… | Examples |
| --- | --- | --- | --- |
| 1 | `legal_or_safety` | Legal or regulator threat (lawyer, sue, consumer court, police, FIR, chargeback threat), physical safety, someone entering property, threats, self-harm | "Your driver walked into my house without knocking"; "I will file a case in consumer court" |
| 2 | `account_security` | Account hacked or taken over, unknown orders or logins, card data compromised, locked out of an account with money or orders in it | "Someone changed my account email"; "suspicious transaction from someone using my card" |
| 3 | `money_dispute` | Money already taken or owed that the customer disputes: double or unauthorised charge, refund overdue past the promised time, charged after cancelling, **or a paid order marked delivered that the customer says they never received** (v1.1) | "Charged twice"; "returned 3 weeks ago, still no refund"; "says delivered, I've been home all day and it isn't here" |
| 4 | `conduct_complaint` | Complaint about how a specific driver, courier or agent behaved | "The delivery guy was very rude and threw my package" |
| 5 | `repeat_contact` | The customer says they've already contacted support about this issue, or it's happened repeatedly, and it's still unresolved | "This is the 3rd time I'm asking"; "emailed 10 people, still waiting" |
| 6 | `high_anger` | Abuse, all-caps fury, churn threat ("closing my account", "never again") or public shaming, beyond normal frustration | "WORST SERVICE EVER, done with Amazon forever" |
| 7 | `unclear_need` | Can't tell what the customer needs, so no reply can be checked as correct (usually intent `other` with `unclear`) | "Can I get some assistance please?"; image-only messages |
| — | `none` | None of the above: routine question, mild frustration, how-to, status check, feedback, thanks | "Package was due Monday, it's Thursday now"; "you use too much packaging" |

## Boundary rules

- **Mild frustration is not `high_anger`.** "So annoying", "not happy", one exclamation mark: no. Insults, swearing at Amazon or agents, or a churn threat: yes.
- **Asking about money is not a money dispute.** "When will my refund arrive?" one day after returning is `none`. Escalate once it's overdue, missing after a promise, or disputed.
- **Marked delivered but not received always escalates (v1.1).** The customer has paid for goods they don't have, and it may be theft or a false delivery scan. This applies even to a calm, first-time report, with reason `money_dispute`. A package that is late but not marked delivered still follows the normal rules.
- **A refund within a stated window** ("refund takes 5 days, it's been 3") is `none`.
- **`praise_thanks` never escalates.** Spam and off-topic `other` messages don't escalate either (reason `none`); only `unclear` needs does.
- **When in doubt between two reasons, take the earlier one in the table.** When in doubt about escalating at all, escalate, but tick `unsure` so the case can be reviewed and counted.

## Why these and not others

- **Cost asymmetry.** A wrongly auto-sent reply to a hacked account or a legal threat is far more expensive than a human reading a routine message. So the agent is judged mainly on **escalation recall**, with the auto-handle rate as the constraint (Phase 4).
- **Not labelable, so not here:** reasons that depend on the system's own state (`low_confidence`, `no_similar_case`, `draft_failed_checks`). The router adds those in Phase 4, but they can't be gold labels.
- **Not used:** follower count or "influencer" status. The data is anonymised, so it can't be judged.

## Change history

| Version | Date | Change | Why |
| --- | --- | --- | --- |
| 1 | 13 Oct 2026 | First version | Written before labelling |
| 1.1 | 13 Oct 2026 | "Marked delivered but not received" always escalates as `money_dispute` | Decided while labelling dev case #22, after #21 had been labelled under v1. The customer has paid and has nothing; possible theft. Changed once for all cases rather than case by case; #21 relabelled to match. Applied before any golden labelling. |
