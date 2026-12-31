import Quickshell
import Quickshell.Io
import QtQuick

// Original side/deck/TV bezel art, one host; Kitty remains a real independent
// native window beneath the transparent glass aperture.  No terminal emulator,
// native protocol, global input intercept or compositor-specific behavior.
ShellRoot {
    FloatingWindow {
        id: host
        title: "Post-Apollo CRT Pilot " + Quickshell.env("PA_CRT_PILOT_TOKEN")
        visible: true
        implicitWidth: 1390
        implicitHeight: 830
        color: "transparent"

        property int borderThickness: 30
        property int sideWidth: 210
        property int deckHeight: 220
        readonly property real frameWidth: Math.max(0, width - sideWidth)
        readonly property real frameHeight: Math.max(0, height - deckHeight)
        readonly property real apertureWidth: Math.max(0, frameWidth - 2 * borderThickness)
        readonly property real apertureHeight: Math.max(0, frameHeight - 2 * borderThickness)

        IpcHandler {
            target: "crtPreviewGeometry"
            function aperture(token: string): string {
                if (token !== Quickshell.env("PA_CRT_PILOT_TOKEN")) return "";
                return JSON.stringify({width: host.width, height: host.height,
                    x: host.borderThickness, y: host.borderThickness,
                    apertureWidth: host.apertureWidth, apertureHeight: host.apertureHeight,
                    deckWidth: deck.width, deckHeight: deck.height,
                    controlScale: deck.controlScale, controlsClear: deck.fittedControlsClear});
            }
        }

        // Bezel is decorative as in the original four passive windows. Only
        // the existing two physical panels receive pointer input. The glass
        // and bezel stay click-through; the full lower plastic is the deck.
        mask: Region {
            item: side
            Region { item: deck; intersection: Intersection.Combine }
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

        SidePanel {
            id: side
            x: host.frameWidth; y: 0
            width: host.sideWidth; height: host.frameHeight
        }
        ReceiverDeck {
            id: deck
            x: 0; y: host.frameHeight
            // The lower receiver is a single full-width chassis, including
            // the base beneath the right-hand control column. Its existing
            // hardware stays at the same capped physical controlScale.
            width: host.width; height: host.deckHeight
            fittedFullWidthLayout: true
        }
    }
}
