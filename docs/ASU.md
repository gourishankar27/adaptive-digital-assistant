# ASU Research Computing as ADA's primary model provider

Select `asu` once on the Windows host to run the usual ADA workflows against [ASU Research Computing](https://docs.rc.asu.edu/ai/api/). The setting applies to **every owner on that server**, including background generation when enabled. There is no second chat screen or additional permission prompt per question. A new checkout still defaults to Ollama.

## What travels

Android and the desktop client continue to talk to ADA. The Windows service builds each prompt after the usual owner, scope, time and source checks. It sends that prompt over HTTPS to `https://openai.rc.asu.edu/v1/chat/completions`. Depending on the operation, this can include conversation turns, voice transcripts, personal preferences, selected memories, document excerpts, tool results, Calendar details or a reviewed image and its question. A configured provider receives what the workflow uses. Selecting it does not upload a database, start a history export, turn on unrelated sources or bypass approval for actions.

The credential is a server-side bearer token. Keep it out of client settings, screenshots, prompts, command lines, tickets and Git. ADA keeps the usual conversation history, snapshots, request IDs and receipts on the host. The [ASU API guide](https://docs.rc.asu.edu/ai/api/) says the gateway retains request metadata for 180 days and excludes prompt and reply text. That statement describes the gateway. ADA cannot revoke a request after sending it. Check applicable account and source terms before sending third-party material.

## Configure the host

1. Use a separate development checkout and disposable database as described in [isolated setup](release/SETUP.md). For each host that should use ASU, store the key in `AI_MODEL_API_KEY` in the ignored server `.env` or server environment. The key alone never selects a provider.
2. Set the following values in the same server environment. Replace any existing entries. Environment variables set by a launcher or shell override the file, including the rehearsal's explicit `ADA_PROVIDER=fake`.

   ```dotenv
   ADA_PROVIDER=asu
   ADA_ASU_MODEL=qwen4-35b-a3b
   ADA_ASU_TOOL_MODEL=qwen38-27b
   ADA_ASU_VISION_MODEL=mistral-5-nano
   ADA_ASU_REASONING_EFFORT=high
   ADA_ASU_MAX_TOKENS=8192
   ADA_ONE_SHOT=true
   ```

3. Run the diagnostic below. The server reads its configuration at startup. Use the normal one-worker launch procedure for the isolated host. An existing service continues with its previous settings until restarted. Existing authenticated clients use the same ADA URL. For image support use clients that understand the [ASU frame protocol](VISION.md).
4. To return generation to self-hosting, set `ADA_PROVIDER=ollama`, check the local tag and capacity using the [local worksheet](release/MODELS.md), then start the host with that configuration. Set `ADA_ONE_SHOT=false` to hide the camera and file inspection controls. Completed request IDs still replay their saved answer.

## Model routing

| Workflow | Default ASU route | Behavior |
|---|---|---|
| Chat, reviewed voice, long voice and other ordinary generation | `qwen4-35b-a3b` | Complete or streamed answer with high reasoning. `ADA_ASU_MODEL=qwen38-27b` also works for text. |
| Agent and Calendar tool calls | `qwen38-27b` | ADA validates a single proposed call, applies its existing approvals, and pairs the result with that call. `ADA_ASU_TOOL_MODEL` can also select Qwen 4. |
| Structured memory proposals and consolidation | `qwen4-35b-a3b` | [Versioned extraction](MEMORY-PROPOSALS-AND-REVIEW.md#extraction-and-integrity) asks for stable attribute names. ADA checks the sources and proposal state. Optional idle reflection uses a separate readiness record and keeps its existing enablement requirements. |
| One reviewed image | `mistral-5-nano` | Native vision with high reasoning. `ADA_ONE_SHOT` defaults off in the template. No image describer, automatic capture or tool invocation. |

ASU advertised a 262,144-token context for all three IDs during validation. Normal retrieval and prompt budgets still control what goes into each request. `ADA_ASU_MAX_TOKENS` is the chat completion budget including reasoning, configurable from 512 to 32,768. Chat accepts `none`, `low`, `medium` and `high` for reasoning. The [chat protocol](https://docs.rc.asu.edu/ai/api/chat/) separates reasoning from the answer. ADA discards reasoning fields, requests gateway add-ons off and rejects unfinished responses. Tools and structured output use `none` with their own output budgets. Wake detection, speech recognition and playback use their existing device or laptop software. Optional pinned embedding search still needs its configured local embedding model.

Existing ASU profiles without a vision override use [Mistral 5 Nano](https://docs.mistral.ai/models/model-cards/mistral-5-nano) at the next backend start. The image budget is 4,096 tokens including reasoning. The existing 24-second request timeout and one-use frame ticket still apply. To restore the previous image route, set `ADA_ASU_VISION_MODEL=qwen38-27b` and restart the host. That route uses `none` and 384 tokens. Neither route automatically retries an image or changes chat and tool settings.

## Check without starting ADA

In PowerShell at the checkout root, with the existing virtual environment and provider settings available, run

```powershell
$env:PYTHONPATH = (Resolve-Path -LiteralPath 'src').Path
.\.venv\Scripts\python.exe -m scripts.check_asu
.\.venv\Scripts\python.exe -m scripts.check_asu --live
```

The first command after setting the path checks the authenticated model catalog only. The live check sends invented prompts for context, streaming, a calculator proposal and extraction. With one-shot enabled it adds a generated blue square. Neither check needs a running ADA instance, a GPU or a database. The admin provider probe checks availability, not answer quality.

Additional checks in an isolated test environment use the same Python executable.

| Command arguments | What it checks |
|---|---|
| `-m scripts.evaluate_calendar_tools` | 28 synthetic tool selections. No Google access. Run twice to check repeatability. |
| `-m scripts.evaluate_answer_quality --provider asu --output .pytest_cache/asu-quality.json` | Generated responses and retrieval boundaries for two prompt versions on a temporary SQLite database. |
| `-m scripts.evaluate_extraction --provider asu` | Compares proposed fields to eight synthetic source cases before any simulated reviewer edits. |
| `-m scripts.evaluate_extraction --provider asu --transfer --output .pytest_cache/asu-transfer.json` | Tests eight further sources including multi-person statements, ambiguous text and an embedded instruction. |
| `-m scripts.evaluate_episodes --provider asu` | Runs four background summary jobs against invented sources and checks the returned references. |
| `-m scripts.check_asu --vision-cases` | Sends 44 original test images using the selected native model. Prints exact scores, incomplete results, median and maximum times. Any miss, timeout or truncation fails the check. |
| `-m pytest -q tests/test_asu.py tests/test_asu_live.py -k live --tb=no` | Requires `ADA_ASU_PROBE=1` for this run. The 12 HTTP cases use disposable SQLite. The three real agent cases require `ADA_TEST_DATABASE_URL` pointing at a dedicated test PostgreSQL database. Clear the probe variable after testing. |

If initialization fails, check that the host reads the right file and the key is present. For a failed availability check verify network access, the configured model IDs and the account's access. For throttling or outages see [ASU limits and errors](https://docs.rc.asu.edu/ai/api/limits-and-errors/). A truncated chat generation can use a larger chat budget or less reasoning on a subsequent attempt. ADA does not silently retry a provider call, follow a redirect or switch providers. A canceled stream can already have transmitted input and displayed provisional words. Only a complete answer can become a successful replay.

See [measured results and limits](../plans/VALIDATION-FOLLOWUP.md#vision-and-memory-quality). Check consequential details against the original image or cited passage.
