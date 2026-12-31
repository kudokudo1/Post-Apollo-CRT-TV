# Opt-in daily CRT terminal

The existing disposable preview keeps its private HOME, Zellij socket and
cleanup semantics. The new daily launcher uses the ordinary Kitty settings,
user HOME, XDG configuration/data, chosen shell and starting working directory.
The QML chassis remains a narrowly scoped independent surface. No Sway config,
Kitty/Zellij settings, user session, default key binding or launcher installation
is changed by adding this source.

From the reviewed source checkout in a Sway/SwayPX session with an output at
least 1410 × 850:

```
./bin/post-apollo-crt-terminal
```

A new unique `post-apollo-crt-<16 hex characters>` ordinary Zellij session is
created. Its name is printed. Closing either GUI window detaches the terminal
client; it does not kill any Zellij session. The normal launcher `kitty zellij`
remains independent as a fallback. To return to the exact named daily session:

```
./bin/post-apollo-crt-terminal --reattach post-apollo-crt-SESSION
```

The session name must be the exact name printed by the daily launcher. Reattach
never creates a new replacement when that session is absent. Your normal
Zellij session configuration continues to own reinstatement/serialization.
During first construction or failed initial geometry admission, a newly started
session may survive without the CRT GUI; the printed session name can be used
to recover it. No daily session is ever implicitly killed by the CRT supervisor.

## Scope and remaining work

- Real configured shell and normal Kitty/Zellij settings, no isolated setup wizard
  unless the underlying normal Zellij configuration itself has not been initialized.
- Exact one-time 1120 × 550 native aperture, 1390 × 830 chassis, separate dedicated
  workspace prevents resizing unrelated windows. Native close restores the prior
  workspace only if it is still selected.
- The two surfaces are **not yet a compositor-native movable/resizable pair**.
  Do not drag or resize them independently. General-purpose Stage Director/SwayPX
  native pairing admission remains separate; the current native pair command is
  Social-specific and must not be reused as though it admitted these actors.
- Private preview control RPCs are **not authority for a daily session**. Daily
  chassis controls are explicitly unavailable pending verified daily client and
  exact session custody. Normal keyboard input and Zellij controls remain usable.
- No global shortcut changes, no automatic reconfiguration of shell, no installer,
  no replacement of the user-selected default terminal and no migration of existing
  named sessions. Explicit operator approval and live validation are required before
  making this the normal Sway terminal.

## Native qualification

The private test uses stock headless Sway, actual Kitty and actual Zellij, a synthetic
ordinary user configuration, a configured shell marker and a separate unrelated
window. It proves exact paired initial aperture, configured cwd, actual shell,
GUI close preserving the named ordinary session, explicit same-session reattach
without restarting that shell, unchanged unrelated window and workspace restoration.
No production terminal contents, real user cwd/config, live surface or existing
Zellij session are inspected or altered. SwayPX-specific native grouping remains
unqualified here.
