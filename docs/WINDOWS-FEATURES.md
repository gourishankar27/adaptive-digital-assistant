# Optional Windows features

The authenticated server is authoritative. With an empty `ADA_FEATURES` it returns 404
for these resources and clients keep the existing navigation. Set a comma-separated list
of supported names from `ada.feature_catalog` in an isolated deployment. The synthetic
journey accepts `--features all` and expands it locally. A deployment rejects `all`,
unknown keys, duplicates and empty entries. Discovery does not grant permission.

## Space permissions and pause

Open Mind with Ctrl+K. Pick a space. Each permission applies only to that space.
The two pause controls apply across spaces. They leave requested chat, owner reminders,
manual deletion and recovery available. A device may decline an unsupported interaction.
The server verifies the current permission before accepting a result.

* `GET /v1/me/features` accepts an optional `scope_id`. It returns protocol 1,
  account epoch, settings revision, a personal settings home, pause states and the
  supported catalogue with prerequisite keys, requested and effective values, device
  hints and reason codes. The complete catalogue fits in one page. Discovery does
  not create a space. Start a normal chat in a new personal space if none exists.
* `PUT /v1/me/features` changes one feature. Supply a new UUID `operation_id`,
  `expected_revision`, `epoch`, `home_id`, `feature`, a Boolean `enabled` and
  `scope_id` for a space choice. Omit the scope for `pause_choices` and
  `pause_background`. The receipt contains the operation ID and resulting revision.
  Repeating exactly returns that receipt. Read current state after a timeout or
  conflict. Never derive the next setting from an old receipt.
* 401 means sign in again. 404 includes disabled or foreign resources. 409 means
  recheck the home, request identity, epoch or revision. 422 means invalid input.
  503 means protected storage is unavailable. Never fall back to plain settings.
* Settings, grants and receipts are encrypted with the existing history key.
  Restored permissions are inactive until reviewed. Clearing a permission stops
  future use. Erasure is a separate reviewed action.

Run `python scripts/check_windows_fixture.py --features all --output ../ada-features-01`
with the locked Python and Windows development environments. The off-screen desktop
uses a separate loopback service and synthetic content. No capabilities are enabled
in an installed profile.
