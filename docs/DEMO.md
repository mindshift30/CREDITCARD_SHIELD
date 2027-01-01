# CardShield AI | Six-minute demonstration

Use fictional workspaces and a separate browser profile for each role. Prepare the synthetic models and enable the seeded platform administrator before the talk. Use the local demo mail directory privately. Keep passwords, invitation links and one-time secrets off the projector. Have the screenshots available in case of an interruption.

| Time | Screen and action | Speaking notes |
|---|---|---|
| 0:00–0:55 | Register fictional Bank A. Select Enterprise Demo in Usage & plan, invite an analyst and accept in a separate profile. Register Bank B. | “A membership gives a role inside one bank. The server checks that membership against each request.” |
| 0:55–1:40 | Prepare the fictional catalogue, compare models, approve and activate the synthetic logistic candidate. Enable a hold rule for amount at least 500. | “This rule provides a repeatable review example. Model scores and rule actions are recorded separately.” |
| 1:40–2:40 | Keep the live monitor open. Simulate INR 100 and INR 9,000 on a fictional card. Show dashboard counts, transaction details, version, explanation and alert. Try the same transaction in Bank B. | “The second bank cannot read this record. A hold is simulated. No payment network is connected.” |
| 2:40–3:45 | As analyst inspect the linked case, begin investigating, request a draft and check the evidence. Edit and accept a note. Close with a reason and an inconclusive disposition. | “A stored score is evidence, never a verdict. Only a reviewer makes the disposition. An extractive or template draft is labelled.” |
| 3:45–4:40 | Show activation history. Set ordered review bands 20, 40 and 70. Export a transaction CSV covering today. | “Thresholds affect future policy. The original prediction keeps its version. Report downloads are authorised again.” |
| 4:40–5:40 | Issue an ingest key privately. Submit the same event twice through the API. Set the Enterprise monthly limit to usage from the platform console and send a new event. Revoke the key and retry. | “The duplicate returns the same ID. The quota and revoked key each prevent new writes. Platform users see aggregate usage.” |
| 5:40–6:00 | Return to model results. | “With 146 fraud labels among 3,200 fictional test rows, logistic regression found 59 and missed 87. A real deployment would require representative validation, monitoring and independent security review.” |

## Viva prompts

**Why a time split?** Training precedes validation and the final test window. Threshold selection uses validation. Future information must never inform an earlier transaction.

**Why precision and recall?** Always predicting legitimate would achieve 95.44% accuracy here and catch no fraud. The logistic model flagged 80 examples, of which 59 were labelled fraud. Its precision was 73.75%, recall 40.41%, F1 0.5221, average precision 0.5004 and ROC AUC 0.8363. Random forest had precision 48.99%, recall 50.00%, F1 0.4949, average precision 0.4773 and ROC AUC 0.8060. These measured results are specific to the generated data.

**Why keep the autoencoder separate?** It learns reconstruction from legitimate training rows. The 95th percentile of legitimate validation error defines unusual behaviour. Test precision was 23.38% and recall 32.19% with 154 false positives. An unusual purchase can be genuine. This experimental signal does not replace fraud risk.

**How do retries work?** The transaction and outbox commit together. Consumers can deduplicate by event ID. The sandbox simulates signed delivery and retry responses. Agent workers use database row locks and recheck permissions when executing a queued task.

**What happens without AI services?** A locally activated model can score compatible events. An unavailable requested model routes to review. Knowledge retrieval ranks approved tenant chunks locally and abstains without relevant evidence. No generative provider is needed.

**What would production require?** Independent evaluation and calibration, real consent and retention policies, secure deployment, monitored infrastructure, protected backups, incident response and integration testing. This demonstration processes fictional data only.

**How fast is the demo?** On the test laptop, ten clients submitting to one card had end-to-end p95 of 1.19 to 1.29 seconds when the first concurrent wave was measured. After a separate full warm-up wave, p95 was 0.55 to 0.60 seconds. The one-second goal is only partially met. The browser may wait longer on the very first score. The backend still computes explanations and anomaly evidence and commits quota and investigation records together.
