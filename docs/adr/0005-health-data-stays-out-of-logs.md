# 5. Health data stays out of logs and traces

Status: accepted

## Context

Medical reports are special-category data under GDPR Article 9. Logs and traces are copied to more systems and kept longer than claim records, and are read by more people.

## Decision

Log lines go through `tools.redact`, which removes the insured person's name and health terms in every supported language. Span attributes carry claim ids, document kinds, flags and counts only. A hook blocks new log calls that mention the insured, a diagnosis or the statement without redaction. Model calls in production go to an Azure OpenAI deployment in an EU region with no data retained for training.

## Consequences

Debugging a claim means opening the claim record, with its access control and audit, not reading logs. Adding a language means adding its health terms (see the add-a-language skill).
