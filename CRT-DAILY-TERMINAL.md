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
- Private preview control RPCs are **not authority for a daily session**. A freshly
  created or explicitly reattached daily session now admits one exact owner
  socket, one numeric client, and an exclusive native peer held by the actual
  Zellij process under owned Kitty. Ambiguous, retired or replaced endpoints
  refuse. Keyboard input and scoped detach remain usable.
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

## Pretty Kitty optics (same Kitty surface)

The CRT launcher now requests the original
[Post-Apollo-Pretty-Kitty](https://github.com/kudokudo1/Post-Apollo-Pretty-Kitty)
`shaders/metapollo-crt.pipeline` and its adjacent Slang passes for this
particular Kitty process. It does not duplicate their code or assets, modify
the ordinary configuration, install a runtime, or start a second visual
overlay. The source owner retains its license and shader tuning. Daily CRT
continues to read the normal Kitty config and run the exact requested Zellij
session; the disposable preview continues to use its own HOME and socket.

The default source lookup uses `KITTY_CONFIG_DIRECTORY`, then
`XDG_CONFIG_HOME/kitty`, then `~/.config/kitty`. An existing separate Pretty
Kitty checkout may be specified with `--pretty-kitty-root /absolute/path`.
Kitty's actual custom-shader option and Slang compiler are capability-checked
before UI startup. The normal PATH executable is preferred if capable; the
official portable installation at `~/.local/kitty.app/bin/kitty` may be used
if it is already installed and capable. An exact existing binary can be
selected with `--kitty-binary /absolute/path/to/kitty`. Nothing is installed
or upgraded by the CRT launcher.

An explicit non-GUI check uses the selected Kitty's own pipeline parser and
Slang compiler with an isolated temporary cache:

```sh
./bin/post-apollo-crt-terminal --check-pretty-kitty
```

A successful check proves compilation, not GPU display. To insist on the
shader before opening the CRT (including an offline compiler preflight):

```sh
./bin/post-apollo-crt-terminal --require-pretty-kitty
```

If normal launch cannot find the original complete pipeline, a compatible
Kitty (upstream custom shaders start at 0.49), or its Slang compiler, it reports
the limitation and retains the original terminal behavior. Pass
`--no-pretty-kitty` to prevent the launcher from forcing the Pretty Kitty
override, preserving the underlying normal configuration. There is no automatic
relaunch or daily session replacement if a later GPU initialization fails;
the existing exact-session reattach remains the recovery route. The same
options and `--check-pretty-kitty` work with
`python3 bin/crt-composed-preview.py` for the isolated preview.

Validation: original Pretty Kitty pipeline at repository checkpoint
`2b7da0140b2b68889619b01d06f8740967abbde5` (pipeline blob
`0504b753e3dfece24072fd6de1be263cc3580533`) parsed and compiled through the
actual official Kitty 0.51.1 runtime. The host's currently observed Kitty
0.47.1 and 0.48.2 do not expose the option; upgrading or providing a compatible
runtime is a separate operator decision. Full GPU pixel qualification was
blocked by the private cloud display's socket restrictions. No live user
terminal, shader settings or session data were touched.


## Daily launch on the current workspace

The normal opt-in daily launcher stays on the workspace the operator actually
focused. Only the disposable preview creates a temporary workspace. Inherited
activation/startup tokens are removed from the supervised child environments;
they must not retarget a newly admitted CRT. The exact PID, workspace, container
and aperture checks are still mandatory.

The real Kitty PTY can briefly report a compositor-wide tiled size before the
floating aperture becomes stable. Launching Zellij in that transient size
permanently mislays static shell startup artwork. The daily terminal therefore
waits for the supervisor's token-bound aperture admission receipt before
executing the real Zellij command. It does not change the user's shell, config,
or session; explicit reattach remains exact. The prior private two-output native
witness measured 150×36 cells at startup shrinking to 112×22. After the gate,
both first and settled sizes matched: secondary 112×22, primary 124×25, for
fresh launch and reattach. The original Pretty Kitty shader was unchanged;
actual synthetic full-width numbered grid pixels remained visible.


## Native physical daily controls

The actual TAB dial, NEW, FULL (multiple panes), FLOAT, SYNC, RENAME, FRAME,
PIN, CLOSE, EJECT and POWER controls use the supervisor's exact-session route.
The CLOSE button first arms the exact non-last tab, then a second deliberate
click confirms; direct unarmed close refuses, as does a stale ID. RENAME enters
text in the existing deck and checks exact tab name equality without returning
other names. FRAME checks actual pane content geometry. Current Zellij does not
expose a pinned flag through the structured CLI, so PIN dispatches only to the
exact focused floating pane and reports acknowledgement, not a fabricated
observed pin state. EJECT and POWER detach the owned CRT and preserve session
contents. Commands are single-flight; one deliberate click during a periodic
readback may be queued against the same expected active tab, never replayed.

Session selection, both unlabeled rockers, directional sliders, OPTION and
MODE remain unavailable pending explicit semantics/authority. No arbitrary
key injection or cross-session commands are used.

Private verification with actual SwayPX, Kitty 0.51.1 and Zellij 0.45.0:
`PA_CRT_PRIVATE=HEADLESS_ONLY python3 tests/daily_controls_native.py --sway /absolute/sway --kitty /absolute/kitty --zellij /absolute/zellij --pretty-root /absolute/pretty-kitty --render-device /dev/dri/renderD128 --artifacts /absolute/new/private-directory`.
Use a network-isolated execution environment and no live display/IPC variables.
The native witness verifies physical pointer controls, physical keyboard rename,
actual Zellij exact IDs, frame geometry and acknowledgement, and scoped detach.


### Exact native client custody on reattach

Both fresh daily launch and explicit reattach must now prove that the pinned
session socket has one established AF_UNIX peer and that its peer inode is held
by the actual selected Zellij executable, a direct child of this supervisor's
owned Kitty. PID birth and socket identity are pinned; no command, cwd, tab
names or terminal content are inspected through /proc. The read-only `ss`
query is restricted to the exact owner socket. Before each native provider call,
the peer is checked; structured Zellij client inventory must also contain one
numeric client. If a second client attaches, mutation controls refuse. When
that other client leaves, only the same already pinned client may recover.
A different PID, birth or peer inode is not silently adopted. This does not
admit arbitrary named sessions or authorize switching to another session.

Private real two-output SwayPX native tests: fresh and retained exact reattach
both pass actual pointer/keyboard NEW, RENAME, FRAME, FULL, SYNC, FLOAT, PIN
acknowledgement, TAB, deliberate CLOSE, and EJECT. Separate actual extra-client
test proves mutations blocked, exact tab count unchanged, and only original
client recovers. Run the same private fixture with `--extra-client` for that
negative path. First-PTY gate is unchanged.


## Native auto-tiling

A compatible SwayPX compositor advertises the explicit `stage_director_crt
capability` command. The daily launcher admits its already mapped, exact
owned native chassis and Kitty into one compositor-native tiling container.
It does not move any other window or create a temporary workspace. The real
Kitty still owns the Pretty Kitty shader and Zellij; the actual GUI chassis
is resized proportionally to the compositor-assigned outer tile. The original
first-PTY gate remains mandatory until the exact host/group and guest content
rectangles, actual Kitty receipt and QML aperture agree. Subsequent normal
Sway tiling, monitor movement and resize belong to the compositor, not a
polling userspace geometry follower. The existing fixed floating launcher is
an explicit compatibility fallback only on an older compositor.

The owned daily tab controls continue to verify the exact Zellij peer. A
just-completed CLI action can temporarily leave a second short-lived socket
peer during disconnect. Only bounded readback is retried until the same
original client is exclusive again; mutation requests are never replayed.

Private actual SwayPX native test (use the companion native tile build,
original shader source and supported actual Kitty/Zellij/autotiling):

`PA_CRT_PRIVATE=HEADLESS_ONLY python3 tests/native_crt_tiling.py --sway /absolute/sway --kitty /absolute/kitty --zellij /absolute/zellij --autotiling /absolute/autotiling --pretty-root /absolute/pretty-kitty --render-device /dev/dri/renderD128 --artifacts /absolute/new/private-directory`

Use a network-isolated private environment with no live display/IPC
variables. Both outputs verify two distinct real CRT units and an ordinary
neighbor; first/final PTY agreement, actual compact pointer NEW/CLOSE, exact
guest-targeted group move to the other monitor, continued controls there,
and retained-session reattach. The native compositor change is separately
reviewable; no live install or compositor restart is implied.
