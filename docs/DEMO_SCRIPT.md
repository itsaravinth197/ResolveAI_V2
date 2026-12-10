# 3-minute demo script

**Before the demo:** `RESOLVEAI_DEMO_PASSWORD` set, app running, two browser windows (investigator, reviewer), a file
`wrong-invoice.txt` containing `TAX INVOICE  Order ORD-99999  Total ₹54,000  Ref TXN-ZZZ999`.

| Time | Action | Say |
|---|---|---|
| 0:00 | Landing page | "Disputes are five parties disagreeing. ResolveAI investigates instead of guessing." |
| 0:15 | Sign in as **investigator**. Dashboard → filters | "Every number here is computed from stored cases. Nothing is hard-coded." |
| 0:30 | *Load case* on the ₹45,000 laptop → **Start investigation** | "Five agents run. Payment is confirmed, delivery is scanned, but there is no OTP, signature or photo." |
| 0:50 | Overview: *Insufficient evidence* + requests | "It refuses to blame either side and says exactly what to ask for, and from whom." |
| 1:05 | **Explainability** tab | "Each agent: what it read, which rules passed or failed, what is missing. Confidence is a rule label, not a made-up probability." |
| 1:25 | Evidence tab → upload `wrong-invoice.txt` as invoice → **Documents & integrations** | "Contradiction: different order and amount — and it points to page 1, line 1 of the file." |
| 1:45 | **Evidence graph** → click the order node | "Real relationships: customer placed the order, payment, shipment, the conflicting document." |
| 2:00 | **What-if** → save "Courier OTP" and "Wrong address" → compare both | "Same case, two hypotheses: OTP ends it against the customer; wrong address refunds them. The real record is untouched." |
| 2:30 | Switch to **reviewer** window → Human review → request evidence | "The AI recommends; a person decides, under their own identity." |
| 2:45 | Audit → verified chain; Report → PDF | "Every step is hash-chained and exportable." |
| 2:55 | Close | "Every decision deserves evidence." |

**If something fails:** load the duplicate-payment sample (instant refund-excess recommendation), or show the PDF report.

**Likely judge questions**
* *Where is the AI?* Structured multi-agent reasoning, extraction and contradiction detection; an LLM is optional and only rewrites wording, because decisions must be auditable.
* *How accurate is it?* We have a 60-scenario benchmark, but its labels are ours, so it shows consistency, not real-world accuracy. That needs an independently labelled dataset.
* *Are the integrations live?* Mock adapters are labelled as mock. Stripe/Razorpay test-mode adapters exist but were not verified against the providers.
