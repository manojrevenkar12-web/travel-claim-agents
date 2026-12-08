# 1. Code decides, the model reads

Status: accepted

## Context

A claim needs reading (seven languages, scanned invoices, free-text medical reports) and deciding (arithmetic, an exchange rate on a given day, policy limits, a duplicate registry). A model alone does both, and the deciding is where it fails: in the dev study it got about a third of claims wrong, mostly amounts off by a remembered exchange rate or an arithmetic slip, and it paid duplicate and altered invoices.

## Decision

The model's output is a typed reading of one document (`InvoiceFields`, `MedicalFields`, …). Code parses every clean number and date itself in the document's locale and uses the model only where the digits are unreadable. Code checks line sums, dates against the trip, fingerprints against paid invoices, applies the published rate on the treatment date, the excess and the limit.

## Consequences

Adding a check is a code change with a test, not a prompt change. The ablation without these checks shows what they are worth. The model can be swapped (`TCA_MODEL`) without touching the decision logic.
