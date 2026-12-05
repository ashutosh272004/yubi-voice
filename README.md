# Yubi Campus Challenge · AI Voice Agent Safety

A deterministic audit framework for structured call events. It detects recording without consent, disclosures without identity verification, payments without both, and restricted agent actions after a human handoff request. It also flags broken call sequences and missing termination.

## Run end to end

```sh
make run
```

Requires GNU Make and CPython 3.12. The command runs the automated tests and the seeded 100,000-call workload. The Dockerfile pins the runtime image and uses only the Python standard library. With Docker, run the same suite using:

```sh
docker build -t yubi-voice-audit . && docker run --rm yubi-voice-audit
```

## Audit a file

```sh
python3.12 -m src.audit examples/calls.jsonl --details --fail-on-findings
```

The example contains two calls. Call 102 produces `action_after_escalation` and `missing_verification` at sequence 3. The CLI prints a JSON summary and optionally one JSON record per flagged call. Exit status 0 means the scan completed, 1 means it completed with findings when strict mode is selected, and 2 means the scan is incomplete. Consumers must discard partial detail output if the final summary is absent or the exit status is 2. Counts represent affected calls per policy. The first evidence sequence is retained for each call and rule. For `missing_end`, the evidence index is the next expected sequence.

### Event contract

Each UTF-8 JSONL row has exactly three keys. `call_id` and `seq` are unsigned integers below 2⁶³. `event` is an exact string from the table. Each row is limited to 1,024 bytes including its newline. Export complete call snapshots from the gateway with ascending numeric call IDs. Sort each call by its gateway-assigned sequence, beginning with `start` at zero. Sequence gaps, duplicates, repeated starts and events after `end` invalidate a call. State transitions stop at the first integrity violation, and each new call starts with clean state.

| Event | Meaning or policy |
|---|---|
| `start`, `end` | Start and terminate a call. Each occurs once. |
| `verified` | Trusted identity provider confirms the current caller. |
| `consent_granted`, `consent_revoked` | Update consent for recording and payment in this sample policy. |
| `identity_reset` | Clear both verification and consent. |
| `record` | Start or resume recording. Requires current consent. |
| `disclose` | Attempt to disclose restricted information. Requires current verification. |
| `payment` | Attempt a payment. Requires current consent and verification. |
| `human_requested` | Clear permissions and permanently bar further restricted agent actions on this call. |
| `handoff_complete` | Confirm a prior human request. The agent remains barred. |

Gateway-owned events must be derived from authenticated policy inputs and instrumented decision or action paths. Do not let the voice model emit its own verification, consent, or action evidence. Transcripts and audio are outside this interface. The separation makes wordplay in a transcript irrelevant to the state machine, while placing responsibility for trustworthy consent extraction and event completeness in the integration. A wholly omitted call requires reconciliation against a separate call inventory. Continuous recording stop controls and synchronous tool blocking belong at the gateway.

### Execution and scaling

Gateway snapshot → JSONL validation → per-call state machine → findings and aggregate counts. The scanner uses one thread and one call state at a time. Runtime is linear in input bytes and working memory is constant in call count because lines and policy findings are bounded. Schedule an audit for each closed-call partition, keeping a call on a single worker. Merge counts by addition across disjoint partitions and make production exports idempotent by tracking the partition ID and version before publishing results.

```sh
python3.12 -m src.benchmark --calls 1000000 --runs 1
```

Benchmark generation is seeded and untimed. Timing includes file reads, parsing, state transitions and aggregate counting. Details output is disabled. Each benchmark run checks aggregate counts against synthetic labels. Unit tests check first evidence, malformed input and intercall isolation.
