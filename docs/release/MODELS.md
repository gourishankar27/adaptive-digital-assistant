# Local model decision record

**No local winner.** The [isolated tests](../../plans/VALIDATION-FOLLOWUP.md#ollama-and-resource-limits) ran after launch permission was granted. The two primary packages failed memory checks. Both smaller diagnostics missed the Calendar thresholds. Keep the demo on the deterministic provider. The separately selected [ASU adapter](../ASU.md) uses remote compute and its own validation.

## Operator worksheet

This is a proposed manual operator check, with no model-management UI or new API. Fill in a private copy before switching. Do not store addresses, credentials, owner prompts or raw responses in the worksheet.

| Check | Evidence to record | Rejection condition |
|---|---|---|
| Identity | [Local tag list](https://docs.ollama.com/api/tags), full manifest SHA-256, verified layers, quantization, runtime version and source rights | Tag points elsewhere, digest changed, model missing, remote or unknown disposition |
| Capabilities | Local model details, tested chat, structured output, tool selection and image response per [vision procedure](../VISION.md) | Unproven feature remains disabled. If the client cannot reliably hide its control, withhold that build |
| Context and residency | [Running model information](https://docs.ollama.com/api/ps), context, CPU spill, initial load, peak RAM and VRAM, actual release after idle, cancellation | Shared host paging, less than 4 GiB RAM headroom or less than 2 GiB display headroom |
| Qualification | [Same fixtures, blind quality floor and workload](../LOCAL-COMPARISON.md) for each package. Record failures and tails across cold starts, steady chat, speech contention and a one-hour soak | Any privacy or action failure, insufficient sample, missing counters, failed quality gate or timeout |
| Choice | Tested hardware and build, p50 and p95, completed counts, decision date, prior validated digest and rollback operator | No approved predecessor or winner means defer the change |

The shared target has 16 GiB VRAM and 32 GiB RAM. No emulator during a model measurement. Verify disabled remote inference and denied egress separately. Inspect [Ollama runtime behavior](https://docs.ollama.com/faq) and the [chat endpoint](https://docs.ollama.com/api/chat). Check [model details](https://docs.ollama.com/api-reference/show-model-details) against the installed version's local capability response in an authorized fixture and verify behavior.

## Controlled change

The operator alone can configure the server. The example starts with ADA_PROVIDER set to ollama outside test setups, ADA_OLLAMA_MODEL set to qwen3.8:27b, ADA_CONTEXT_TOKENS at 8192, ADA_OUTPUT_TOKENS at 512, ADA_MAX_PARALLEL at 1 and ADA_OLLAMA_KEEP_ALIVE at 5m. The default tag was absent here. Keep an exact local host allowlist and one Uvicorn worker. ADA_OLLAMA_RELEASE_ON_SHUTDOWN is optional and off. Structured requests need at least 8192 context tokens. A shorter configured chat window does not guarantee lower residency on all adapters.

1. Stop new work and preserve request IDs, prompt snapshots, provider identity and completed replay. Confirm the previous model and build can still be restored. Verify a separate local candidate and exact digest on identical fixtures.
2. Keep model-dependent switches off. In an isolated evaluation configuration only, change the tag to the exact qualified local package. Check the configured name with doctor, then check real output and capability gates. Doctor alone checks inventory. It does not certify digest or quality.
3. Require an explicit operator choice before changing the active instance. A missing provider must fail visibly. Never silently pull or switch providers. The host accepts `fake`, `ollama` and `asu`. Choosing ASU sends the usual prompt context to that service. A local tag check alone cannot enforce runtime network isolation.
4. If quality regresses, stop the candidate, restore the previous configuration and verified model bytes and repeat the checks. Do not generate new answers for completed request IDs. Preserve earlier prompt versions. Handle interrupted requests through existing recovery.

The ASU credential belongs to the server environment. There is no client key store, live provider switch, automatic benchmark dispatch or publication.
