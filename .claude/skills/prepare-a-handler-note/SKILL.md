---
name: prepare-a-handler-note
description: Prepare a claims handler's note for a claim in the queue. Use when asked to look at the handler queue or at a claim id that is waiting for a person.
---

# Prepare a handler note

1. Read the claim with `GET /v1/claims/<id>` (handler key) or from `results/examples.json`: the flags, the steps and the reads.
2. For each flag, quote the evidence: the sentence from the medical report, the line sum against the total, the treatment date against the trip, the invoice fingerprint and the claim that already paid it.
3. Say what the policy says about it (`configs/world.yml` products: limit, excess, add-on) and what the handler has to decide.
4. Suggest an outcome and, for a payment, the amount the platform computed and how (claimed, currency, rate date, excess, limit).
5. Never send a decision. Pay or deny is the handler's call through `POST /v1/claims/<id>/decision`; a denial needs a reason the customer can read, written by the handler.
6. Write no names or diagnoses into any log, ticket or chat message; refer to the claim id.
