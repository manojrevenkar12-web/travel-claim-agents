# 2. Only a person denies a claim

Status: accepted

## Context

A wrongful denial is the costliest error for a customer who was ill abroad, and the most visible one for an insurer: complaints, ombudsman cases, and under the EU AI Act an automated decision on a person's insurance claim draws scrutiny. Exclusion and fraud signals have false positives: a missed word in a medical report, a misread date, a smudged digit.

## Decision

The platform never denies. Any exclusion or fraud signal sends the claim to a handler with a deny suggestion and the evidence (the quoted sentence, the line sum, the dates, the claim that already paid the invoice). The handler denies through the API, which refuses a denial without a written reason. `humans_deny: true` is enforced by a hook.

## Consequences

Handler time goes up compared with auto-denial; the ablation measures it. Valid claims denied drop to what handlers miss.
