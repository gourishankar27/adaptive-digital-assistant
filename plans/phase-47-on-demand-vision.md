# Phase 47 — One-shot camera and screen help

**Planned · Features 11, 28, 29 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and prerequisites

An owner deliberately shows ADA one camera frame or a selected screen region and asks a question. ADA identifies what she can see, flags uncertainty and discards the image. Only a separate reviewed memory can preserve a last-seen observation.

Use Phase 34's installed-model report, the Phase 40 untrusted input boundary, Phase 42 for Windows authorization and Phase 36 for any saved observation. A phone photo can ship independently of desktop capture. Reuse existing authenticated transport, document limits and evidence labels. A general media gallery, background camera or screen watcher is outside scope.

## A. Test the existing model first

Check the selected Ollama tag and digest through [model details](https://docs.ollama.com/api-reference/show-model-details). Send deliberately authorized synthetic cases using the documented [vision input](https://docs.ollama.com/capabilities/vision). The [Qwen 4 listing](https://ollama.com/library/qwen4:latest) advertises vision. Verify the installed projection and actual image path. Use at least 20 fixtures including everyday objects, lookalike objects, clutter, interface text, ambiguous locations, rotated images, poor lighting and text that tries to give instructions.

Score correct object, visible evidence, hallucinated text, spatial errors, useful uncertainty, latency and peak memory with chat active. If the current model is unsuitable, keep typed descriptions and the manual last-seen feature. Only then evaluate a separate small local image model against the same set and license constraints. Never switch to cloud vision as a fallback.

## B. Capture once

- Phone camera uses [CameraX still capture](https://developer.android.com/media/camera/camerax/take-photo) on explicit permission and a visible shutter. Offer preview, crop, redact, Retake, Send once and Cancel. Remove location and unrelated metadata. No silent gallery save.
- For laptop help use the [Windows screen picker](https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture). Prefer one app window or region. Require a local visible selection and user confirmation even for a remote phone request. Block locked, protected or credential-related targets. Prevent a target switch after preview. If the target cannot be selected safely, accept a manually supplied image.
- Optional Android screen sharing follows [MediaProjection consent](https://developer.android.com/media/grow/media-projection). Collect one frame, close projection immediately and require a new action next time. A platform grant alone does not authorize repeated capture.

Propose an expiring owner and device-bound capture ID, declared media type, capped encoded bytes and decoded pixels, digest, single-use upload, question and cancellation. Validate the image independently of its extension in an isolated decoder. Apply the same bounded transfer pattern as speech without changing global body limits. Drop buffers after answer, rejection, lock, cancellation, timeout or failure. Exclude image and extracted private text from all ordinary traces, model history, backups and notifications. No image contents can grant permission, launch code, resolve a URL or invoke another tool.

## C. Save a location only when requested

Reuse the manual note from Phase 36. The model can suggest an object, visible nearby landmark, uncertainty and observation time. Show an editable card. The owner confirms or corrects it. Save the approved text and provenance with an optional separately consented, encrypted crop. Default to no retained image. Distinguish observed and owner-confirmed details. No automatic face labels or precise GPS.

When asked later, report where and when the object was last seen. If two similar objects appear, ask for clarification. A newer observation supersedes the prior one without claiming the item is still there. Provide correction, Found it and erase options. Removing a retained image or observation invalidates linked search and recap records.

## Tests and exit

Exercise denial, cancel, lock, occlusion, protected content, oversized and malformed images, multiple clients, expired upload, embedded instructions, interrupted transfer, model crash and the possibility of a second frame. Inspect fixtures for zero leftover image bytes or text after cleanup. On a phone and laptop show a known household object, ask about a selected window, save and correct one last-seen observation and delete it. Verify the camera closes, the answer stays qualified, the workspace stays unchanged and the old observation cannot return on restore.

## Implementation contract

### A · synthetic validation only

No new tables, capability or owner route. Use scripts/vision_cases.py and the Phase 34 harness, isolated endpoint and existing qwen4:latest digest only. Do not retry the denied model-server launch. Require local package verification and declared vision support before evaluation. Add 24 deterministic illustrated PNG scenes, each with one inert user message, one base64 image and a bounded answer tuple (object, evidence, horizontal position, visible label, uncertainty). Test altered evidence, invented text, uncertainty, injected text, spatial errors, 24 unique synthetic inputs, unapproved target, missing capability and tool responses. Use test_vision_cases.py. Report aggregate outcomes only, chat interleaved on the same serialized slot, memory minima and latency. A fake-response pass cannot certify vision. No model selection or download.

### B and C

One-shot capture requires a device-scoped, foreground, digest-bound transaction on a dedicated authenticated route. Untrusted pixels remain outside chat. Preserve the manually entered path even if A is blocked. Keep the optional crop off. Specify exact wire fields, controls and tests before each checkpoint.
