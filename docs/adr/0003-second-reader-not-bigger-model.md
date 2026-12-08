# 3. A second reader for unclear scans, and the larger model only for judgement reads

Status: accepted

## Context

Transcribing an invoice is easy for a small model on clean text and error-prone on scans. Reading a medical report for an exclusion is judgement. Using the large model for everything costs about two and a half times as much and still trusts its own misreads.

## Decision

The small model transcribes invoices, bookings and cancellation invoices; the larger one reads medical reports and cancellation reasons (`read_routing`). When a scanned number cannot be parsed by code, the larger model reads the same document again. If both readers agree the value is used; if they disagree a person reads it, and no fraud flag is raised on a number nobody is sure of.

## Consequences

Fewer innocent customers are flagged for an altered invoice than with one reader of either size. The eval gate runs per language, because a routing or model change can help on average and hurt one language.
