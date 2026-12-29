# A private rehearsal with invented data

This is a test tour for a developer. It exercises real server handlers in process, deterministic chat, an in-memory Google transport and test key protection. No model, device, access key, robot, external account or running service is needed. Distribution remains on [hold](RIGHTS.md).

## Run

Start with a clean, tracked checkout, the disposable Python environment and the clean shell in [Setup](SETUP.md). Stop before interactive owner enrollment. Use a new empty local temporary directory and a dedicated validation account. From the repository root, with the setup guide's interpreter variable, run

```powershell
& $python -m pytest -q -s --tb=no --disable-warnings tests/test_release_demo.py
if ($LASTEXITCODE -ne 0) { throw 'Demo incomplete' }
```

Only accept two passing tests and the ten named PASS lines. A standalone run of just the tour has one passing test. A zero-test result, a skip, an unexpected outbound attempt or a missing cleanup line fails acceptance. Do not use optimized Python. Do not substitute a database URL or point the tests at an owner service. Never publish a raw test log.

## What to observe

| Scene | Observable result |
|---|---|
| Isolation | A remote provider setting is rejected. The tour ignores inherited ADA settings and blocks DNS and socket connection attempts. |
| Coaching | One fictional learner rejects a step. The next suggestion is a question. Another owner cannot read that goal's coaching. |
| Refusal | Choosing “not today” suppresses the next offer. |
| Evidence | A square lesson returns the exact uploaded sentence and its source hash. |
| Calendar | A fake calendar is read once. A replay is refused. Neither the query nor the result marker is in a SQLite dump. |
| Recovery | An injected timeout returns 502. The same request succeeds at attempt two. A further replay returns the completed result. |
| Privacy | Public mode blocks an unsolicited spoken opener. Disabling outreach keeps it off. |
| Deletion | A reviewed purge removes coaching while the original goal remains unchanged. |
| Restore | A second isolated database checks the encrypted archive. A stale ledger is rejected. The current ledger keeps the erased person out and retains an unrelated goal and journal file. |
| Cleanup | Temporary databases, the fake account store and archive leave the tour's directory with it. Pytest caches and the setup guide's environment have separate lifetimes. |

## Evidence and limits

On a Windows x64 development laptop with 32 GB of RAM, one run of the tour in a newly installed Python 3.12.10 environment took **8.76 seconds** as reported by pytest. All ten assertion groups passed. This is a single deterministic functional observation. There is no latency distribution, battery measurement, native restore result or inference quality estimate. The GPU is unnecessary.

The first rehearsal caught an event-loop socket on Windows. A subsequent rehearsal timed out waiting for a browser callback. The working tour permits only the standard library's Windows loopback socket pair for asyncio and replaces the browser exchange with a simulated token response. Its guard covers Python calls during the tour, not native process traffic or an operating system firewall. An independent reviewer should also run with egress blocked and inspect connection attempts. A killed run can leave a synthetic temporary folder. Inspect its exact scope privately before retiring it. Never run a broad temporary-directory cleanup.

See the [test entry point](../../tests/test_release_demo.py), [scenarios](../../tests/release_demo.py), [readiness checklist](REVIEW.md) and [model qualification record](MODELS.md). Independent installation, phone or emulator pairing, model switching and native database restore still require acceptance.
