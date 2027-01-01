# CRT composition private pilot

The September CRT TV's `SidePanel`, `ReceiverDeck` and four `TvBezel` pieces
now mount in one candidate `ComposedChassis.qml` native window. The art itself
is unchanged. A transparent screen aperture belongs to an actual independent
Kitty XDG window; the only QML input region is the existing deck and side panel.
The four bezels remain click-through. The lower receiver spans the full
chassis width beneath the side panel, with its existing controls and plastic. The panel
readouts/controls are the original visual prototypes, not live Zellij state.

## Evidence and limits

Private nested Sway 1:1 logical geometry and genuine Kitty with a clean
synthetic Zellij session were observed at three controlled placements/sizes:
1110x830, 1240x870 and returned 1110x830. The 30px bezel, 210px side rail and
220px deck produce the exact terminal aperture in each case. Settled pixels
were inspected. A real virtual pointer click through the glass after focusing
the chassis reached Kitty and returned native focus to the terminal.

The original receiver is cramped at a 900px frame; the preferred initial
chassis width is 1390px (1180px framed region). The default width is a design
choice, not a separate native witness. No claims of actual keyboard delivery,
session persistence/reattach, working controls or synchronous live drag:
the additional virtual keyboard experiment did not produce the synthetic
typing witness (GLFW reported an unknown keymap format). The installed staged
SwayPX 7fc593c0 renderer could not initialize in the private DRM-free fixture;
the successful native test used stock Sway with software rendering only.
Pretty Kitty shaders were deliberately not enabled in this test.

## Next

Use a scoped composed-window admission/generalization of the existing
SwayPX Social native pairing mechanism (currently exact Social/Vesktop
only), rather than the old 8ms TV geometry loop. Prove native move/resize
transaction, exact actor/client identity, focus/input/popup, output bounds,
close/reattach and no idle follower. No new renderer is proposed. Keep the
current launcher intact during this prototype; there is no new production
launch or default terminal switch. The fixture is private only: no network,
host audio, user shell history, live Wayland socket, or broad process kill.

## Optional local preview (not installed)

From this candidate checkout, in an existing Sway/SwayPX Wayland terminal:

```sh
python3 bin/crt-composed-preview.py
```

Requires Kitty, Quickshell, Zellij and a usable output at least 1410 × 850.
The launcher creates a **new uniquely named workspace** (so the current
tiled windows do not resize), a new native Kitty process, one Quickshell
chassis, and a unique private Zellij session. It does not use the old
`main` session, normal terminal config or existing shell history. The
preview uses a separate temporary HOME, XDG config/data/cache and Zellij
socket directory; the first-run Zellij wizard is normal. The preview HOME
is retained, not silently removed, on exit. Do not store important work
in it. It has no Metapollo shader integration yet.

Switch back to the original workspace normally at any time. Close either
preview window, press Ctrl+C in the launching terminal, or copy the exact
`python3 ... --close TOKEN` line printed by the launcher. The close endpoint
is unique to that preview. Cleanup terminates only its own child handles
and the newly named private Zellij session, then returns focus to the
original workspace only if the preview is still selected. It leaves the
old default shortcut, ordinary Kitty/Zellij session, and compositor config
unchanged. No auto-attachment or repeated geometry follower.

Do not drag or resize the independent windows during this trial: only the
initial alignment is implemented; same-frame native group movement is
the next Stage Director task. This is a test preview, not a daily-terminal
replacement. The original controls remain visual prototypes.

Private stock-Sway integration test confirmed actual native initial
composition at preferred 1390×830, the unrelated original terminal
retained its settled rectangle, the new Zellij/Kitty gained focus, explicit
token-scoped close removed both preview windows, and the old workspace
was restored. No live SwayPX acceptance, actual keyboard delivery or CRT
shader qualification was performed.

### Initial fit hardening

The first local preview used a single pending outer `rect` and mapped Kitty
before floating the chassis. A visible oversized Kitty can otherwise disagree
with that optimistic rectangle. The hardened preview floats and verifies the
chassis first, asks its exact PID for the live QML aperture dimensions, seeds
Kitty's preferred size, and uses separate exact floating/resize/move commands.
The compositor's outer and inner-content receipts must both agree with the
measured aperture. Kitty's local resize watcher independently confirms its
native OS window size, and both receipts must remain stable after focus before
the preview declares success. The receipt watcher stops after startup; there
is no ongoing geometry follower. Scope remains the uniquely owned disposable
workspace and exact subprocess handles. This is not atomic pair drag/resize
or proof of arbitrary user SwayPX scene behavior.

The 220px lower receiver now extends continuously beneath the side control
column to the same far-right chassis edge. Its original buttons, dial, panel
material and full-size control scale remain unchanged; the matching full-width
receiver layout distributes the four original button docks across its actual
space without occluded keys. The legacy standalone deck does not opt in. The
screen aperture and 210px side column remain unchanged.

### Live Zellij readout and TAB control

The opt-in disposable preview now exposes its own exact Zellij 0.45 session
through the existing token-scoped supervisor socket. It reads bounded structured
tab state from the real CLI, projects only numeric IDs, ordinal/count and
verified fullscreen/sync/floating flags, and never exports tab names, commands,
working directories or terminal content. The unique private native session
socket's identity is pinned; a replaced socket or malformed/ambiguous state
is unavailable. Requests are single-flight; a tab selection requires both
its current stable ID and the expected previous active ID, then exact native
readback. There is no automatic command retry.

The receiver's Session (one owned slot), Tab and selectable Pane count now
reflect actual state. Input MODE remains unavailable rather than pretending
to read an unsupported CLI field. The physical TAB dial uses six visible
detents for the active page, click selects an actual visible tab and wheel
steps through the available inventory. Unavailable/blank detents and a lone
tab do nothing. Deliberate valid selection can return focus only to this
preview's exact Kitty window. The session dial and other hardware controls
remain decorative, with the unavailable positions marked honestly.

The readout uses bounded single-flight refresh while the composed preview is
active, not a compositor geometry follower. Native private stock-Sway
regression passes actual pointer click and wheel, stale/blank/disabled refusal,
exact Zellij/QML readback, keyboard focus receipt, preserved 1120×550 aperture,
full-width lower chassis, unrelated window geometry, scoped close and workspace
restoration. The live user SwayPX scene is not changed or automatically tested.
The normal Zellij namespace and daily terminal are not attached by this preview.

### Pretty Kitty shader

The disposable preview uses the same optional, process-local Pretty Kitty
pipeline selection as the daily opt-in CRT. See
[Pretty Kitty optics](CRT-DAILY-TERMINAL.md#pretty-kitty-optics-same-kitty-surface)
for capability checks, original source lookup, exact binary selection, and
fallback. The historical geometry witnesses above were unshaded; the new
official native offline compiler witness does not yet qualify displayed GPU
pixels in a composed SwayPX session.
