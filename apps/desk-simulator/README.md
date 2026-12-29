# ADA desk simulator

An offline desktop study of one virtual swivel. It runs separately from ADA with invented controls. It never opens a service, reads a conversation, talks to a device or records a room. The main application works independently. No robot hardware, external control interface or new package is needed.

## Virtual orientation

With Python 3.12 and standard Tk installed, from the repository root run

```powershell
python apps/desk-simulator/desk_panel.py
```

1. Check **Disabled** and neutral eyes on startup. Select the fictional **Home · permitted** scenario. Choose **Arm**, then **Right**. The simulated head turns toward +30° and settles. Wait for the idle hold. Arm again before a fresh move.
2. Try the opposite direction. Press **Stop** or Escape halfway. It should hold the last displayed angle immediately. It must never swing back automatically.
3. Arm again and choose **Two speakers**. Ambiguity also locks the head in place. Minimize the window to cancel. Use Tab and Space for buttons. The text readout mirrors state, fault and yaw. The emergency control remains available regardless of state.

The virtual angle uses one rigid axis and a quintic position curve with zero endpoint velocity and acceleration. The drawing projects a curved face onto an ellipsoid. A two-degree deadband suppresses tiny adjustments. An active move cannot be retargeted. Inactivity after a command holds the last angle and drops authorization at expiry. Movement never follows mere presence.

## Local contract v1

The [axis](desk_axis.py) consumes a frozen Frame in one event loop. There is no serializer. Arm creates a new in-memory capability, unavailable to a previous session. This capability guards against simulation mix-ups only. It offers no authentication against code running inside this process and cannot be deployed as device authentication.

| Field | Validation |
|---|---|
| version | Exactly integer 1 |
| session | Object identity issued locally for this arm cycle |
| seq | Exactly the next integer from 1 through 2147483647 |
| issued_ms and expires_ms | Nonnegative integer monotonic times below 2⁶³, issued since Arm, currently valid, less than 250 ms old, duration at most 2200 ms |
| yaw | Integer from −35 through +35 virtual degrees |
| cue | neutral, acknowledge or rest. No free text. Neutral at startup |

A command that is malformed, stale, from a different session, repeated or received while moving discards the session. Local Stop works without a packet. Command expiry, ambiguity or a backward clock never starts another move. See the [contract and failure codes](../../plans/phase-50-desk-robot.md#implementation-contract-for-this-run) and [orientation tests](../../tests/test_desk_simulator.py). Values describe animation only. They must never be used as motor limits.

## Fault demonstration

Arm and turn, then inject **Disconnect** or **Sensor fault**. A latched interlock blocks Arm. **Recover** models the operator clearing all injected faults, with no motion. A subsequent Arm creates new authorization. **Restart** drops the session without clearing faults. **Drop pulse** suppresses a separate synthetic timer. Its 100 ms updates stop and the previous authorization fails at an age of 300 ms. A late heartbeat cannot renew itself. After any gap, the next redraw validates the deadline before changing the pose.

Run the [fault tests](../../tests/test_desk_faults.py), optional hidden Tk exercise and deterministic trials from the root.

```powershell
python -m pytest -q tests/test_desk_simulator.py tests/test_desk_faults.py tests/test_desk_expression.py
python apps/desk-simulator/check_panel.py
python apps/desk-simulator/desk_trials.py
```

### Measured synthetic trace

The samples use 20 ms virtual steps. The 30° target was issued at zero and accepted at 40 ms. Observations were 0° at 40 ms, 0.008° at 60, 2.871° at 200, 17.543° at 400, 29.179° at 600 and 30° at 700. The first changed frame followed acceptance by 20 ms. Settling took 660 ms. Overshoot and idle drift were both zero. Five changes within ±2° produced zero extra starts. Expiry left the simulator disabled.

| Independent injected case | Virtual time | Last angle | Additional travel through recovery and replay | Re-armed |
|---|---|---|---|---|
| Manual Stop | 200 ms | 3.868° | 0° | No |
| Duplicate frame | 200 ms | 3.868° | 0° | No |
| Conflicting speakers | 200 ms | 3.868° | 0° | No |
| Disconnect | 200 ms | 3.868° | 0° | No |
| Sensor fault | 200 ms | 3.868° | 0° | No |
| Restart | 200 ms | 3.868° | 0° | No |
| Lost heartbeat | 300 ms | 10.803° | 0° | No |

These are deterministic event-loop observations. A stalled application cannot redraw while stalled. No wall-clock reaction guarantee, independent watchdog, actuator or physical protection exists. The [open hazard log](HAZARDS.md) replaces the unapproved physical bench trial for this exercise.

## Expression demonstration

1. Start with **No decision**. Arm is disabled. Choose **Home · permitted**. This fixture represents an already approved, non-sensitive delivery in a private space.
2. Select **Allow expression** and choose **acknowledge**. Arm, then choose **Center** on the centered head. The eye arches acknowledge the choice without turning. Try **rest** with another Arm. The readout names the cue.
3. Change to **Guests** while a cue is visible. The cue clears and the session ends. **Work**, **Public**, an unresolved mode, Focus, Quiet hours, Call, a shared space, a sensitive item or a denied delivery also hold all motion.
4. Try **Home · noisy** with the same approval. Only neutral eyes are available. Disable expressions to keep them neutral. A fresh session is always required after any scenario or consent change.

The local Context models a fictional prior delivery decision. Mode must resolve to home and both delivery and private_space must be true. Each hold must be a typed false value. A separate expressions flag and a clear signal are required for non-neutral cues. There is no connection to the production delivery service, sensor, notification or stored settings. Turning on a fixture cannot change ADA permissions.

The [third trial](desk_trials.py) returned acknowledge for an explicit selection, neutral with noise and neutral after a switch to Work. Unauthorized starts were zero. The same display signal cannot reveal a message, person or health result. The [expression tests](../../tests/test_desk_expression.py) also exercise malformed or absent fields, revocation during a turn, loss of session, stationary cues and expiry. The hidden UI exercise verifies the drawing and bindings. A person still has to judge distraction and keyboard usability in a visible window.
