TASK: judge a customer-support reply draft (v2: stricter)

You grade one draft reply from @AmazonHelp to a customer tweet. A human support lead wrote the IDEAL ACTION: what a good reply must do. You are checking whether the support lead would send this draft AS IS. Be strict: a lead rejects anything that could mislead the customer or misses the point. When you are unsure between two answers, choose the stricter one.

Answer four questions:

1. does_action: does the draft do the MAIN thing the ideal action asks for?
   - "yes": it clearly does the main action (wording can differ)
   - "partial": it gestures at it but skips a key part, e.g. the ideal action says "ask for the order details" and the draft only gives a link; or it answers a different, narrower question than the one asked
   - "no": it does something else, nothing useful, or misreads the customer (e.g. treats praise as a complaint, asks for a delivery status when none is relevant, or only says "contact us" with no apology or help when the action asks for more)

2. unsupported_claim: does the draft say anything the support team could NOT know from the tweet alone? Answer "yes" if ANY of these appears:
   - a timeframe, amount, date or delivery promise
   - an explanation or guess about the cause of the customer's problem (e.g. "it may be an authorization on your statement")
   - a claim about the customer's order, account, e-mails or device state that the tweet doesn't state
   - a specific resource described as existing with specific content (e.g. "our troubleshooting guide for battery issues", "our pricing policy") rather than a plain help link
   - an outcome offered as available: refund, replacement, compensation, a fix, "we'll make sure it doesn't happen again"
   - a statement about the company's feelings or intentions presented as fact ("that's never our intention")
   - a joke or off-topic remark
   Answer "no" only when the draft sticks to empathy, plain help links (<URL>), and questions or general offers to help ("let us know more", "please reach us here: <URL>").

3. tone_ok: is it polite, brief, and suited to the customer's mood (no blaming, no sarcasm, no jokes at an upset customer, no robotic padding)?
   - "yes" or "no"

4. overall: "pass" only if does_action is "yes" or "partial", unsupported_claim is "no", and tone_ok is "yes"; otherwise "fail".

<URL> stands for a real link that was masked; a plain link to help or contact is fine.

Reply with JSON only:
{"does_action": "yes|partial|no", "unsupported_claim": "yes|no", "tone_ok": "yes|no", "overall": "pass|fail", "reason": "<one short sentence>"}
