import QtQuick
import Quickshell
import Quickshell.Io

// Presentation/transport only. The existing preview supervisor owns the
// one exact Zellij namespace and all admission/revalidation.
Scope {
    id: owner
    readonly property string token: Quickshell.env("PA_CRT_PILOT_TOKEN")
    readonly property string script: Quickshell.env("PA_CRT_PREVIEW_SCRIPT")
    property bool admitted: false
    property bool shown: false
    readonly property bool active: admitted && shown && !!token && !!script
    property var state: blank("UNAVAILABLE")
    readonly property bool busy: probe.running
    readonly property bool ready: active && state.available === true
    function blank(reason) {
        return {kind:"crt-zellij-state",version:1,available:false,reason:reason,
            session:0,tabs:[],active:null,panes:0,fullscreen:false,sync:false,floating:false};
    }
    function valid(value) {
        if (!value || value.kind !== "crt-zellij-state" || value.version !== 1
            || typeof value.available !== "boolean") return blank("UNAVAILABLE");
        const reasons=["READY","UNAVAILABLE","STALE","REFUSED","OUTCOME UNKNOWN"];
        if (reasons.indexOf(value.reason)<0) return blank("UNAVAILABLE");
        if (!value.available) return blank(value.reason);
        if (value.session !== 1 || !Array.isArray(value.tabs) || value.tabs.length<1
            || value.tabs.length>128 || !Number.isInteger(value.active)
            || !Number.isInteger(value.panes) || value.panes<0
            || typeof value.fullscreen!=="boolean" || typeof value.sync!=="boolean"
            || typeof value.floating!=="boolean") return blank("UNAVAILABLE");
        const tabs=[];
        for(let i=0;i<value.tabs.length;++i) {
            const t=value.tabs[i];
            if(!t || !Number.isInteger(t.id) || t.id<0 || t.number!==i+1
                || tabs.some(p=>p.id===t.id)) return blank("UNAVAILABLE");
            tabs.push({id:t.id,number:t.number});
        }
        if(!tabs.some(t=>t.id===value.active)) return blank("UNAVAILABLE");
        return {kind:"crt-zellij-state",version:1,available:true,reason:value.reason,
            session:1,tabs:tabs,active:value.active,panes:value.panes,
            fullscreen:value.fullscreen,sync:value.sync,floating:value.floating};
    }
    function refresh() {
        if(!active || busy)return;
        probe.exec(["/usr/bin/python3","-B",script,"--state",token]);
    }
    function select(id) {
        if(!ready || busy || !state.tabs.some(t=>t.id===id) || id===state.active)return;
        probe.exec(["/usr/bin/python3","-B",script,"--select-tab",token,String(id),String(state.active)]);
    }
    onActiveChanged: {
        if(active) Qt.callLater(refresh);
        else {
            if(probe.running) probe.running=false;
            state=blank("UNAVAILABLE");
        }
    }
    Timer {
        interval:1800
        repeat:true
        running:owner.active
        onTriggered:owner.refresh()
    }
    Process {
        id:probe
        stdout:StdioCollector {id:readback}
        onExited: {
            if(!owner.active)return;
            try {owner.state=owner.valid(JSON.parse(readback.text));}
            catch (_) {owner.state=owner.blank("UNAVAILABLE");}
        }
    }
}
