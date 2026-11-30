const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

function event() {
  return {addListener(fn) { this.fn=fn; }, hasListener(fn) { return this.fn===fn; }};
}
async function run() {
  const sent=[],paused=[];
  let active,accept=true;
  const preferences={capture:true,pauseAfterHandoff:false,domains:"blocked.example",extensions:"zip",size:1,snoozeUntil:0};
  const chrome={
    storage:{local:{get:async defaults=>({...defaults,...preferences})}},
    permissions:{onAdded:event()},
    downloads:{
      onCreated:event(),onChanged:event(),
      search:async()=>[active],pause:async id=>paused.push(id),
    },
    contextMenus:{onClicked:event()},
    runtime:{onInstalled:event(),sendNativeMessage:async (host,msg)=>{
      sent.push(msg.links[0]);
      return {accepted:accept};
    }},
  };
  vm.runInNewContext(readFileSync("browser/background.js","utf8"),{chrome,URL,Date});
  active={id:1,state:"in_progress",url:"https://page.example/landing",finalUrl:"",filename:"file.zip",totalBytes:0};
  await chrome.downloads.onCreated.fn(active);
  assert.equal(sent.length,0);
  active={...active,finalUrl:"https://files.example/file.zip",totalBytes:2*1024**2};
  await chrome.downloads.onChanged.fn({id:1,finalUrl:{current:active.finalUrl}});
  await chrome.downloads.onChanged.fn({id:1,filename:{current:"file.zip"}});
  assert.deepEqual(sent,[active.finalUrl]);
  assert.deepEqual(paused,[]);
  preferences.pauseAfterHandoff=true;
  active={...active,id:2};
  accept=false;
  await chrome.downloads.onCreated.fn(active);
  assert.deepEqual(paused,[]);
  accept=true;
  await chrome.downloads.onCreated.fn(active);
  assert.deepEqual(paused,[2]);
  active={...active,id:3,url:"https://blocked.example",finalUrl:"https://files.example/blocked.zip"};
  await chrome.downloads.onCreated.fn(active);
  assert.equal(sent.length,3);
  console.log("Redirect, capture filters, durable acknowledgment and browser retention passed.");
}
run().catch(err=>{console.error(err);process.exitCode=1;});
