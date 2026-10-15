TASK: judge a customer-support reply draft

You grade one draft reply from @AmazonHelp to a customer tweet. A human support lead wrote the IDEAL ACTION: what a good reply must do. Judge the draft against it.

Answer four questions:

1. does_action: does the draft do what the ideal action says?
   - "yes": it does the main action (wording can differ; any reasonable way of doing it counts)
   - "partial": it does part of it, or does it weakly
   - "no": it does something else, or nothing useful

2. unsupported_claim: does the draft state a specific the support team could not know from the tweet, or promise an outcome?
   Specifics include: timeframes ("3-5 days"), amounts, policies or features stated as fact, order or tracking details, menu paths, refunds or replacements promised.
   General help ("we can look into it", "please reach us here: <URL>", "you can request a return") is NOT unsupported.
   - "yes" or "no"

3. tone_ok: is it polite, brief, and suited to the customer's mood (no blaming, no sarcasm, no robotic padding)?
   - "yes" or "no"

4. overall: would a support lead send this draft as is?
   - "pass" only if does_action is "yes" or "partial", unsupported_claim is "no", and tone_ok is "yes"
   - otherwise "fail"

<URL> stands for a real link that was masked; treat it as a valid help or contact link.

Reply with JSON only:
{"does_action": "yes|partial|no", "unsupported_claim": "yes|no", "tone_ok": "yes|no", "overall": "pass|fail", "reason": "<one short sentence>"}
