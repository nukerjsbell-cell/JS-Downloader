const api = globalThis.browser || chrome;
const host = "org.jsdownloader.bridge";
const prefs = () => api.storage.local.get({capture:false,pauseAfterHandoff:false,domains:"",extensions:"",size:0,snoozeUntil:0});
const submitted = new Set();
const inFlight = new Set();
const words = s => s.toLowerCase().split(/[\s,]+/).filter(Boolean);
function allowed(link,p) {
  try {
    const u=new URL(link);
    return Date.now()>=p.snoozeUntil && ["http:","https:","magnet:"].includes(u.protocol)
      && !words(p.domains).some(d=>u.hostname===d || u.hostname.endsWith("."+d));
  } catch { return false; }
}
async function captureDownload(item) {
  const p=await prefs();
  // Chromium provides finalUrl after redirects. Firefox versions that omit
  // the property use their download item's URL.
  const link=Object.hasOwn(item,"finalUrl") ? item.finalUrl : item.url;
  if(!p.capture || item.state!=="in_progress" || !allowed(link,p) || !allowed(item.url,p) || !/^https?:/.test(link)) return;
  if(p.size>0 && (item.totalBytes||0)<p.size*1024*1024) return;
  const endings=words(p.extensions).map(e=>e.replace(/^\./,""));
  const name=(item.filename || new URL(link).pathname).toLowerCase();
  if(endings.length && !endings.some(e=>name.endsWith("."+e))) return;
  if (submitted.has(item.id) || inFlight.has(item.id)) return;
  inFlight.add(item.id);
  try {
    const reply=await api.runtime.sendNativeMessage(host,{links:[link]});
    if(reply?.accepted) {
      submitted.add(item.id);
      if(submitted.size>1024) submitted.delete(submitted.values().next().value);
      if(p.pauseAfterHandoff) await api.downloads.pause(item.id);
    }
  } catch { /* Leave the browser transfer available to the user. */ }
  finally { inFlight.delete(item.id); }
}
async function captureChanged(delta) {
  if (!delta.finalUrl && !delta.totalBytes && !delta.filename) return;
  if (submitted.has(delta.id) || inFlight.has(delta.id)) return;
  try {
    const [item] = await api.downloads.search({id:delta.id});
    if (item) await captureDownload(item);
  } catch { /* Permission may have been removed. */ }
}
function bindCapture() {
  const event=api.downloads?.onCreated;
  if(event && !event.hasListener(captureDownload)) event.addListener(captureDownload);
  const changed=api.downloads?.onChanged;
  if(changed && !changed.hasListener(captureChanged)) changed.addListener(captureChanged);
}
bindCapture();
api.permissions.onAdded.addListener(bindCapture);
api.runtime.onInstalled.addListener(() => {
  api.contextMenus.create({id:"send",title:"Review in JS Downloader",contexts:["link","page","audio","video","selection"]});
});
api.contextMenus.onClicked.addListener(async (info, tab) => {
  const found = info.selectionText ? info.selectionText.match(/(?:https?:\/\/|magnet:\?)[^\s<>"']+/gi) || [] :
    [info.linkUrl || info.srcUrl || info.pageUrl];
  const p=await prefs();
  const links = Array.from(new Set(found)).filter(link=>allowed(link,p)).slice(0,128);
  if (!links.length) return;
  try {
    const reply = await api.runtime.sendNativeMessage(host,{links});
    if (!reply || !reply.accepted) throw new Error();
    await (api.action || api.browserAction).setBadgeText({text:"✓",tabId:tab.id});
    await (api.action || api.browserAction).setTitle({title:"Links are ready in JS Downloader’s Link Grabber",tabId:tab.id});
  } catch {
    await (api.action || api.browserAction).setBadgeText({text:"!",tabId:tab.id});
    await (api.action || api.browserAction).setTitle({title:"Connect the native host in JS Downloader’s Browser Integration page",tabId:tab.id});
  }
});
