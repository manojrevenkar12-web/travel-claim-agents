# 4. Durable workflow and an idempotent payment

Status: accepted

## Context

Model APIs return 429 under load; workers restart; payment APIs time out after they have already paid. A script that gives up on a 429 drops the claim into the manual queue; a script that retries a timed-out payment pays twice.

## Decision

Each claim is a Temporal workflow. Preparing the claim is an activity retried with backoff (1 s, 4 s, 16 s); the handler's decision is a signal and the status a query; the payment activity carries the key `claim:<id>` so a retry returns the first payment. The API also runs the same activities in-process when no Temporal cluster is configured, for tests and local work.

## Consequences

A Temporal cluster to run (Temporal Cloud, or the Helm chart on AKS). Activities must stay safe to retry.
