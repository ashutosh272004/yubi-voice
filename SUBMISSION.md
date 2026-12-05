# Problem 4 – AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Ashutosh Sharma  
**Institution & Roll Identifier:** Vellore Institute of Technology | 23BRS1386  
**GitHub Repository Link:** https://github.com/ashutosh272004/yubi-voice  
**Target Commit Hash:** [Exact submitted SHA, obtained with `git rev-parse HEAD`]

## 1. Problem Definition

Audit 100,000 daily voice calls for policy violations using events from the gateway that mediates the agent’s actions. Identify the affected call and first evidence for each rule so an operator can investigate. The policy models consent, identity verification and human escalation.

## 2. Solution Approach with Use Case

1. Export closed calls from the gateway as ordered JSON Lines.
2. Validate the event envelopes and replay each call against the policy.
3. Review affected call counts and use the evidence sequence to look up an incident. For example, after a caller asks for a human, a later disclosure attempt triggers an escalation violation even when handoff has completed.
4. Use strict exit mode to fail an automated quality check when findings exist. An incomplete scan has a separate exit status.

Structured events make decisions reproducible and keep raw speech out of the audit process. This requires capture coverage at the gateway.

## 3. User Interface Design

Operators use a CLI with machine-readable JSON summary and optional detail rows. Each detail row contains a numeric call ID and the first evidence sequence per violated rule. The CLI can run unattended in a batch pipeline.

## 4. System Architecture & Technical Approach

A bounded UTF-8 decoder validates each event and streams one call into a deterministic finite-state machine. State stores current consent, verification, a sticky escalation flag, and lifecycle integrity. An action is checked against state immediately before its event. Recording requires consent, disclosure requires verification, and payment requires both. All three actions are prohibited after a human request. Each rule stores only its first sequence per call, and aggregates count affected calls.

A single-threaded worker preserves event order. Bounded event size and rule cardinality keep working memory constant in call count. Processing time is linear in input size. An upstream exporter groups and sorts calls before scanning.

## 5. Invariants, Concurrency & Edge Conditions

Permissions start cleared for every call. Identity reset clears both. Consent revocation takes effect on the next event. Human escalation remains sticky after handoff and later authorization. Sequence gaps, duplicate sequences, repeated starts, and events after termination flag integrity violations. Invalid JSON, repeated fields and descending call IDs produce an incomplete batch result. A missing terminal event is flagged at the next expected sequence.

Parallel workers can audit disjoint call partitions. Gateway instrumentation must supply trustworthy authorization and action events. A separate call inventory is needed to detect completely omitted calls.

## 6. Empirical Benchmarks & Performance Metrics

Measured on AMD EPYC 9V45, Linux x86-64, CPython 3.12.16, one audit worker. Seed 2026 generates about 95% clean calls with the remainder drawn from six violation scenarios. Timing includes temporary-file reads, JSON decoding, rule evaluation and aggregate counts. Generation and per-call detail output are excluded.

| Calls | Events | Audit time | Throughput |
|---:|---:|---:|---:|
| 100,000 | 590,059 | 1.540 / 1.572 / 1.608 s across 3 runs, sorted | 63,610 calls/s at median |
| 1,000,000 | 5,900,254 | 15.728 s in one run | 63,581 calls/s |

Aggregate counts matched synthetic labels, including 5,021 and 49,902 flagged calls respectively. These benchmarks measure the scanner on generated events. They do not measure production event capture or speech classification accuracy.

## 7. Trade-Off Analysis & Scalability Limits

Ordering upstream avoids keeping interleaved sessions in memory. The 10× batch took roughly 10× longer in the single-worker scanner. Each worker must parse and validate JSON serially. With detail output enabled, downstream write bandwidth can also limit throughput. Partition closed calls by stable ID, preserve sequence within each call, and publish results idempotently by partition version. Aggregate only disjoint completed partitions.

## 8. AI Assistance Audit Log

OpenAI ChatGPT/Codex assisted with design, implementation and testing. An AI-generated reset variant cleared verification alone, allowing stale recording consent to survive a change of caller identity. Running that variant against the regression test produced only a missing-verification finding on payment. Clearing both values restored both required findings, and the unmodified suite passed.
