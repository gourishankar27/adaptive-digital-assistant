# Phase 50 — Separate desk robot demonstrator

**Planned · Features 30 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Purpose and prerequisites

Build a separate hardware demonstrator that can orient toward a consenting speaker and show subtle, chosen reactions. Keep everyday ADA usable with the robot unplugged. Start after the software interface and release boundary stabilize. No desktop or phone feature may require this project. No hardware selection, purchase, wiring or motor activation is authorized by this plan.

The stable input is an authenticated, limited client contract with a short-lived desired orientation, simple expression, freshness deadline and Stop. Start with a virtual device. Leave controllers, motors, sensors, dimensions, power and model selection open until there is an actual mechanical brief, manufacturer documentation and a risk review. [General robotics hazard guidance](https://www.osha.gov/robotics) is background, not a certification of this device.

## A. Simulate the experience

Use a desktop simulation with synthetic speaker direction and expression signals. Map presence to a small set of behaviors such as neutral, attentive, acknowledging and resting. Demonstrate orientation to a selected direction, a pause on interruption and a return to a safe idle state. Evaluate jitter, overshoot, distraction and how often the device moves without a useful reason. Provide a visible disabled state and an accessible manual Stop.

The laptop sends only a bounded typed state, session identity, monotonic sequence and expiry. The robot cannot query private history, receive prompts, launch actions, choose its own permissions or speak independently. If acoustic direction is later needed, use an explicitly enabled local direction estimate with an indicator and hardware mute. No saved room audio, face recognition, camera tracking or unattended surveillance. If speaker direction is ambiguous, stay still.

## B. Prove the safety boundary before movement

Create a hardware-specific hazard log covering pinch and entanglement, impact, instability, surface temperature, cable routing, power loss, unexpected restart and access by bystanders. Require an independent physical disable, guarded motion, conservative mechanical bounds, reliable stationary mounting, supervised use and a local controller capable of refusing unsafe requests. Establish numerical motion, power and thermal limits from the actual component specifications and measured load before energizing hardware.

Use one constrained axis first. Test with simulated outputs and no movement before supervised bench trials. Stale commands, invalid ranges, sequence rollback, conflicting speakers, a local stop, loss of network, lost heartbeat, sensor fault or controller restart must enter a verified safe state. Reconnection never replays old motion or silently re-arms. No model text directly controls an actuator. A software pause is insufficient as the only protective measure.

## C. Add optional expression

Only after movement is proven, allow a limited, user-approved expression state. Prefer an explicit tone or neutral reaction. A noisy mood estimate defaults to neutral. Never indicate private content or display a health assessment. Home, Work, Public, focus, guests and quiet-hour rules still apply. A motion cue must never reveal a personal notification or bypass the common delivery decision.

## Verification and exit

Record simulated and supervised test traces for latency, settling time, command age, stop behavior, repeated packets, accidental reactions, disconnect and manual override. Show three independent demonstrations with fictional data, first virtual orientation, then a safe bench movement, then an optional reaction. Stop the trial on an uncommanded motion or unsafe reset. Keep the simulator as a valid deliverable if physical safety cannot be demonstrated. Document the hardware bill, vendor sources, constraints and remaining risks in the separate project before any public demonstration.

## Implementation contract for this run

CODEX-RUN permits only a separate simulator. Replace the physical bench trial with an injected fault and Stop rehearsal on a virtual axis. Do not represent the result as hardware evidence. There is no production client, route, capability, database table, migration, microphone, camera, actuator adapter, saved state or external transport. No server, owner account or real sensor input enters this project. The versioned contract below is local to apps/desk-simulator.

- A. One Tk desktop process and one synthetic operator. Only local Arm issues a fresh in-memory capability. Frame v1 has exactly session (object identity), seq (positive, consecutive, at most 2147483647), issued_ms, expires_ms (nonnegative monotonic integer milliseconds, validity at most 2200 ms and age below 250 ms), yaw (integer virtual degrees from −35 through 35), cue (neutral initially, optional acknowledge or rest in C) and version (1). No payload text. Single event loop. Stop or ambiguity holds the last rendered angle and discards the session. Disabled on launch. Verify disabled, foreign and stale input, malformed frame, duplicate sequence, direction, jitter deadband, settling, interruption and keyboard Stop. Error states disabled, invalid, session, sequence, stale, clock, busy, expired, ambiguous and stopped. Only local controls can Arm or Stop.
- B. An independent simulated heartbeat with the same capability must arrive less than 300 ms after the last heartbeat or Arm. Check the previous deadline before accepting any heartbeat, packet or redraw. Local link loss, sensor fault and restart also latch the simulation off. No reconnect may resume movement. Use reasons heartbeat, disconnect, sensor and restart. Inject faults, delayed or repeated packets, recoveries and a new session. Record deterministic age, latency, travel, overshoot, idle, settling and Stop results on a 20 ms virtual clock. Maintain an unresolved hardware hazard register. No bill of materials or physical limits without hardware evidence.
- C. Synthetic local context only, absent input denied. Fields mode (home, work, public or auto), delivery, private_space, focus, guests, quiet, call, shared, sensitive, expressions and noisy are typed switches except mode. The delivery switch stands in for an already permitted common delivery decision. Require confirmed private Home with no holds even for orientation. Changed context cancels movement and invalidates the session. The operator may separately enable a neutral, acknowledge or rest cue. Noise or no consent gives neutral. Reject unknown inputs. Use reason policy for denied delivery. No automatic mood sensing. Validate every hold, approval, revocation, neutral fallback and expiry.
- Put red and green regression cases in tests/test_desk_simulator.py, tests/test_desk_faults.py and tests/test_desk_expression.py respectively. Run a hidden Windows Tk exercise and deterministic replay separately. The executable contract lives in this project and its README. Production OpenAPI stays unchanged. Exit on three reproducible synthetic demonstrations with no uncommanded motion. Actual distraction, independent disable, hardware, safety certification and a public demonstration remain outside this run.
