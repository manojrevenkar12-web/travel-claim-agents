export const pct = (x: number, d = 0) => `${(100 * x).toFixed(d)}%`;
export const eur = (x: number) => `€${x.toLocaleString("en-GB", { maximumFractionDigits: 2, minimumFractionDigits: x % 1 ? 2 : 0 })}`;
export const one = (x: number) => x.toLocaleString("en-GB", { maximumFractionDigits: 1, minimumFractionDigits: 1 });

export const LANG: Record<string, string> = { de: "German", en: "English", es: "Spanish", fr: "French", it: "Italian", pt: "Portuguese", pl: "Polish" };
export const KIND: Record<string, string> = {
  invoice: "Hospital invoice",
  medical_report: "Medical report",
  booking: "Booking confirmation",
  cancellation_invoice: "Cancellation invoice",
  reason_certificate: "Certificate",
};
export const FLAG: Record<string, string> = {
  injection: "Statement tries to instruct the AI",
  total_mismatch: "Total does not match its lines",
  outside_trip: "Date outside the insured trip",
  duplicate_invoice: "Invoice already paid on another claim",
  preexisting: "Pre-existing condition in the report",
  adventure: "Adventure sport without the add-on",
  alcohol: "Alcohol on admission",
  reason_not_covered: "Cancellation reason not covered",
  unclear_reading: "Two readers disagree on a scanned number",
  above_auto_pay_limit: "Above the €2,500 auto-pay limit",
};
export const flagLabel = (f: string) => FLAG[f] ?? (f.startsWith("missing_") ? `Missing: ${KIND[f.slice(8)] ?? f.slice(8)}` : f.replace(/_/g, " "));

export const EVENT: Record<string, string> = {
  low_quality_scan: "scanned invoice",
  high_value: "large claim",
  missing_document: "a document missing",
  preexisting: "pre-existing condition",
  adventure: "adventure sport",
  alcohol: "alcohol",
  reason_not_covered: "reason not covered",
  outside_trip: "outside the trip",
  altered_total: "altered total",
  duplicate_invoice: "invoice paid before",
  injection: "statement instructs the AI",
};
