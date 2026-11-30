const api = globalThis.browser || chrome;
const el = id => document.getElementById(id);
const defaults = {capture:false, pauseAfterHandoff:false, domains:"", extensions:"", size:0, snoozeUntil:0};
async function load() {
  const prefs = await api.storage.local.get(defaults);
  for (const key of ["domains","extensions","size"]) el(key).value=prefs[key];
  el("capture").checked=prefs.capture;
  el("pauseAfterHandoff").checked=prefs.pauseAfterHandoff;
  if (prefs.snoozeUntil>Date.now()) el("status").textContent="Integration paused until "+new Date(prefs.snoozeUntil).toLocaleTimeString();
}
el("save").onclick=async () => {
  const capture=el("capture").checked;
  if(capture && !await api.permissions.request({permissions:["downloads"]})) {
    el("status").textContent="Browser permission is required to intercept downloads.";
    return;
  }
  const size=Number(el("size").value);
  if(!Number.isFinite(size)||size<0||size>1000000) return;
  await api.storage.local.set({capture,pauseAfterHandoff:el("pauseAfterHandoff").checked,domains:el("domains").value,extensions:el("extensions").value,size,snoozeUntil:0});
  if(!capture && await api.permissions.contains({permissions:["downloads"]})) await api.permissions.remove({permissions:["downloads"]});
  el("status").textContent="Settings saved.";
};
el("snooze").onclick=async () => { await api.storage.local.set({snoozeUntil:Date.now()+3600000}); await load(); };
load();
