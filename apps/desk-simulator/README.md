# ADA desk simulator

An offline desktop study of one virtual swivel. It runs separately from ADA with invented controls. It never opens a service, reads a conversation, talks to a device or records a room. The main application works independently. No robot hardware, external control interface or new package is needed.

## Virtual orientation

With Python 3.12 and standard Tk installed, from the repository root run

```powershell
python apps/desk-simulator/desk_panel.py
```

1. Check **Disabled** and neutral eyes on startup. Choose **Arm**, then **Right**. The simulated head turns toward +30° and settles. Wait for the idle hold. Arm again before a fresh move.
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
| cue | Neutral at startup. No text other than a recognized enum |

A command that is malformed, stale, from a different session, repeated or received while moving discards the session. Local Stop works without a packet. Command expiry, ambiguity or a backward clock never starts another move. See the [contract and failure codes](../../plans/phase-50-desk-robot.md#implementation-contract-for-this-run) and [orientation tests](../../tests/test_desk_simulator.py). Values describe animation only. They must never be used as motor limits.
