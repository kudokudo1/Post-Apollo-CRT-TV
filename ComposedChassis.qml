import Quickshell
import Quickshell.Io
import QtQuick

// Original side/deck/TV bezel art, one host; Kitty remains a real independent
// native window beneath the transparent glass aperture.  No terminal emulator,
// native protocol, global input intercept or compositor-specific behavior.
ShellRoot {
    FloatingWindow {
        id: host
        title: (Quickshell.env("PA_CRT_DAILY") === "1" ? "Post Apollo CRT " : "Post-Apollo CRT Pilot ") + Quickshell.env("PA_CRT_PILOT_TOKEN")
        // The supervisor owns an exact aperture for this session. Declare
        // native constraints before showing the window, so a Wayland
        // compositor can initially map this fixed-size chassis as floating
        // instead of configuring it to the tiled workspace first. A late
        // tiled configure can otherwise fight subsequent floating resizes.
        // Unsupervised art/resize fixtures retain their normal flexible face.
        readonly property bool supervisorTiled: Quickshell.env("PA_CRT_NATIVE_TILE") === "1"
        readonly property bool supervisorFixedAperture:
            Quickshell.env("PA_CRT_FIXED_APERTURE") === "1"
        visible: !supervisorFixedAperture
        readonly property real fitScale: supervisorTiled ? Math.max(.01, Math.min(1, Math.floor(Math.min(width * 100 / 1390, height * 100 / 830)) / 100)) : Math.max(0.55, Math.min(1,
            (Number(Quickshell.env("PA_CRT_FIT_PERCENT")) || 100) / 100))
        implicitWidth: supervisorTiled ? 1390 : Math.round(1390 * fitScale)
        implicitHeight: supervisorTiled ? 830 : Math.round(830 * fitScale)
        Component.onCompleted: {
            if (supervisorFixedAperture) {
                minimumSize = Qt.size(implicitWidth, implicitHeight);
                maximumSize = minimumSize;
                visible = true;
            }
        }
        color: "transparent"

        property int borderThickness: Math.round(30 * fitScale)
        property int sideWidth: Math.round(210 * fitScale)
        property int deckHeight: Math.round(220 * fitScale)
        readonly property real frameWidth: Math.max(0, width - sideWidth)
        readonly property real frameHeight: Math.max(0, height - deckHeight)
        readonly property real apertureWidth: Math.max(0, frameWidth - 2 * borderThickness)
        readonly property real apertureHeight: Math.max(0, frameHeight - 2 * borderThickness)

        CrtPreviewControls {
            id: previewControls
            shown: host.visible
        }

        IpcHandler {
            target: "crtPreviewGeometry"
            function activate(token: string): bool {
                if (token !== previewControls.token || Quickshell.env("PA_CRT_DAILY") === "1" && Quickshell.env("PA_CRT_DAILY_NATIVE_BINDING") !== "1") return false;
                previewControls.admitted=true;
                return true;
            }
            function controlState(token: string): string {
                return token === previewControls.token ? JSON.stringify(previewControls.state) : "";
            }
            function controlStatus(token: string): string {
                if(token!==previewControls.token)return "";
                return JSON.stringify({commandBusy:previewControls.commandBusy,ready:previewControls.ready});
            }
            function aperture(token: string): string {
                if (token !== Quickshell.env("PA_CRT_PILOT_TOKEN")) return "";
                return JSON.stringify({width: host.width, height: host.height,
                    x: host.borderThickness, y: host.borderThickness,
                    apertureWidth: host.apertureWidth, apertureHeight: host.apertureHeight,
                    deckWidth: host.width, deckHeight: host.deckHeight,
                    controlScale: deck.controlScale * host.fitScale, controlsClear: deck.fittedControlsClear,
                    tabDialX: side.x + side.tabDialCenter().x * host.fitScale, tabDialY: side.y + side.tabDialCenter().y * host.fitScale,
                    deckControls: deck.controlCenters().map(p=>({action:p.action,x:p.x*host.fitScale,y:deck.y+p.y*host.fitScale}))});
            }
        }

        // Bezel is decorative as in the original four passive windows. Only
        // the existing two physical panels receive pointer input. The glass
        // and bezel stay click-through; the full lower plastic is the deck.
        mask: Region {
            item: sideInput
            Region { item: deckInput; intersection: Intersection.Combine }
        }

        TvBezel {
            x: 0; y: 0; width: host.frameWidth; height: host.borderThickness
            edge: "top"
        }
        TvBezel {
            x: 0; y: host.borderThickness
            width: host.borderThickness; height: host.apertureHeight
            edge: "left"
        }
        TvBezel {
            x: host.borderThickness + host.apertureWidth
            y: host.borderThickness
            width: host.borderThickness; height: host.apertureHeight
            edge: "right"
        }
        TvBezel {
            x: 0; y: host.borderThickness + host.apertureHeight
            width: host.frameWidth; height: host.borderThickness
            edge: "bottom"
        }

        // Physical input bounds are expressed in window coordinates, not the
        // unscaled logical control dimensions. The screen remains click-through.
        Item { id: sideInput; x: host.frameWidth; y: 0; width: host.sideWidth; height: host.frameHeight }
        Item { id: deckInput; x: 0; y: host.frameHeight; width: host.width; height: host.deckHeight }

        SidePanel {
            id: side
            x: host.frameWidth; y: 0
            width: host.sideWidth / host.fitScale; height: host.frameHeight / host.fitScale
            scale: host.fitScale; transformOrigin: Item.TopLeft
            livePreview: true
            controlState: previewControls.state
            requestBusy: previewControls.commandBusy
            onTabRequested: tabId => previewControls.select(tabId)
        }
        ReceiverDeck {
            id: deck
            x: 0; y: host.frameHeight
            // The lower receiver is a single full-width chassis, including
            // the base beneath the right-hand control column. Its existing
            // hardware stays at the same capped physical controlScale.
            width: host.width / host.fitScale; height: host.deckHeight / host.fitScale
            scale: host.fitScale; transformOrigin: Item.TopLeft
            fittedFullWidthLayout: true
            livePreview: true
            dailyControlUnavailable: Quickshell.env("PA_CRT_DAILY") === "1" && !previewControls.admitted
            dailyTerminal: Quickshell.env("PA_CRT_DAILY") === "1"
            dailyControls: dailyTerminal && previewControls.ready
            commandResult: previewControls.lastCommandReason
            requestBusy: previewControls.commandBusy
            onControlRequested: action => previewControls.operate(action)
            onRenameRequested: (id,name) => previewControls.rename(id,name)
            onDetachRequested: previewControls.detach()
            controlState: previewControls.state
        }
    }
}
