/* v0.8.70: Office. Admin chats (teachers can be added), tasks with superadmin approval, the office documents library, the activity record,
   and the switch for pop-up notifications on this phone or computer (PUSH, also shown in the bell for everyone).
   Parts (sub-tabs): Chats · Tasks · Notes (admins) · Approvals (superadmin) · Files · Activity (admins) · Updates (admins, v0.8.78).
   Every file sent in a chat or on a task must be given a name; the server files it in Office -> Files with a number (DOC-2026-0001).
   An open chat checks for new messages every 5 seconds while it is on screen and redraws only the message list.
   Loaded after learning.js (tag, viewFile, download, apiForm, DO) and index.html (api, t, esc, $, render, tabs, flash, ui, fmtTime, mvToday). */
const OF = {tab: "chats", thread: null, sig: null, data: null, reply: null, older: null, timer: null, all: false,
            task: null, tv: null, ts: "active", tq: "", fq: "", ffrom: "", fto: "", fdel: false, people: null};
const OF_ACCEPT = ".pdf,.jpg,.jpeg,.png,.docx,.pptx,.xlsx,.mp3,.m4a,.mp4";
const ofTime = s => {
  if (!s) return "";
  const mv = new Date(Date.parse(s.replace(" ", "T") + "Z") + 5 * 3600e3).toISOString(), day = mv.slice(0, 10), hm = mv.slice(11, 16);
  return `<bdi dir="ltr">${day === mvToday() ? hm : day.slice(8, 10) + "/" + day.slice(5, 7) + " " + hm}</bdi>`;
};
const ofLinks = s => esc(s).replace(/https?:\/\/[^\s<]+/g, u => `<a href="${u}" target="_blank" rel="noopener noreferrer">${u}</a>`);
const ofSize = b => !b ? "" : b > 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB";
const ofStem = n => String(n || "").replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim();
const OF_ST = {open: ["Open", ""], in_progress: ["In progress", ""], submitted: ["Waiting for approval", "warn"], returned: ["Sent back", "warn"],
               approved: ["Approved", "ok"], done: ["Done", "ok"], cancelled: ["Cancelled", ""], rejected: ["Declined", ""]};
const ofStatus = s => tag(t(OF_ST[s] ? OF_ST[s][0] : s), OF_ST[s] ? OF_ST[s][1] : "");
const ofPrio = p => p === "urgent" ? tag(t("Urgent"), "warn") : p === "high" ? tag(t("High priority"), "warn") : p === "low" ? tag(t("Low priority")) : "";
const ofCss = document.createElement("style");
ofCss.textContent = `.oftask{display:block;width:100%;text-align:start;background:#fff;border:1px solid var(--line);border-radius:10px;padding:.7rem;margin:.4rem 0;cursor:pointer;font:inherit;color:inherit}
.oftask.od{border-inline-start:4px solid var(--coral)}.oftl{list-style:none;padding:0;margin:0}.oftl li{border-inline-start:3px solid var(--line);padding:.3rem .7rem;margin:.2rem 0}
.ofno{white-space:nowrap}.ofpush{display:flex;gap:.5rem;align-items:center;flex-wrap:wrap}
.wpush{display:flex;align-items:center;gap:.5rem;flex-wrap:wrap;background:#fff;border:1px solid var(--line);border-radius:12px;padding:.45rem .7rem;margin:0 0 .8rem;font-size:.88rem}
.wpush span{flex:1 1 14rem}
@media (max-width:880px){.ofintro{display:none}}
/* v0.8.79: on a phone the Office tabs wrap onto a second line instead of scrolling sideways, so none is hidden off the screen (the
   superadmin has eight: Chats, Tasks, Notes, Approvals, Files, Activity, Updates, Urgent alerts) */
@media (max-width:880px){.subtabs[data-tabs=of]{flex-wrap:wrap;overflow-x:visible;position:static;gap:.35rem}.subtabs[data-tabs=of] button{padding:.45rem .8rem;font-size:.92rem}}
/* v0.8.71: chats like WhatsApp and Messenger */
.wapp{--wbg:#e7eeec;--wmeta:#5f7177;display:grid;grid-template-columns:minmax(17rem,22rem) 1fr;height:max(520px,calc(100dvh - 15rem));border-radius:14px;overflow:hidden;background:#fff;border:1px solid var(--line);box-shadow:0 2px 10px rgba(7,59,69,.06)}
.wi{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.wic{display:inline-grid;place-items:center;width:42px;height:42px;border-radius:50%;border:0;background:none;color:var(--ink2);cursor:pointer;flex:none;padding:0}
.wic:hover{background:rgba(0,0,0,.06)}
.wav{flex:none;width:40px;height:40px;border-radius:50%;display:grid;place-items:center;color:#fff;font-weight:700;font-size:.9rem;letter-spacing:.02em}
.wav .wi{width:22px;height:22px}.wav.sm{width:34px;height:34px;font-size:.8rem}
.wside{display:flex;flex-direction:column;min-height:0;border-inline-end:1px solid var(--line);position:relative;background:#fff}
.wlhead{display:flex;gap:.5rem;align-items:center;padding:.6rem .7rem}
.wsearch{flex:1;margin:0}.wsearch input{width:100%;border-radius:20px;background:var(--mist);border:1px solid transparent;padding:.5rem .9rem;min-height:40px}
.wall{padding:0 .9rem .4rem;font-size:.85rem}
.wchats{list-style:none;margin:0;padding:0;overflow-y:auto;flex:1}.wnone{padding:1rem}
.wrowc{display:flex;align-items:center;gap:.75rem;width:100%;border:0;background:none;padding:.55rem .8rem;text-align:start;font:inherit;color:inherit;cursor:pointer;min-height:70px}
.wrowc:hover{background:#f4f8f8}.wrowc[aria-current=true]{background:var(--mist)}
.wrowc .wav{width:50px;height:50px;font-size:1rem}
.wmid{flex:1;min-width:0;display:flex;flex-direction:column;gap:.15rem}
.wtop,.wbot{display:flex;align-items:center;gap:.4rem;min-width:0}
.wtop b{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600}
.wtop time{font-size:.74rem;color:var(--wmeta);flex:none}.wrowc.un .wtop time{color:#138a43;font-weight:700}
.wprev{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--wmeta);font-size:.88rem}.wrowc.un .wprev{color:var(--ink);font-weight:600}
.wcnt{flex:none;background:#138a43;color:#fff;border-radius:12px;font-size:.74rem;font-weight:700;min-width:1.4rem;height:1.4rem;display:grid;place-items:center;padding:0 .35rem}
.wmuted{display:inline-flex;color:var(--wmeta)}.wmuted .wi{width:16px;height:16px}.whead .wmuted{color:#fff;opacity:.85}
.wfab{display:none;width:56px;height:56px;border-radius:16px;border:0;background:var(--lagoon);color:#fff;box-shadow:0 4px 14px rgba(7,59,69,.35);place-items:center;cursor:pointer}.wfab .wi{width:26px;height:26px}
.wchat{position:relative;display:flex;flex-direction:column;min-height:0;min-width:0;background:var(--wbg)}
.wchat.empty{align-items:center;justify-content:center}.wempty{text-align:center;color:var(--ink2);padding:2rem}.wi.big{width:64px;height:64px;opacity:.35}
.whead{display:flex;align-items:center;gap:.45rem;padding:.4rem .5rem;background:var(--lagoon);color:#fff;min-height:58px;flex:none}
.whead .wic{color:#fff}.whead .wic:hover{background:rgba(255,255,255,.14)}.wback{display:none}
.wtitle{flex:1;min-width:0;text-align:start;background:none;border:0;color:inherit;font:inherit;cursor:pointer;padding:.15rem .2rem;border-radius:8px}
.wtitle b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:1.02rem}
.wtitle small{display:block;opacity:.85;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:.78rem}
.wbanner{background:#fff8d6;text-align:center;font-size:.82rem;padding:.3rem;flex:none}
.wmsgs{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding:.5rem .7rem .9rem;-webkit-overflow-scrolling:touch}
.wolder{text-align:center;color:var(--ink2);font-size:.8rem;margin:.3rem 0}
.wlist{list-style:none;margin:0;padding:0;display:flex;flex-direction:column}
.wm{display:flex;margin-top:7px}.wm.cont{margin-top:2px}.wm.out{justify-content:flex-end}
.wb{position:relative;max-width:min(80%,36rem);min-width:4.5rem;padding:.35rem .55rem .3rem;border-radius:12px;background:#fff;box-shadow:0 1px .5px rgba(11,20,26,.13);overflow-wrap:anywhere;transition:transform .18s ease;-webkit-user-select:text;user-select:text}
.wb.sw{transition:none}
.wm.in .wb{border-start-start-radius:3px}.wm.in.cont .wb{border-start-start-radius:12px}
.wm.out .wb{background:#d4f2e4;border-start-end-radius:3px}.wm.out.cont .wb{border-start-end-radius:12px}
.wm.urg .wb{box-shadow:inset 0 0 0 2px #b3261e}
.wname{font-size:.8rem;font-weight:700;margin-bottom:.1rem;padding-inline-end:1.2rem}.wname small{font-weight:400;color:var(--wmeta)}
.wtx{white-space:pre-wrap;line-height:1.4;font-size:.96rem}.wtx.del{font-style:italic;color:var(--wmeta)}
.wtx a{color:#1f5fa8;word-break:break-all}
.wmeta{float:inline-end;margin:.4rem 0 -.15rem .7rem;font-size:.7rem;color:var(--wmeta);white-space:nowrap;line-height:1.3;position:relative;top:.15rem}
.wtk{margin-inline-start:.25rem;letter-spacing:-.18em;font-size:.78rem}.wtk.seen{color:#1b7fd0}
.wmore{position:absolute;top:2px;inset-inline-end:2px;width:26px;height:26px;border-radius:50%;border:0;background:inherit;color:var(--wmeta);opacity:0;cursor:pointer;display:grid;place-items:center;padding:0}
.wmore .wi{width:16px;height:16px}.wb:hover .wmore,.wmore:focus-visible{opacity:1}
@media (pointer:coarse){.wmore{pointer-events:none}.wmore:focus-visible{pointer-events:auto}}
.wq{display:block;width:100%;text-align:start;border:0;border-inline-start:4px solid var(--lagoon);background:rgba(11,79,92,.07);border-radius:6px;padding:.3rem .5rem;margin:.1rem 0 .3rem;font:inherit;font-size:.82rem;color:inherit;cursor:pointer}
.wq b{display:block;color:var(--lagoon);font-size:.78rem}.wq span{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;color:var(--ink2)}
.wurg{display:flex;align-items:center;gap:.25rem;color:#b3261e;font-weight:800;font-size:.72rem;letter-spacing:.05em}.wurg .wi{width:14px;height:14px}
.wsys{align-self:center;margin:.45rem 0;max-width:90%;text-align:center}
.wsys span{display:inline-block;background:#fdf6d8;color:#54656f;font-size:.78rem;padding:.25rem .7rem;border-radius:8px;box-shadow:0 1px .5px rgba(11,20,26,.1)}
.wday{align-self:center;margin:.7rem 0 .3rem;position:sticky;top:0;z-index:1}
.wday span{display:inline-block;background:#fff;color:#54656f;font-size:.76rem;font-weight:600;padding:.22rem .7rem;border-radius:8px;box-shadow:0 1px .5px rgba(11,20,26,.12)}
.wunread{align-self:stretch;text-align:center;margin:.6rem -.7rem;background:rgba(255,255,255,.65);padding:.2rem}
.wunread span{font-size:.78rem;color:var(--lagoon);font-weight:700}
.wm.hl .wb{animation:whl 1.6s}@keyframes whl{0%,45%{box-shadow:0 0 0 3px var(--sun)}100%{box-shadow:0 1px .5px rgba(11,20,26,.13)}}
.wdoc{display:flex;align-items:center;gap:.2rem;background:rgba(0,0,0,.045);border-radius:9px;padding:.25rem;margin:.15rem 0 .25rem;min-width:min(15rem,62vw)}
.oftl .wdoc{max-width:26rem;background:#fff;border:1px solid var(--line)}
.wdocmain{flex:1;display:flex;align-items:center;gap:.55rem;border:0;background:none;padding:.2rem;text-align:start;font:inherit;color:inherit;cursor:pointer;min-width:0;border-radius:7px}
.wext{flex:none;width:38px;height:46px;border-radius:6px;color:#fff;font-size:.66rem;font-weight:800;display:grid;place-items:center;letter-spacing:.03em}
.wdt{min-width:0;display:flex;flex-direction:column}.wdt b{font-size:.88rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.wdt small{color:var(--wmeta);font-size:.74rem}
.wdoc.gone{opacity:.7}
.wdown{position:absolute;inset-inline-end:14px;bottom:86px;width:42px;height:42px;border-radius:50%;border:0;background:#fff;box-shadow:0 2px 6px rgba(0,0,0,.22);color:var(--ink2);display:grid;place-items:center;cursor:pointer;z-index:3}
.wdown[hidden]{display:none}
#of_newcnt{position:absolute;top:-6px;inset-inline-end:-4px;background:#138a43;color:#fff;border-radius:10px;font-size:.7rem;padding:0 .35rem;font-weight:700;min-width:1.2rem}
.wcomp{position:relative;padding:.35rem .5rem .5rem;flex:none}
.wrow{display:flex;align-items:flex-end;gap:.4rem;margin:0}
.wfield{flex:1;display:flex;align-items:flex-end;background:#fff;border-radius:24px;padding:.15rem .25rem;box-shadow:0 1px .5px rgba(11,20,26,.13);min-width:0}
.wfield:focus-within{box-shadow:0 0 0 2px var(--lagoon)}
.wfield textarea{flex:1;border:0;outline:0;resize:none;background:none;font:inherit;font-size:1rem;line-height:1.35;padding:.62rem .3rem;margin:0;max-height:140px;min-height:0;height:auto;box-shadow:none;width:auto;min-width:0;border-radius:0}
.wfield textarea:focus{box-shadow:none;outline:0}
.wsend{flex:none;width:48px;height:48px;border-radius:50%;border:0;background:var(--lagoon);color:#fff;display:grid;place-items:center;cursor:pointer;opacity:.5;transition:opacity .15s,transform .1s}
.wsend.on{opacity:1}.wsend:active{transform:scale(.93)}.wsend.busy{opacity:.6;cursor:progress}.wsend .wi{width:22px;height:22px}
[dir=rtl] .wsend .wi,[dir=rtl] .wback .wi{transform:scaleX(-1)}
.wurgb[aria-pressed=true]{background:#b3261e;color:#fff}
.wrep{display:flex;align-items:center;gap:.3rem;background:#fff;border-radius:12px;border-inline-start:4px solid var(--lagoon);padding:.35rem .5rem;margin:0 0 .35rem;font-size:.85rem;box-shadow:0 1px .5px rgba(11,20,26,.13)}
.wrep div{flex:1;min-width:0}.wrep b{display:block;font-size:.78rem}.wrep span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--ink2)}
.watt{background:#fff;border-radius:12px;padding:.5rem .6rem;margin:0 0 .4rem;box-shadow:0 1px .5px rgba(11,20,26,.13)}
.wattf{display:flex;align-items:center;gap:.5rem}.wattf .wdt{flex:1}
.wattl{display:block;margin:.45rem 0 .15rem;font-size:.82rem;font-weight:600}.wattl input{width:100%;font-weight:400}
.wtoast{position:absolute;bottom:100%;inset-inline:.6rem;margin-bottom:.4rem;background:#5c1f19;color:#fff;padding:.5rem .75rem;border-radius:10px;font-size:.86rem;z-index:4;box-shadow:0 2px 8px rgba(0,0,0,.2)}
.wtoast.ok{background:#14402f}.wtoast[hidden]{display:none}
.wro{padding:.8rem;text-align:center;color:var(--ink2);background:#fff;font-size:.88rem;flex:none}
dialog.wsheet{border:0;padding:0;background:transparent;width:20rem;max-width:calc(100vw - 1.5rem);color:var(--ink)}
dialog.wsheet::backdrop{background:rgba(16,38,43,.45)}
.wsh{background:#fff;border-radius:14px;padding:.4rem;box-shadow:0 18px 50px rgba(7,59,69,.3)}
.wsht{margin:.4rem .7rem .4rem;font-size:.8rem;color:var(--ink2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wshb{display:block;width:100%;text-align:start;border:0;background:none;font:inherit;font-size:1rem;padding:.75rem .9rem;border-radius:10px;cursor:pointer;color:var(--ink);min-height:48px}
.wshb:hover,.wshb:focus-visible{background:var(--mist)}.wshb.dg{color:#b3261e}
.wshb.wcancel{color:var(--ink2);text-align:center;margin-top:.2rem;border-top:1px solid var(--line);border-radius:0 0 10px 10px}
.winfo{display:flex;gap:.6rem;align-items:center;padding:.35rem 0}
/* v0.8.76: notes */
.ofnotes{columns:16rem;column-gap:.8rem}
.ofn{break-inside:avoid;margin:0 0 .8rem;border-radius:12px;border:1px solid var(--line);background:#fff;padding:.7rem .8rem .5rem;position:relative;box-shadow:0 1px 2px rgba(7,59,69,.06)}
.ofn.c-yellow{background:#fff6c7;border-color:#efe09a}.ofn.c-green{background:#dcf5e5;border-color:#b5e2c6}.ofn.c-blue{background:#dcecfb;border-color:#b5d3ef}
.ofn.c-pink{background:#fbe1ea;border-color:#f0bfd0}.ofn.c-purple{background:#ece2fb;border-color:#d3c1f0}
.ofn.done{opacity:.72}.ofn.done .ofnt{text-decoration:line-through}
.ofn.hl{box-shadow:0 0 0 3px var(--sun)}
.ofnt{font-weight:700;margin:0 1.8rem .3rem 0;font-size:1rem;overflow-wrap:anywhere}
.ofnb{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.93rem;line-height:1.45;max-height:22rem;overflow:hidden}
.ofnb .ck{display:flex!important;flex-direction:row!important;gap:.5rem;align-items:flex-start;margin:.2rem 0;cursor:pointer;font-weight:400;font-size:inherit;color:inherit}
.ofnb .ck input{display:inline-block;margin:.15rem 0 0;width:18px!important;height:18px;min-height:0;flex:none;padding:0}
.ofnb .ck span{flex:1;min-width:0}
.ofnb .ck.on span{text-decoration:line-through;color:var(--ink2)}
.ofnpin{position:absolute;top:.35rem;inset-inline-end:.35rem;width:34px;height:34px;border-radius:50%;border:0;background:none;cursor:pointer;font-size:1rem;opacity:.45}
.ofnpin[aria-pressed=true]{opacity:1}.ofnpin:hover{background:rgba(0,0,0,.06)}
.ofnm{display:flex;flex-wrap:wrap;gap:.3rem;align-items:center;margin:.45rem 0 .1rem;font-size:.75rem;color:var(--ink2)}
.ofchip{display:inline-flex;align-items:center;gap:.2rem;padding:.08rem .45rem;border-radius:20px;background:rgba(0,0,0,.06);font-size:.74rem}
.ofchip.late{background:#fde2df;color:#8e1d14;font-weight:700}.ofchip.today{background:#fff0c2;color:#6b4e00;font-weight:700}
.ofna{display:flex;gap:.1rem;justify-content:flex-end;margin-top:.2rem}
.ofna button{border:0;background:none;cursor:pointer;font:inherit;font-size:.82rem;color:var(--lagoon);padding:.35rem .5rem;border-radius:8px;min-height:36px}
.ofna button:hover{background:rgba(0,0,0,.06)}.ofna .dg{color:#b3261e}
.ofquick{display:block;width:100%;max-width:36rem;margin:0 auto 1rem;text-align:start;border:1px solid var(--line);border-radius:12px;background:#fff;padding:.8rem 1rem;font:inherit;color:var(--ink2);cursor:text;box-shadow:0 1px 3px rgba(7,59,69,.08)}
.ofseg{display:inline-flex;border:1px solid var(--line);border-radius:20px;overflow:hidden}
.ofseg button{border:0;background:#fff;padding:.4rem .8rem;font:inherit;font-size:.88rem;cursor:pointer;min-height:38px}
.ofseg button[aria-pressed=true]{background:var(--lagoon);color:#fff}
/* v0.8.74: the Teachers' room chat (staffroom.js) uses the same styles */
.srapp{grid-template-columns:1fr}
.wpinbar:empty{display:none}
.wpin{display:flex;align-items:center;gap:.6rem;width:100%;border:0;border-bottom:1px solid var(--line);background:#fff;padding:.4rem .8rem;text-align:start;font:inherit;color:inherit;cursor:pointer;flex:none}
.wpini{font-size:1rem}.wpint{min-width:0;display:flex;flex-direction:column}.wpint b{font-size:.76rem;color:var(--lagoon)}
.wpint span{font-size:.86rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--ink2)}
.wm.pin .wb{box-shadow:inset 0 0 0 1.5px var(--sun)}
@media (max-width:880px){
.wapp{display:block;height:auto;border:0;box-shadow:none;border-radius:12px;background:#fff}
.wside{border:0}.wnewd{display:none}
.wfab{display:grid;position:fixed;inset-inline-end:1rem;bottom:calc(var(--bar) + var(--sab) + 1rem);z-index:40}
.wchat.empty{display:none}
.wchat.open{position:fixed;top:0;left:0;right:0;height:100dvh;z-index:60;padding-top:var(--sat);padding-bottom:var(--sab)}
.wback{display:inline-grid}
.wb{max-width:85%}
dialog.wsheet{width:100%;max-width:none;margin:auto 0 0;inset-inline:0}
.wsh{border-radius:18px 18px 0 0;padding:.5rem .5rem calc(.6rem + var(--sab))}
}
body:has(.wchat.open) .app{overflow:hidden}
@media (max-width:880px){body:has(.wchat.open){overflow:hidden}}`;
document.head.appendChild(ofCss);

/* ---------------- pop-up notifications on this device ---------------- */
const PUSH = (() => {
  const b64 = s => { const p = "=".repeat((4 - s.length % 4) % 4), raw = atob((s + p).replace(/-/g, "+").replace(/_/g, "/")); return Uint8Array.from(raw, c => c.charCodeAt(0)); };
  const iOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const standalone = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window && !API;
  async function sub() { try { const r = await navigator.serviceWorker.ready; return await r.pushManager.getSubscription(); } catch (_) { return null; } }
  async function state() {
    if (!supported()) return iOS() && !standalone() ? "ios" : "no";
    if (Notification.permission === "denied") return "blocked";
    return (await sub()) && Notification.permission === "granted" ? "on" : "off";
  }
  async function turnOn() {
    const k = await api("/push/key");
    if (!k.enabled) throw new Error(t("Pop-up notifications are turned off for the portal (Settings → Notifications)."));
    const p = await Notification.requestPermission();
    if (p !== "granted") throw new Error(t("Notifications were not allowed. Allow them for this site in the browser's settings, then try again."));
    const r = await navigator.serviceWorker.ready;
    let s = await r.pushManager.getSubscription();
    if (s && s.options && s.options.applicationServerKey) {
      const have = btoa(String.fromCharCode(...new Uint8Array(s.options.applicationServerKey))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
      if (have !== k.public_key) { await s.unsubscribe(); s = null; }
    }
    if (!s) s = await r.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: b64(k.public_key)});
    await api("/push/subscribe", "POST", {...s.toJSON(), device: navigator.userAgent.slice(0, 160)});
    await api("/push/test", "POST");
  }
  async function turnOff() {
    const s = await sub(); if (!s) return;
    try { await api("/push/unsubscribe", "POST", {endpoint: s.endpoint}); } catch (_) {}
    await s.unsubscribe();
  }
  // a signed-in person whose device is already on: tell the server again (another person may have used this phone before)
  async function refresh() { try { if (Notification.permission === "granted") { const s = await sub(); if (s) await api("/push/subscribe", "POST", {...s.toJSON(), device: navigator.userAgent.slice(0, 160)}); } } catch (_) {} }
  // the next person on this device must not get the last person's pop-ups
  async function forget(token) {
    try { const s = await sub(); if (s && token) fetch(API + "/api/push/unsubscribe", {method: "POST", keepalive: true, headers: {Authorization: "Bearer " + token, "Content-Type": "application/json"}, body: JSON.stringify({endpoint: s.endpoint})}).catch(() => {}); } catch (_) {}
  }
  async function html() {
    const st = await state();
    const txt = {on: "Pop-up notifications are ON on this device.", off: "Get a pop-up on this phone or computer for new messages, tasks and approvals.",
      blocked: "Notifications are blocked for this site. Allow them in the browser's site settings, then reload.",
      ios: "On iPhone: tap Share → Add to Home Screen, open the portal from the new icon, then turn notifications on there.",
      no: "This browser cannot show pop-up notifications."}[st];
    const btn = st === "on" ? `<button type="button" class="btn sm alt" data-do="pushOff">${esc(t("Turn off on this device"))}</button><button type="button" class="btn sm alt" data-do="pushTest">${esc(t("Send a test"))}</button>`
      : st === "off" ? `<button type="button" class="btn sm" data-do="pushOn">${esc(t("Turn on phone notifications"))}</button>` : "";
    const dnd = st === "on" || st === "off" ? `<button type="button" class="btn sm alt" data-do="pushDnd">${esc(t("Let urgent alerts through Do Not Disturb"))}</button>` : "";
    return `<div class="ofpush">${st === "on" ? tag(t("On"), "ok") : ""}<span class="hint">${esc(t(txt))}</span>${btn}${dnd}</div>`;
  }
  // v0.8.71: the Office shows only a one-line strip, and nothing once pop-ups are on (the full switch stays in the bell)
  async function strip() {
    const st = await state();
    if (st === "on" || st === "no") return "";
    const txt = {off: "Get a pop-up on this phone for new messages and tasks.", blocked: "Notifications are blocked for this site in the browser's settings.",
      ios: "iPhone: add the portal to your Home Screen (Share → Add to Home Screen) to get pop-ups."}[st];
    return `<div class="wpush" role="note"><span>🔔 ${esc(t(txt))}</span>${st === "off" ? `<button type="button" class="btn sm" data-do="pushOn">${esc(t("Turn on"))}</button>` : ""}`
      + `${st === "off" ? `<button type="button" class="btn sm alt" data-do="pushDnd">${esc(t("Do Not Disturb"))}</button>` : ""}</div>`;
  }
  return {state, turnOn, turnOff, refresh, forget, html, strip, supported};
})();
DO.pushOn = async () => { try { await PUSH.turnOn(); flash(t("Notifications are on. A test message was sent."), true); } catch (x) { flash(x.message, false); } };
DO.pushOff = async () => { await PUSH.turnOff(); flash(t("Pop-up notifications are off on this device."), true); };
// v0.8.70: no website can override Do Not Disturb by itself; each person lets the portal through once, on each phone. Steps for this device.
const PUSH_DND = () => {
  const ua = navigator.userAgent, ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const samsung = /SamsungBrowser|SM-[A-Z0-9]/.test(ua), android = /Android/.test(ua), mac = /Macintosh/.test(ua) && !ios, win = /Windows/.test(ua);
  const app = (S.info && S.info.academy_name) || t("app"), installed = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  const steps = ios ? [
      t("Open Settings → Focus → Do Not Disturb."), t("Under Allow Notifications, tap Apps, then Add."),
      t("Choose {app} (the portal's Home Screen icon) and tap Done.").replace("{app}", app),
      t("Do the same for any other Focus you use (Sleep, Work), if you want urgent alerts there too.")]
    : samsung ? [t("Open Settings → Notifications → Do not disturb."), t("Tap App notifications (or Apps), then Add apps."),
      installed ? t("Choose {app} and turn it on.").replace("{app}", app) : t("Choose the browser you use for the portal (for example Chrome). Better: install the portal first (Install app in the menu), then choose {app}.").replace("{app}", app)]
    : android ? [t("Open Settings → Notifications → Do Not Disturb (on some phones: Settings → Sound → Do Not Disturb)."), t("Tap Apps, then Add apps."),
      installed ? t("Choose {app} and allow all its notifications.").replace("{app}", app) : t("Choose the browser you use for the portal (for example Chrome). Better: install the portal first (Install app in the menu), then choose {app}.").replace("{app}", app)]
    : mac ? [t("Open System Settings → Focus → Do Not Disturb."), t("Under Allowed Notifications, add your browser (or the installed portal app).")]
    : win ? [t("Open Settings → System → Notifications → Do not disturb (or Focus) → Set priority notifications."), t("Under Apps, add your browser (or the installed portal app).")]
    : [t("In your device's Do Not Disturb settings, allow notifications from this browser or the installed portal app.")];
  return `<p class="hint">${esc(t("No website can switch off Do Not Disturb by itself, but you can let the portal through on this device, once. After that, the portal's pop-ups reach you during Do Not Disturb, and urgent alerts also stay on screen until you tap them. You can undo it whenever you like."))}</p>`
    + `<ol>${steps.map(x => `<li>${esc(x)}</li>`).join("")}</ol>`
    + `<p class="hint">${esc(t("Then turn on Do Not Disturb and press the button below. If the test pops up, you are ready."))}</p>`
    + `<p><button type="button" class="btn" id="pushUrgentTest">${esc(t("Send me an urgent test"))}</button></p>`;
};
DO.pushDnd = async () => {
  const p = ui.show(t("Let urgent alerts through Do Not Disturb"), PUSH_DND());
  setTimeout(() => { const b = document.getElementById("pushUrgentTest"); if (b) b.onclick = async () => {
    b.disabled = true; try { await api("/push/test", "POST", {urgent: true}); b.textContent = t("Sent. Check your phone."); } catch (x) { b.textContent = x.message; } }; }, 50);
  await p; return false;
};
DO.pushTest = async () => { await api("/push/test", "POST"); flash(t("A test notification was sent."), true); return false; };
(() => {   // sign-out forgets this device for that person; a new sign-in re-registers it if the browser still allows it
  const so = window.signout;
  if (typeof so === "function") window.signout = function () { PUSH.forget(S && S.token); return so.apply(this, arguments); };
  let last = null;
  setInterval(() => {
    if (!(S && S.token && S.user)) return;
    if (S.user.id !== last) { last = S.user.id; PUSH.refresh(); }
    const p = window.__pendingLink;   // a tapped pop-up for another tab (fees:12, assignments:4): open it once the person is signed in
    if (p && window.openNoteLink && S.shown) { window.__pendingLink = null; window.openNoteLink(p); }
  }, 1500);
  if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", e => {   // a tapped pop-up while the portal is open
    if (e.data && e.data.type === "open-link" && window.openNoteLink) window.openNoteLink(e.data.link);
  });
  const n = new URLSearchParams(location.search).get("n");   // a tapped pop-up opened the portal: /?n=office:c12#office
  if (n) { window.__pendingLink = n; try { history.replaceState(history.state, "", location.pathname + location.hash); } catch (_) {} }
})();

/* ---------------- chats (v0.8.71: made to work like WhatsApp and Messenger, phone first) ----------------
   - The list: search, round initials, last message with "You:", time, a green unread count, a + button to start a chat.
   - An open chat is a screen of its own (S.ofc, a detail key: the phone's Back closes it). On a phone it fills the screen; on a computer it
     sits beside the list.
   - Bubbles: mine on the right, others on the left; the sender's name in colour in groups; messages in a row from the same person are
     grouped; a line for each day; a line at the first unread message; ✓ sent, ✓✓ blue when every other member has read it.
   - Long-press (or right-click, or the ⌄ button) opens the message's options: Reply, Copy, Edit, Delete, View, Download. Swipe right to
     reply. Tapping a quoted message jumps to it.
   - The box at the bottom grows with the text; 📎 attaches a document, which still must be named (shown above the box); Enter sends on a
     computer (Shift+Enter for a new line), the send button on a phone. A text message shows at once with a clock until it is saved.
   - Scrolled up when new messages arrive: a round ↓ button with the count. Scrolling to the top loads older messages. */
const OF_COLORS = ["#0b6e4f", "#1f5fa8", "#8e3b8e", "#b04a1c", "#0b4f5c", "#7a5c00", "#a3335a", "#3d5a80"];
const ofCol = id => OF_COLORS[Math.abs(+id || 0) % OF_COLORS.length];
const ofInit = n => String(n || "?").trim().split(/\s+/).slice(0, 2).map(w => w[0] || "").join("").toUpperCase() || "?";
const OF_SVG = {
  back: '<path d="M15 18l-6-6 6-6"/>', more: '<circle cx="12" cy="5" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="12" cy="19" r="1.6"/>',
  clip: '<path d="M21 11.5l-8.6 8.6a5.5 5.5 0 0 1-7.8-7.8l8.6-8.6a3.7 3.7 0 0 1 5.2 5.2l-8.6 8.6a1.8 1.8 0 0 1-2.6-2.6l7.9-7.9"/>',
  send: '<path d="M4 12l16-8-6 16-2.5-6.5L4 12z"/>', down: '<path d="M6 9l6 6 6-6"/>', plus: '<path d="M12 5v14M5 12h14"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>',
  dl: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>', group: '<circle cx="9" cy="9" r="3.2"/><path d="M3.5 19a5.5 5.5 0 0 1 11 0"/><circle cx="17" cy="8" r="2.5"/><path d="M15.5 13.6A4.5 4.5 0 0 1 21 18"/>',
  mute: '<path d="M11 5L6 9H3v6h3l5 4zM16 9l5 6M21 9l-5 6"/>', warn: '<path d="M12 3l9.5 17h-19z"/><path d="M12 10v4M12 17.5v.5"/>'};
const ofIcon = (k, cls = "") => `<svg class="wi ${cls}" viewBox="0 0 24 24" aria-hidden="true" focusable="false">${OF_SVG[k]}</svg>`;
const ofAv = (name, id, kind, cls = "") => kind === "admins" || kind === "group"
  ? `<span class="wav ${cls}" style="background:${kind === "admins" ? "#0b4f5c" : ofCol(id)}" aria-hidden="true">${ofIcon("group")}</span>`
  : `<span class="wav ${cls}" style="background:${ofCol(id)}" aria-hidden="true">${esc(ofInit(name))}</span>`;
// Maldives time pieces
const ofMv = s => new Date(Date.parse(String(s).replace(" ", "T") + "Z") + 5 * 3600e3);
const ofHM = s => s ? ofMv(s).toISOString().slice(11, 16) : "";
const ofDay = s => s ? ofMv(s).toISOString().slice(0, 10) : "";
const ofDayName = d => {
  const today = mvToday(), y = new Date(Date.parse(today + "T00:00:00Z") - 864e5).toISOString().slice(0, 10);
  if (d === today) return t("Today"); if (d === y) return t("Yesterday");
  return new Date(d + "T00:00:00Z").toLocaleDateString(undefined, {timeZone: "UTC", weekday: "short", day: "numeric", month: "short", year: d.slice(0, 4) === today.slice(0, 4) ? undefined : "numeric"});
};
const ofListTime = s => {
  if (!s) return ""; const d = ofDay(s), today = mvToday();
  if (d === today) return ofHM(s);
  const days = (Date.parse(today) - Date.parse(d)) / 864e5;
  if (days < 2) return t("Yesterday");
  if (days < 7) return new Date(d + "T00:00:00Z").toLocaleDateString(undefined, {timeZone: "UTC", weekday: "short"});
  return d.slice(8, 10) + "/" + d.slice(5, 7) + "/" + d.slice(2, 4);
};
const OF_EXT = {".pdf": ["PDF", "#c0392b"], ".jpg": ["IMG", "#1f7a4d"], ".jpeg": ["IMG", "#1f7a4d"], ".png": ["IMG", "#1f7a4d"], ".docx": ["DOC", "#1f5fa8"],
  ".xlsx": ["XLS", "#1d6f42"], ".pptx": ["PPT", "#b04a1c"], ".mp3": ["AUD", "#7a4fa3"], ".m4a": ["AUD", "#7a4fa3"], ".mp4": ["VID", "#a3335a"]};
const ofExt = n => OF_EXT[(String(n || "").match(/\.[^.]+$/) || [""])[0].toLowerCase()] || ["FILE", "#4a6468"];
async function ofPeople() { if (!OF.people) OF.people = (await api("/office/people")).people; return OF.people; }

// v0.8.80: the name a document is saved under always ends in its file type (DOC-2026-0003 Bank slip.pdf)
const ofDocName = d => d.doc_no + " " + d.title + ((String(d.file_name || "").match(/\.[^.]+$/) || [""])[0].toLowerCase());
// a document: one card, used in chats and in task history
function ofDoc(d) {
  if (!d) return "";
  const [lbl, col] = ofExt(d.file_name), nm = esc(ofDocName(d));
  if (d.deleted_at) return `<div class="wdoc gone"><span class="wext" style="background:#8a9a9c">${lbl}</span><span class="wdt"><b dir="auto">${esc(d.title)}</b><small>${esc(d.doc_no)} · ${esc(t("deleted"))}</small></span></div>`;
  return `<div class="wdoc"><button type="button" class="wdocmain" data-do="ofDocView" data-id="${d.id}" data-name="${nm}" aria-label="${esc(t("View"))}: ${esc(d.title)}">`
    + `<span class="wext" style="background:${col}">${lbl}</span><span class="wdt"><b dir="auto">${esc(d.title)}</b><small><bdi>${esc(d.doc_no)}</bdi>${d.size_bytes ? " · " + ofSize(d.size_bytes) : ""}</small></span></button>`
    + `<button type="button" class="wic" data-do="ofDocGet" data-id="${d.id}" data-name="${nm}" aria-label="${esc(t("download"))}: ${esc(d.title)}">${ofIcon("dl")}</button></div>`;
}

// ---------- messages ----------
const ofAll = () => (OF.older || []).concat(OF.data ? OF.data.messages : []);
const ofFind = id => ofAll().find(m => m.id === +id);
function ofBubble(m, prev, j) {
  if (m.kind === "system") return `<li class="wsys" id="ofm${m.id}"><span>${esc(m.body || "")}${m.task_id ? ` · <a href="#office" data-do="ofOpenTask" data-id="${m.task_id}">${esc(m.task_no || t("Open task"))}</a>` : ""}</span></li>`;
  const mine = m.user_id === j.me, group = j.thread.kind !== "direct";
  const cont = prev && prev.kind !== "system" && prev.user_id === m.user_id && ofDay(prev.created_at) === ofDay(m.created_at)
    && Date.parse(m.created_at.replace(" ", "T") + "Z") - Date.parse(prev.created_at.replace(" ", "T") + "Z") < 5 * 60e3;
  const name = group && !mine && !cont ? `<div class="wname" style="color:${ofCol(m.user_id)}">${esc(m.author || "")}${m.author_role === "teacher" ? ` <small>· ${esc(t("teacher"))}</small>` : m.author_super ? ` <small>· ${esc(t("Superadmin"))}</small>` : ""}</div>` : "";
  const tick = mine && !m.deleted_at ? (m.pending ? `<span class="wtk" aria-label="${esc(t("Sending"))}">🕓</span>`
    : m.id <= (j.seen_upto || 0) ? `<span class="wtk seen" aria-label="${esc(t("Seen"))}">✓✓</span>` : `<span class="wtk" aria-label="${esc(t("Sent"))}">✓</span>`) : "";
  const meta = `<span class="wmeta">${m.edited_at && !m.deleted_at ? esc(t("edited")) + " " : ""}${ofHM(m.created_at)}${tick}</span>`;
  const quote = m.reply_to && !m.deleted_at ? `<button type="button" class="wq" data-do="ofJump" data-id="${m.reply_to}"><b>${esc(m.reply_author || "")}</b><span dir="auto">${m.reply_body == null ? esc(t("Message removed")) : esc(m.reply_body)}</span></button>` : "";
  const body = m.deleted_at ? `<div class="wtx del">🚫 ${esc(t("This message was deleted"))}</div>`
    : `${m.urgent ? `<div class="wurg">${ofIcon("warn")} ${esc(t("URGENT"))}</div>` : ""}${quote}${ofDoc(m.doc)}${m.body ? `<div class="wtx" dir="auto">${ofLinks(m.body)}</div>` : ""}`;
  const more = m.deleted_at || m.pending ? "" : `<button type="button" class="wmore" data-do="ofMenu" data-id="${m.id}" aria-label="${esc(t("Message options"))}">${ofIcon("down")}</button>`;
  return `<li class="wm ${mine ? "out" : "in"}${cont ? " cont" : ""}${m.urgent ? " urg" : ""}" id="ofm${m.id}" data-mid="${m.id}"><div class="wb">${name}${body}${meta}${more}</div></li>`;
}
function ofMsgsHtml(j) {
  const all = ofAll();
  if (!all.length) return `<li class="wsys"><span>${esc(t("No messages yet. Say hello."))}</span></li>`;
  let out = "", prev = null, day = "";
  for (const m of all) {
    const d = ofDay(m.created_at);
    if (d !== day) { out += `<li class="wday"><span>${esc(ofDayName(d))}</span></li>`; day = d; prev = null; }
    if (OF.unreadFrom && m.id === OF.unreadFrom) out += `<li class="wunread" id="of_unread"><span>${esc(t("Unread messages"))}</span></li>`;
    out += ofBubble(m, prev, j); prev = m;
  }
  return out;
}
const ofBox = () => $("#of_scroll");
const ofNearBottom = () => { const b = ofBox(); return !b || b.scrollHeight - b.scrollTop - b.clientHeight < 120; };
function ofPaint(j, mode) {
  // mode: "bottom" (jump to newest), "keep" (stay where you are), "auto" (follow if already at the bottom)
  const prevLast = OF.data && OF.data.messages.length ? OF.data.messages[OF.data.messages.length - 1].id : 0;
  const pend = (OF.data && OF.data.messages || []).filter(m => m.pending && !j.messages.some(x => x.body === m.body && x.user_id === j.me && x.id > prevLast));
  OF.data = {...j, messages: j.messages.concat(pend)}; OF.sig = j.signature;
  const list = $("#of_msgs"), box = ofBox(); if (!list || !box) return;
  const follow = mode === "bottom" || (mode !== "keep" && ofNearBottom()), y = box.scrollTop;
  list.innerHTML = ofMsgsHtml(OF.data);
  if (follow) { box.scrollTop = box.scrollHeight; OF.newCount = 0; }
  else {
    box.scrollTop = y;
    const fresh = j.messages.filter(m => m.id > prevLast && m.user_id !== j.me && m.kind !== "system").length;
    OF.newCount = (OF.newCount || 0) + (prevLast ? fresh : 0);
  }
  ofDownBtn();
}
function ofDownBtn() {
  const b = $("#of_down"); if (!b) return;
  b.hidden = ofNearBottom(); const c = $("#of_newcnt"); if (c) { c.textContent = OF.newCount ? String(OF.newCount) : ""; c.hidden = !OF.newCount; }
}
async function ofPoll(force) {
  if (S.view !== "office" || OF.tab !== "chats" || !S.ofc || !S.token || (!force && document.visibilityState === "hidden") || !$("#of_msgs")) return;
  try { const j = await api(`/office/threads/${S.ofc}/messages`); if (force || j.signature !== OF.sig) { ofPaint(j, force === "bottom" ? "bottom" : "auto"); staleBadges(); } } catch (_) {}
}
if (!OF.timer) OF.timer = setInterval(() => ofPoll(false), 4000);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") ofPoll(false); });

// a small note above the message box (errors, "Copied", "Saved as DOC-…")
function ofToast(msg, ok) {
  const el = $("#of_toast"); if (!el) return flash(msg, ok);
  el.textContent = msg; el.className = "wtoast" + (ok ? " ok" : ""); el.hidden = false;
  clearTimeout(OF.toastT); OF.toastT = setTimeout(() => { el.hidden = true; }, ok ? 2500 : 5000);
}

// ---------- the options sheet (message options, chat menu) ----------
function ofSheet(title, items) {
  const d = document.createElement("dialog"); d.className = "wsheet"; d.setAttribute("aria-label", title);
  d.innerHTML = `<div class="wsh"><p class="wsht">${esc(title)}</p>${items.map((it, i) => `<button type="button" class="wshb${it.danger ? " dg" : ""}" data-i="${i}">${esc(it.label)}</button>`).join("")}`
    + `<button type="button" class="wshb wcancel" data-i="-1">${esc(t("cancel"))}</button></div>`;
  document.body.appendChild(d);
  const close = () => { try { d.close(); } catch (_) {} d.remove(); };
  d.addEventListener("click", async e => {
    const b = e.target.closest("button[data-i]");
    if (!b) { if (e.target === d) close(); return; }
    const it = items[+b.dataset.i]; close();
    if (it) try { const r = await it.run(); if (r !== false && it.rerender) render(); } catch (x) { ofToast(x.message); }
  });
  d.addEventListener("cancel", e => { e.preventDefault(); close(); });
  d.showModal(); const first = d.querySelector(".wshb"); if (first) first.focus();
}
DO.ofMenu = d => { ofMsgMenu(+d.id); return false; };
function ofMsgMenu(id) {
  const m = ofFind(id); if (!m || m.deleted_at || m.pending || m.kind === "system") return;
  const th = OF.data.thread, items = [];
  if (th.can_post) items.push({label: t("Reply"), run: () => ofSetReply(m.id)});
  if (m.body) items.push({label: t("Copy"), run: async () => { try { await navigator.clipboard.writeText(m.body); ofToast(t("Copied"), true); } catch (_) { ofToast(t("Could not copy")); } }});
  if (m.doc && !m.doc.deleted_at) {
    items.push({label: t("View document"), run: () => viewFile(`/office/docs/${m.doc.id}/file`, ofDocName(m.doc))});
    items.push({label: t("download"), run: () => download(`/office/docs/${m.doc.id}/file?download=1`, ofDocName(m.doc))});
  }
  if (m.can_edit) items.push({label: t("edit"), run: () => ofEditMsg(m)});
  if (m.can_delete) items.push({label: t("delete"), danger: true, run: () => ofDelMsg(m)});
  if (items.length) ofSheet(m.author ? m.author + " · " + ofHM(m.created_at) : t("Message options"), items);
}
async function ofEditMsg(m) {
  const v = await ui.ask(t("Edit message"), {label: t("Message"), multiline: true, value: m.body || "", required: !m.doc, maxlength: 4000});
  if (v == null) return false; await api(`/office/messages/${m.id}`, "PATCH", {body: v}); await ofPoll("keep");
}
async function ofDelMsg(m) {
  if (!await ui.confirm(t(m.mine ? "Delete this message for everyone? A document sent with it stays in Office → Files." : "Remove this person's message? The removal is recorded in the activity log."), {danger: true, okText: t("delete")})) return false;
  await api(`/office/messages/${m.id}`, "DELETE");
  OF.older = OF.older && OF.older.map(x => x.id === m.id ? {...x, deleted_at: "x", body: null, doc: null} : x);
  await ofPoll("keep");
}
function ofSetReply(id) {
  OF.reply = id; const m = ofFind(id), bar = $("#of_rbar"); if (!bar) return;
  bar.innerHTML = m ? `<div class="wrep"><div><b style="color:${ofCol(m.user_id)}">${esc(m.mine ? t("You") : m.author || "")}</b><span dir="auto">${esc((m.body || (m.doc && "📎 " + m.doc.title) || "").slice(0, 120))}</span></div>`
    + `<button type="button" class="wic" data-do="ofNoReply" aria-label="${esc(t("Cancel reply"))}">${ofIcon("x")}</button></div>` : "";
  const ta = $("#of_text"); if (ta) ta.focus();
}
DO.ofReply = d => { ofSetReply(+d.id); return false; };
DO.ofNoReply = () => { OF.reply = null; const r = $("#of_rbar"); if (r) r.innerHTML = ""; return false; };
DO.ofJump = d => {
  const el = document.getElementById("ofm" + d.id);
  if (!el) { ofToast(t("That message is further up. Scroll up to load older messages.")); return false; }
  el.scrollIntoView({block: "center", behavior: "smooth"}); el.classList.add("hl"); setTimeout(() => el.classList.remove("hl"), 1600); return false;
};
DO.ofDown = () => { const b = ofBox(); if (b) b.scrollTo({top: b.scrollHeight, behavior: "smooth"}); OF.newCount = 0; ofDownBtn(); return false; };

// ---------- chat menu (⋮) ----------
DO.ofChatMenu = () => {
  const th = OF.data.thread, items = [];
  if (th.kind !== "admins") items.push({label: t(th.kind === "group" ? "Group info" : "Contact info"), run: ofInfo});
  else items.push({label: t("Members"), run: ofInfo});
  if (th.can_manage) items.push({label: t("Add people"), run: ofAddPeople}, {label: t("Rename group"), run: ofRename, rerender: true});
  if (th.member) items.push({label: t(th.muted ? "Unmute" : "Mute"), rerender: true, run: async () => { await api(`/office/threads/${S.ofc}/mute`, "POST", {muted: !th.muted}); ofToast(t(th.muted ? "Unmuted." : "Muted: no pop-ups from this conversation."), true); }});
  items.push({label: t("Documents in this chat"), run: () => { OF.tab = "files"; OF.fthread = S.ofc; OF.fthreadName = th.name; go({ofc: null}); return false; }});
  if (S.user.role === "admin" && th.can_post) items.push({label: t("New task here"), run: () => DO.ofNewTask({thread: String(S.ofc)}), rerender: true});
  if (th.can_manage) items.push({label: t(th.archived ? "Reopen group" : "Close group"), rerender: true, run: () => ofArchive(!th.archived)});
  if (th.kind === "group" && th.member) items.push({label: t("Leave group"), danger: true, run: ofLeave});
  ofSheet(th.name, items);
  return false;
};
async function ofInfo() {
  const th = OF.data.thread;
  const rows = th.members.map(p => `<li class="winfo">${ofAv(p.full_name, p.id, "", "sm")}<span><b>${esc(p.full_name)}</b>${p.id === S.user.id ? " (" + esc(t("You")) + ")" : ""}<br><small>${esc(t(p.role === "teacher" ? "teacher" : "admin"))}</small></span></li>`).join("");
  await ui.show(th.name, `<p class="hint">${th.members.length} ${esc(t("members"))}${th.muted ? " · " + esc(t("Muted")) : ""}${th.archived ? " · " + esc(t("Closed")) : ""}</p><ul class="plain">${rows}</ul>`);
  return false;
}
async function ofAddPeople() {
  const ps = await ofPeople(), have = OF.data.thread.members.map(m => m.id), boxes = ofPersonBoxes(ps, have);
  if (!boxes.length) { ofToast(t("Everyone who can use the Office is already in this group."), true); return false; }
  const v = await ui.form(t("Add people"), boxes, {okText: t("Add"), validate: x => ofChosen(x).length ? null : t("Tick at least one person")});
  if (!v) return false; await api(`/office/threads/${S.ofc}/members`, "POST", {user_ids: ofChosen(v)}); ofToast(t("Added."), true); OF.people = null; render(); return false;
}
async function ofRename() { const v = await ui.ask(t("Rename group"), {label: t("Group name"), required: true, value: OF.data.thread.name, maxlength: 80}); if (v == null) return false; await api(`/office/threads/${S.ofc}`, "PATCH", {title: v}); }
async function ofArchive(on) { if (on && !await ui.confirm(t("Close this group? Nobody can write in it until it is reopened. Messages and documents stay."), {okText: t("Close group")})) return false; await api(`/office/threads/${S.ofc}`, "PATCH", {archived: on}); }
async function ofLeave() { if (!await ui.confirm(t("Leave this group? You will no longer see it."), {okText: t("Leave")})) return false; await api(`/office/threads/${S.ofc}/members/${S.user.id}`, "DELETE"); closeDetail({ofc: null}); render(); return false; }

// ---------- the open chat ----------
async function ofChatPane() {
  if (!S.ofc) return `<section class="wchat empty"><div class="wempty">${ofIcon("group", "big")}<p>${esc(t("Choose a conversation, or start a new one."))}</p></div></section>`;
  let j;
  try { j = await api(`/office/threads/${S.ofc}/messages`); }
  catch (x) { S.ofc = null; return `<section class="wchat empty"><p class="msg err">${esc(x.message)}</p></section>`; }
  if (OF.openFor !== S.ofc) {   // a new visit: the unread line, a fresh reply, no older pages
    OF.openFor = S.ofc; OF.older = null; OF.reply = null; OF.newCount = 0;
    const first = j.messages.find(m => m.id > (j.my_last_read || 0) && m.user_id !== j.me && m.kind !== "system");
    OF.unreadFrom = first && first.id !== (j.messages[0] || {}).id ? first.id : first && j.more ? first.id : null;   // no line when the whole chat is new to you
  }
  OF.data = j; OF.sig = j.signature; const th = j.thread;
  const sub = th.kind === "admins" ? t("All admins")
    : th.kind === "direct" ? t((th.members.find(p => p.id !== j.me) || {}).role === "teacher" ? "teacher" : "admin")
    : th.members.map(p => p.id === j.me ? t("You") : p.full_name.split(" ")[0]).join(", ");
  mount(() => ofWire(j));
  const composer = th.can_post ? `<div class="wcomp"><div id="of_toast" class="wtoast" hidden role="status"></div><div id="of_rbar"></div>
      <div id="of_att" class="watt" hidden><div class="wattf"><span class="wext" id="of_attext">FILE</span><span class="wdt"><b id="of_attname"></b><small id="of_attsize"></small></span>
        <button type="button" class="wic" id="of_attx" aria-label="${esc(t("Remove the document"))}">${ofIcon("x")}</button></div>
        <label class="wattl">${esc(t("Document name (required)"))}<input id="of_docname" maxlength="120" dir="auto" placeholder="${esc(t("For example: Exam timetable December 2026"))}"></label>
        <small class="hint">${esc(t("Saved in Office → Files with a number, so it can be found later."))}</small></div>
      <form id="of_f" class="wrow" autocomplete="off">
        <div class="wfield"><button type="button" class="wic" id="of_attach" aria-label="${esc(t("Attach a document"))}">${ofIcon("clip")}</button>
          ${OF.canUrgent ? `<button type="button" class="wic wurgb" id="of_urgent" aria-pressed="false" aria-label="${esc(t("Urgent alert"))}" title="${esc(t("Urgent alert"))}">${ofIcon("warn")}</button>` : ""}
          <label for="of_text" class="sr-only">${esc(t("Message"))}</label><textarea id="of_text" rows="1" maxlength="4000" dir="auto" placeholder="${esc(t("Message"))}" enterkeyhint="send"></textarea>
          <input id="of_file" type="file" accept="${OF_ACCEPT}" hidden></div>
        <button type="submit" class="wsend" aria-label="${esc(t("Send"))}">${ofIcon("send")}</button></form></div>`
    : `<div class="wro">${esc(t(th.archived ? "This group is closed." : th.member ? "You cannot write here." : "You are reading this as the superadmin. Only members can write."))}</div>`;
  return `<section class="wchat open" aria-label="${esc(th.name)}">
    <header class="whead"><button type="button" class="wic wback" data-do="ofBack" aria-label="${esc(t("back"))}">${ofIcon("back")}</button>
      ${ofAv(th.name, th.id, th.kind)}
      <button type="button" class="wtitle" data-do="ofInfo"><b dir="auto">${esc(th.name)}</b><small>${esc(sub)}</small></button>
      ${th.muted ? `<span class="wmuted" title="${esc(t("Muted"))}">${ofIcon("mute")}<span class="sr-only">${esc(t("Muted"))}</span></span>` : ""}
      <button type="button" class="wic" data-do="ofChatMenu" aria-label="${esc(t("More options"))}">${ofIcon("more")}</button></header>
    ${th.archived ? `<div class="wbanner">${esc(t("This group is closed."))}</div>` : ""}
    <div class="wmsgs" id="of_scroll"><p class="wolder" id="of_more"${j.more ? "" : " hidden"}>${esc(t("Loading older messages…"))}</p>
      <ul class="wlist" id="of_msgs" aria-live="polite" aria-relevant="additions" aria-label="${esc(t("Messages"))}">${ofMsgsHtml(j)}</ul></div>
    <button type="button" class="wdown" id="of_down" data-do="ofDown" hidden aria-label="${esc(t("Newest messages"))}">${ofIcon("down")}<span id="of_newcnt" hidden></span></button>
    ${composer}</section>`;
}
DO.ofInfo = () => { ofInfo(); return false; };

// v0.8.74: shared by the Office chat and the Teachers' room chat
// on a phone a full-screen chat fills the visible screen, and stays above the keyboard when it opens
function wFit(sec, box) {
  const vv = window.visualViewport;
  if (!sec || !vv || !matchMedia("(max-width:880px)").matches) return;
  const near = () => box.scrollHeight - box.scrollTop - box.clientHeight < 120;
  const fit = () => {
    if (!document.body.contains(sec)) { vv.removeEventListener("resize", fit); vv.removeEventListener("scroll", fit); return; }
    const stick = near(); sec.style.height = vv.height + "px"; sec.style.top = vv.offsetTop + "px"; if (stick) box.scrollTop = box.scrollHeight;
  };
  vv.addEventListener("resize", fit); vv.addEventListener("scroll", fit); fit();
}
// long-press (or right-click) opens a message's options; swipe right replies. Bubbles: li.wm[data-mid] > .wb
function wGestures(box, menu, reply, canReply) {
  let tm = null, sx = 0, el = null, dx = 0, fired = false, sy = 0;
  const reset = () => { clearTimeout(tm); tm = null; if (el) { el.style.transform = ""; el.classList.remove("sw"); } el = null; dx = 0; };
  box.addEventListener("touchstart", e => {
    const b = e.target.closest(".wm .wb"); if (!b || e.target.closest("a,button:not(.wmore)")) return;
    el = b; fired = false; sx = e.touches[0].clientX; sy = e.touches[0].clientY; dx = 0;
    tm = setTimeout(() => { fired = true; if (navigator.vibrate) navigator.vibrate(15); const li = b.closest(".wm"); if (li) menu(+li.dataset.mid); reset(); }, 480);
  }, {passive: true});
  box.addEventListener("touchmove", e => {
    if (!el) return; const x = e.touches[0].clientX - sx, y = e.touches[0].clientY - sy;
    if (Math.abs(y) > 12 && Math.abs(y) > Math.abs(x)) { reset(); return; }
    if (Math.abs(x) > 8) clearTimeout(tm);
    const rtl = document.dir === "rtl", d = rtl ? -x : x;
    if (d > 0 && canReply()) { dx = Math.min(d, 80); el.style.transform = `translateX(${rtl ? -dx : dx}px)`; el.classList.add("sw"); }
  }, {passive: true});
  box.addEventListener("touchend", () => {
    if (el && dx > 56) { const li = el.closest(".wm"); if (li) { if (navigator.vibrate) navigator.vibrate(10); reply(+li.dataset.mid); } }
    reset();
  });
  box.addEventListener("touchcancel", reset);
  box.addEventListener("contextmenu", e => {
    const li = e.target.closest(".wm"); if (!li || e.target.closest("a")) return;
    e.preventDefault(); if (!fired) menu(+li.dataset.mid); fired = false;
  });
}
// the message box grows with the text, up to about 6 lines
const wGrow = ta => { ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight, 140) + "px"; };

function ofWire(j) {
  const box = ofBox(); if (!box) return;
  wFit(document.querySelector(".wchat.open"), box);
  const un = $("#of_unread");
  if (un) un.scrollIntoView({block: "start"}); else box.scrollTop = box.scrollHeight;
  box.addEventListener("scroll", () => { ofDownBtn(); if (box.scrollTop < 80) ofOlder(); if (ofNearBottom()) { OF.newCount = 0; ofDownBtn(); } }, {passive: true});
  wGestures(box, ofMsgMenu, ofSetReply, () => OF.data.thread.can_post);
  const f = $("#of_f"); if (!f) return;
  const ta = $("#of_text"), fi = $("#of_file"), att = $("#of_att"), nm = $("#of_docname"), send = f.querySelector(".wsend"), ug = $("#of_urgent");
  const grow = () => wGrow(ta);
  const ready = () => { send.classList.toggle("on", !!(ta.value.trim() || fi.files[0])); };
  ta.addEventListener("input", () => { grow(); ready(); });
  const fine = matchMedia("(pointer:fine)").matches;
  ta.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.isComposing && ((fine && !e.shiftKey) || e.ctrlKey || e.metaKey)) { e.preventDefault(); f.requestSubmit(); }
    if (e.key === "Escape" && OF.reply) DO.ofNoReply();
  });
  $("#of_attach").onclick = () => fi.click();
  if (ug) ug.onclick = () => { const on = ug.getAttribute("aria-pressed") !== "true"; ug.setAttribute("aria-pressed", String(on)); if (on) ofToast(t("Urgent alert: on for this message"), true); };
  const clearAtt = () => { fi.value = ""; nm.value = ""; att.hidden = true; ready(); };
  $("#of_attx").onclick = clearAtt;
  fi.onchange = () => {
    const file = fi.files[0]; if (!file) return clearAtt();
    const [lbl, col] = ofExt(file.name), e = $("#of_attext");
    e.textContent = lbl; e.style.background = col; $("#of_attname").textContent = file.name; $("#of_attsize").textContent = ofSize(file.size);
    if (!nm.value) nm.value = ofStem(file.name); att.hidden = false; nm.focus(); nm.select(); ready();
  };
  f.onsubmit = async e => {
    e.preventDefault(); if (f.getAttribute("aria-busy") === "true") return;
    const file = fi.files[0], text = ta.value.trim(), urgent = !!(ug && ug.getAttribute("aria-pressed") === "true");
    if (!text && !file) return;
    if (file && !nm.value.trim()) { ofToast(t("Give the document a name, so it can be found later in Office → Files")); nm.focus(); return; }
    if (urgent && !await ui.confirm(t("Send this as an URGENT alert? Everyone in this conversation gets a pop-up that stays on screen, even if they muted it."), {okText: t("Send urgent alert"), danger: true})) return;
    f.setAttribute("aria-busy", "true"); const reply = OF.reply;
    let temp = null;
    if (!file) {   // show it at once, with a clock, like WhatsApp
      temp = {id: 1e12 + Date.now(), user_id: j.me, kind: "text", body: text, created_at: new Date().toISOString().slice(0, 19).replace("T", " "), pending: true, mine: true, urgent,
              reply_to: reply, reply_author: reply && ofFind(reply) ? ofFind(reply).author : null, reply_body: reply && ofFind(reply) ? (ofFind(reply).body || "") : null};
      OF.data.messages.push(temp); $("#of_msgs").innerHTML = ofMsgsHtml(OF.data); ofBox().scrollTop = ofBox().scrollHeight;
      ta.value = ""; grow(); ready();
    } else { send.disabled = true; send.classList.add("busy"); }
    DO.ofNoReply(); if (ug) ug.setAttribute("aria-pressed", "false");
    OF.unreadFrom = null;
    try {
      if (file) {
        const fd = new FormData(); fd.append("body", text); fd.append("file", file); fd.append("doc_title", nm.value.trim());
        if (reply) fd.append("reply_to", reply); if (urgent) fd.append("urgent", "1");
        const r = await apiForm(`/office/threads/${S.ofc}/messages`, fd); ofToast(t("Saved in Office → Files as") + " " + r.doc_no, true);
        ta.value = ""; grow(); clearAtt();
      } else await api(`/office/threads/${S.ofc}/messages`, "POST", {body: text, reply_to: reply || undefined, urgent});
      if (temp) OF.data.messages = OF.data.messages.filter(m => m !== temp);
      await ofPoll("bottom");
    } catch (x) {
      if (temp) { OF.data.messages = OF.data.messages.filter(m => m !== temp); $("#of_msgs").innerHTML = ofMsgsHtml(OF.data); if (!ta.value) { ta.value = text; grow(); ready(); } }
      ofToast(x.message);
    } finally { f.removeAttribute("aria-busy"); send.disabled = false; send.classList.remove("busy"); if (fine) ta.focus(); }
  };
  ready();
}
async function ofOlder() {
  if (OF.loadingOlder || !OF.data) return; const more = $("#of_more"); if (!more || more.hidden) return;
  const first = ofAll().find(m => !m.pending); if (!first) return;
  OF.loadingOlder = true;
  try {
    const j = await api(`/office/threads/${S.ofc}/messages?before=${first.id}&peek=1`), box = ofBox(), h = box.scrollHeight;
    OF.older = j.messages.concat(OF.older || []); $("#of_msgs").innerHTML = ofMsgsHtml(OF.data);
    box.scrollTop = box.scrollHeight - h + box.scrollTop; more.hidden = !j.more;
  } catch (_) {} finally { OF.loadingOlder = false; }
}

// ---------- the list ----------
async function ofChats() {
  const j = await api("/office/threads" + (OF.all ? "?all=1&archived=1" : ""));
  OF.threads = j.threads;
  const row = x => `<li data-name="${esc((x.kind === "admins" ? t("Admins") : x.name).toLowerCase())}"><button type="button" class="wrowc${x.unread ? " un" : ""}" data-do="ofOpen" data-id="${x.id}" aria-current="${x.id === S.ofc}">`
    + `${ofAv(x.name, x.id, x.kind)}<span class="wmid"><span class="wtop"><b dir="auto">${esc(x.kind === "admins" ? t("Admins") : x.name)}</b><time>${esc(ofListTime(x.last_at))}</time></span>`
    + `<span class="wbot"><span class="wprev" dir="auto">${x.archived ? esc(t("Closed")) + " · " : ""}${!x.member ? esc(t("not a member")) + " · " : ""}${esc(x.preview || (x.kind === "group" ? x.members.join(", ") : ""))}</span>`
    + `${x.muted ? `<span class="wmuted">${ofIcon("mute")}<span class="sr-only">${esc(t("Muted"))}</span></span>` : ""}${x.unread ? `<span class="wcnt" aria-label="${x.unread} ${esc(t("unread"))}">${x.unread}</span>` : ""}</span></span></button></li>`;
  mount(() => {
    const a = $("#of_all"); if (a) a.onchange = () => { OF.all = a.checked; render(); };
    const q = $("#of_q"); if (q) q.oninput = () => { const v = q.value.trim().toLowerCase(); document.querySelectorAll(".wchats li[data-name]").forEach(li => { li.hidden = !!v && !li.dataset.name.includes(v) && !li.textContent.toLowerCase().includes(v); }); };
  });
  const side = `<section class="wside" aria-label="${esc(t("Chats"))}"><div class="wlhead"><label class="wsearch"><span class="sr-only">${esc(t("Search chats"))}</span><input type="search" id="of_q" placeholder="${esc(t("Search chats"))}"></label>`
    + `<button type="button" class="btn sm wnewd" data-do="ofNewChat">${esc(t(j.can_create ? "New chat" : "Message an admin"))}</button></div>`
    + (j.is_super ? `<label class="inl wall"><input type="checkbox" id="of_all" ${OF.all ? "checked" : ""}> ${esc(t("Show every conversation (superadmin)"))}</label>` : "")
    + `<ul class="wchats">${j.threads.map(row).join("") || `<li class="hint wnone">${esc(t("No conversations yet."))}</li>`}</ul>`
    + `<button type="button" class="wfab" data-do="ofNewChat" aria-label="${esc(t(j.can_create ? "New chat" : "Message an admin"))}">${ofIcon("plus")}</button></section>`;
  return `<div class="wapp${S.ofc ? " has" : ""}">${side}${await ofChatPane()}</div>`;
}
DO.ofOpen = d => { if (+d.id === S.ofc) return false; go({ofc: +d.id}); return false; };
DO.ofBack = () => { navBack({ofc: null}); return false; };
const ofPersonBoxes = (ps, skip = []) => ps.filter(p => p.id !== S.user.id && !skip.includes(p.id)).map(p => ({id: "p" + p.id, type: "checkbox", label: p.full_name + " · " + t(p.role === "admin" ? (p.is_super ? "Superadmin" : "admin") : "teacher")}));
const ofChosen = v => Object.keys(v).filter(k => /^p\d+$/.test(k) && v[k]).map(k => +k.slice(1));
DO.ofNewChat = async () => {
  const ps = await ofPeople();
  const open = id => { OF.tab = "chats"; go({ofc: id}); return false; };
  if (S.user.role !== "admin") {
    const v = await ui.form(t("Message an admin"), [{id: "who", label: t("Admin"), type: "select", required: true, options: [["", "—"], ...ps.map(p => [String(p.id), p.full_name])]}], {okText: t("Open chat")});
    if (!v || !v.who) return false;
    return open((await api("/office/threads", "POST", {kind: "direct", member_ids: [+v.who]})).id);
  }
  const kind = await ui.form(t("New chat"), [{id: "kind", label: t("Kind"), type: "select", options: [["direct", t("Direct chat with one person")], ["group", t("Group chat (several people, with a name)")]]}], {okText: t("Next")});
  if (!kind) return false;
  if (kind.kind === "direct") {
    const v = await ui.form(t("Direct chat"), [{id: "who", label: t("Person"), type: "select", required: true, options: [["", "—"], ...ps.filter(p => p.id !== S.user.id).map(p => [String(p.id), p.full_name + " · " + t(p.role)])]}], {okText: t("Open chat")});
    if (!v || !v.who) return false;
    return open((await api("/office/threads", "POST", {kind: "direct", member_ids: [+v.who]})).id);
  }
  const v = await ui.form(t("New group chat"), [{id: "title", label: t("Group name"), required: true, maxlength: 80}, ...ofPersonBoxes(ps)],
    {okText: t("Create"), hint: t("Tick the admins and teachers to add. You can add more people later."), validate: x => ofChosen(x).length ? null : t("Tick at least one person")});
  if (!v) return false;
  return open((await api("/office/threads", "POST", {kind: "group", title: v.title, member_ids: ofChosen(v)})).id);
};

/* ---------------- documents ---------------- */
DO.ofDocView = async d => { await viewFile(`/office/docs/${d.id}/file`, d.name); return false; };
DO.ofDocGet = async d => { await download(`/office/docs/${d.id}/file?download=1`, d.name); return false; };
DO.ofDocRename = async d => { const v = await ui.ask(t("Rename document"), {label: t("Document name"), required: true, value: d.title, maxlength: 120}); if (v == null) return false; await api(`/office/docs/${d.id}`, "PATCH", {title: v}); flash(t("saved"), true); };
DO.ofDocDel = async d => { if (!await ui.confirm(t("Delete this document? The file is removed for everyone. Its number, name and history stay in the record."), {danger: true, details: [d.name]})) return false; await api(`/office/docs/${d.id}`, "DELETE"); };
DO.ofDocInfo = async d => {
  const j = await api(`/office/docs/${d.id}`), x = j.doc;
  const rows = j.history.map(h => `<li>${ofTime(h.at)} · <b>${esc(h.full_name || "")}</b> · ${esc(h.detail || "")}</li>`).join("");
  await ui.show(x.doc_no + " · " + x.title, `<p><b>${esc(t("File"))}:</b> <bdi>${esc(x.file_name)}</bdi> · ${ofSize(x.size_bytes)}<br><b>${esc(t("Sent by"))}:</b> ${esc(x.uploader || "")} · ${ofTime(x.created_at)}<br><b>${esc(t("Where"))}:</b> ${esc(x.where)}<br><b>${esc(t("Opened"))}:</b> ${x.opens}</p>`
    + (rows ? `<h3>${esc(t("History"))}</h3><ul class="plain">${rows}</ul>` : ""));
  return false;
};
DO.ofDocUpload = async () => {
  const v = await ui.form(t("Add a document to Files"), [{id: "file", label: t("File"), type: "file", accept: OF_ACCEPT, required: true}, {id: "title", label: t("Document name (required)"), required: true, maxlength: 120}], {okText: t("Save")});
  if (!v) return false;
  const fd = new FormData(); fd.append("file", v.file); fd.append("title", v.title);
  const r = await apiForm("/office/docs", fd); flash(t("Saved as") + " " + r.doc_no, true);
};
async function ofFiles() {
  const q = new URLSearchParams(); if (OF.fq) q.set("q", OF.fq); if (OF.fthread) q.set("thread_id", OF.fthread); if (OF.ffrom) q.set("from", OF.ffrom); if (OF.fto) q.set("to", OF.fto); if (OF.fdel) q.set("deleted", "1");
  const j = await api("/office/docs" + (q.toString() ? "?" + q : ""));
  mount(() => { const f = $("#off_f"); if (f) f.onsubmit = e => { e.preventDefault(); OF.fq = val("off_q"); OF.ffrom = val("off_from"); OF.fto = val("off_to"); const dl = $("#off_del"); OF.fdel = !!(dl && dl.checked); render(); }; });
  const row = x => `<tr><td data-label="${esc(t("No."))}"><bdi class="ofno">${esc(x.doc_no)}</bdi></td><td data-label="${esc(t("Name"))}"><b dir="auto">${esc(x.title)}</b>${x.deleted_at ? " " + tag(t("deleted")) : ""}<br><span class="hint"><bdi>${esc(x.file_name)}</bdi> · ${ofSize(x.size_bytes)}</span></td>`
    + `<td data-label="${esc(t("Where"))}" dir="auto">${esc(x.where)}</td><td data-label="${esc(t("Sent by"))}">${esc(x.uploader || "")}<br><span class="hint">${ofTime(x.created_at)}</span></td><td data-label="${esc(t("Opened"))}">${x.opens}</td>`
    + `<td><div class="rowflex">${x.deleted_at ? "" : `<button type="button" class="btn sm" data-do="ofDocView" data-id="${x.id}" data-name="${esc(ofDocName(x))}">${esc(t("View"))}</button><button type="button" class="btn sm alt" data-do="ofDocGet" data-id="${x.id}" data-name="${esc(ofDocName(x))}">${esc(t("download"))}</button>`}`
    + `<button type="button" class="btn sm alt" data-do="ofDocInfo" data-id="${x.id}">${esc(t("Details"))}</button>${x.can_rename ? `<button type="button" class="btn sm alt" data-do="ofDocRename" data-id="${x.id}" data-title="${esc(x.title)}">${esc(t("Rename"))}</button>` : ""}`
    + `${x.can_delete ? `<button type="button" class="btn sm danger" data-do="ofDocDel" data-id="${x.id}" data-name="${esc(ofDocName(x))}">${esc(t("delete"))}</button>` : ""}</div></td></tr>`;
  return `<div class="panel"><p class="hint">${esc(t(S.user.role === "admin" ? "Every document sent in an Office chat or on a task is kept here with its number and name. Every admin can see this list; each view and download is recorded." : "Documents from your Office chats and tasks."))}</p>
    ${OF.fthread ? `<p class="rowflex m0">${tag(t("Only this chat") + ": " + (OF.fthreadName || ""))} <button type="button" class="btn sm alt" data-do="ofFAll">${esc(t("Show all documents"))}</button></p>` : ""}
    <form id="off_f" class="rowflex"><label>${esc(t("search"))}<input id="off_q" value="${esc(OF.fq)}" placeholder="${esc(t("Number, name or file name"))}"></label><label>${esc(t("From"))}<input id="off_from" type="date" value="${esc(OF.ffrom)}"></label><label>${esc(t("To"))}<input id="off_to" type="date" value="${esc(OF.fto)}"></label>
    ${j.is_super ? `<label class="inl"><input type="checkbox" id="off_del" ${OF.fdel ? "checked" : ""}> ${esc(t("Show deleted"))}</label>` : ""}<button class="btn alt">${esc(t("search"))}</button>${j.can_upload ? `<button type="button" class="btn" data-do="ofDocUpload">${esc(t("Add a document"))}</button>` : ""}</form></div>
    <div class="panel"><div class="scrollx"><table class="tbl"><caption class="sr-only">${esc(t("Office documents"))}</caption><thead><tr><th scope="col">${esc(t("No."))}</th><th scope="col">${esc(t("Name"))}</th><th scope="col">${esc(t("Where"))}</th><th scope="col">${esc(t("Sent by"))}</th><th scope="col">${esc(t("Opened"))}</th><th scope="col"><span class="sr-only">${esc(t("Actions"))}</span></th></tr></thead>
    <tbody>${j.docs.map(row).join("") || `<tr><td colspan="6">${esc(t("No documents yet."))}</td></tr>`}</tbody></table></div><p class="hint">${j.docs.length} ${esc(t("documents"))}</p></div>`;
}

DO.ofFAll = () => { OF.fthread = null; OF.fthreadName = null; };

/* ---------------- tasks ---------------- */
function ofTaskCard(x) {
  return `<button type="button" class="oftask${x.overdue ? " od" : ""}" data-do="ofOpenTask" data-id="${x.id}"><b><bdi>${esc(x.task_no)}</bdi> · <span dir="auto">${esc(x.title)}</span></b> ${ofStatus(x.status)} ${ofPrio(x.priority)}${x.urgent ? " " + tag(t("URGENT"), "warn") : ""}${x.kind === "request" ? " " + tag(t("Approval request")) : ""}
    <br><span class="hint">${x.kind === "request" ? esc(t("From")) + " " + esc(x.creator) : esc(t("For")) + " " + esc(x.assignee || "") + " · " + esc(t("from")) + " " + esc(x.creator)}${x.due_date ? " · " + esc(t("due")) + " " + esc(x.due_date) : ""}${x.overdue ? " · " + esc(t("overdue")) : ""}${x.docs ? " · 📎 " + x.docs : ""}${x.comments ? " · 💬 " + x.comments : ""}</span></button>`;
}
async function ofTaskDetail() {
  let j; try { j = await api(`/office/tasks/${OF.task}`); } catch (x) { OF.task = null; return `<div class="panel"><p class="msg err">${esc(x.message)}</p></div>`; }
  const k = j.task;
  mount(() => {
    const f = $("#oft_f"), fi = $("#oft_file"), nm = $("#oft_docname"), nw = $("#oft_docwrap");
    if (!f) return;
    fi.onchange = () => { const file = fi.files[0]; nw.hidden = !file; if (file && !nm.value) nm.value = ofStem(file.name); };
    f.onsubmit = async e => {
      e.preventDefault(); const b = f.querySelector("button[type=submit]"), file = fi.files[0], text = $("#oft_text").value;
      if (file && !nm.value.trim()) { showErr(f, t("Give the document a name, so it can be found later in Office → Files")); return; }
      busy(b, true);
      try {
        if (file) { const fd = new FormData(); fd.append("body", text); fd.append("file", file); fd.append("doc_title", nm.value.trim()); const r = await apiForm(`/office/tasks/${k.id}/comments`, fd); flash(t("Saved in Office → Files as") + " " + r.doc_no, true); }
        else { await api(`/office/tasks/${k.id}/comments`, "POST", {body: text}); flash(t("saved"), true); }
        render();
      } catch (x) { showErr(f, x.message); } finally { busy(b, false); }
    };
  });
  const btns = [k.can_start ? `<button type="button" class="btn" data-do="ofStep" data-to="in_progress">${esc(t("Start"))}</button>` : "",
    k.can_submit ? `<button type="button" class="btn" data-do="ofStep" data-to="submitted">${esc(t("Finished: send for approval"))}</button>` : "",
    k.can_done ? `<button type="button" class="btn" data-do="ofStep" data-to="done">${esc(t("Mark done"))}</button>` : "",
    k.can_decide ? `<button type="button" class="btn" data-do="ofDecide" data-id="${k.id}" data-d="approve">${esc(t("Approve"))}</button>${k.kind === "task" ? `<button type="button" class="btn alt" data-do="ofDecide" data-id="${k.id}" data-d="return">${esc(t("Send back"))}</button>` : ""}<button type="button" class="btn danger" data-do="ofDecide" data-id="${k.id}" data-d="reject">${esc(t("Decline"))}</button>` : "",
    k.can_edit ? `<button type="button" class="btn alt" data-do="ofTaskEdit">${esc(t("edit"))}</button>` : "",
    k.can_cancel ? `<button type="button" class="btn alt" data-do="ofStep" data-to="cancelled">${esc(t("Cancel task"))}</button>` : "",
    k.can_reopen ? `<button type="button" class="btn alt" data-do="ofStep" data-to="open">${esc(t("Reopen"))}</button>` : ""].join("");
  const ev = j.events.map(e => e.kind === "status" ? `<li><span class="hint">${ofTime(e.at)}</span> <b>${esc(e.who || "")}</b> · <span dir="auto">${esc(e.note || "")}</span></li>` : `<li><span class="hint">${ofTime(e.at)}</span> <b>${esc(e.who || "")}</b> · ${esc(t({created: "created it", comment: "commented", document: "added a document", status: "updated", assigned: "reassigned", edited: "changed it", submitted: "sent it for approval", approved: "approved", returned: "sent it back", rejected: "declined", cancelled: "cancelled"}[e.kind] || e.kind))}`
    + `${e.note ? `<div dir="auto" class="pre">${ofLinks(e.note)}</div>` : ""}${ofDoc(e.doc)}</li>`).join("");
  return `<div class="panel"><p class="m0"><button type="button" class="btn sm alt" data-do="ofTaskBack">${esc(t("back"))}</button></p>
    <h2 dir="auto"><bdi>${esc(k.task_no)}</bdi> · ${esc(k.title)}</h2><p>${ofStatus(k.status)} ${ofPrio(k.priority)} ${k.kind === "request" ? tag(t("Approval request")) : ""} ${k.overdue ? tag(t("overdue"), "warn") : ""}</p>
    <p class="hint">${k.kind === "request" ? esc(t("Asked by")) + " " + esc(k.creator) + " · " + esc(t("for the superadmin to approve")) : esc(t("For")) + " <b>" + esc(k.assignee || "") + "</b> · " + esc(t("given by")) + " " + esc(k.creator)}
    ${k.due_date ? " · " + esc(t("due")) + " " + esc(k.due_date) : ""} · ${k.needs_approval ? esc(t("needs the superadmin's approval")) : esc(t("no approval needed"))}${k.decider ? " · " + esc(t("decided by")) + " " + esc(k.decider) : ""}</p>
    ${k.description ? `<div class="pre" dir="auto">${ofLinks(k.description)}</div>` : ""}${k.decision_note ? `<p class="msg ${k.status === "approved" ? "ok" : "err"}">${esc(k.decision_note)}</p>` : ""}
    <div class="rowflex">${btns}</div></div>
    <div class="panel"><h3>${esc(t("History"))}</h3><ul class="oftl">${ev}</ul>
    <form id="oft_f" class="srf"><label>${esc(t("Comment"))}<textarea id="oft_text" rows="2" maxlength="4000" dir="auto"></textarea></label>
    <div class="rowflex"><label class="inl">${esc(t("Attach a document"))} <input id="oft_file" type="file" accept="${OF_ACCEPT}"></label><button type="submit" class="btn">${esc(t("Add"))}</button></div>
    <div id="oft_docwrap" hidden><label>${esc(t("Document name (required)"))}<input id="oft_docname" maxlength="120" dir="auto"></label><p class="hint m0">${esc(t("The document is saved in Office → Files with a number, so it can be found, viewed and downloaded later."))}</p></div></form></div>`;
}
async function ofTasks(approvals) {
  if (OF.task) return ofTaskDetail();
  const admin = S.user.role === "admin", v = approvals ? "approvals" : (OF.tv || (admin ? "all" : "mine"));
  const q = new URLSearchParams({view: v}); if (!approvals && OF.ts) q.set("status", OF.ts); if (OF.tq) q.set("q", OF.tq);
  const j = await api("/office/tasks?" + q);
  mount(() => {
    const f = $("#oft_filter"); if (!f) return;
    f.onsubmit = e => { e.preventDefault(); OF.tq = val("oft_q"); render(); };
    const sv = $("#oft_view"); if (sv) { sv.value = v; sv.onchange = () => { OF.tv = sv.value; render(); }; }
    const ss = $("#oft_status"); if (ss) { ss.value = OF.ts; ss.onchange = () => { OF.ts = ss.value; render(); }; }
  });
  const filters = approvals ? "" : `<form id="oft_filter" class="rowflex">${admin ? field("oft_view", "Show", "", [["all", t("All tasks")], ["mine", t("Given to me")], ["created", t("Given by me")], ["approvals", t("Waiting for approval")]]) : ""}
    ${field("oft_status", "Status", "", [["active", t("Not finished")], ["", t("All")], ["closed", t("Finished")], ["submitted", t("Waiting for approval")], ["returned", t("Sent back")], ["approved", t("Approved")], ["done", t("Done")], ["cancelled", t("Cancelled")], ["rejected", t("Declined")]])}
    <label>${esc(t("search"))}<input id="oft_q" value="${esc(OF.tq)}"></label><button class="btn alt">${esc(t("search"))}</button></form>`;
  const top = admin && !approvals ? `<div class="rowflex"><button type="button" class="btn" data-do="ofNewTask">${esc(t("New task"))}</button><button type="button" class="btn alt" data-do="ofNewRequest">${esc(t("Ask the superadmin to approve something"))}</button></div>` : "";
  const intro = approvals ? `<p class="hint">${esc(t("Tasks finished and requests sent to you. Approve, send back with a note, or decline."))}</p>` : "";
  const list = j.tasks.map(x => approvals ? `<div>${ofTaskCard(x)}<div class="rowflex"><button type="button" class="btn sm" data-do="ofDecide" data-id="${x.id}" data-d="approve">${esc(t("Approve"))}</button>${x.kind === "task" ? `<button type="button" class="btn sm alt" data-do="ofDecide" data-id="${x.id}" data-d="return">${esc(t("Send back"))}</button>` : ""}<button type="button" class="btn sm danger" data-do="ofDecide" data-id="${x.id}" data-d="reject">${esc(t("Decline"))}</button></div></div>` : ofTaskCard(x)).join("");
  return `<div class="panel">${top}${intro}${filters}</div><div class="panel">${list || `<p class="hint">${esc(t(approvals ? "Nothing is waiting for your approval." : "No tasks here."))}</p>`}</div>`;
}
const ofTaskFields = async (k = {}) => {
  const ps = await ofPeople();
  return [{id: "title", label: t("Title"), required: true, maxlength: 160, value: k.title || ""}, {id: "description", label: t("Details"), type: "textarea", rows: 4, value: k.description || ""},
    ...(k.kind === "request" ? [] : [{id: "assigned_to", label: t("Who will do it"), type: "select", required: true, value: k.assigned_to ? String(k.assigned_to) : "", options: [["", "—"], ...ps.map(p => [String(p.id), p.full_name + " · " + t(p.role)])]}]),
    {id: "priority", label: t("Priority"), type: "select", value: k.priority || "normal", options: [["normal", t("Normal")], ["high", t("High")], ["urgent", t("Urgent")], ["low", t("Low")]]},
    {id: "due_date", label: t("Due date"), type: "date", value: k.due_date || ""},
    ...(k.kind === "request" ? [] : [{id: "needs_approval", label: t("Needs the superadmin's approval when finished"), type: "checkbox", value: k.needs_approval !== false}]),
    ...(OF.canUrgent && !k.id ? [{id: "urgent", label: t("Send as an urgent alert (stays on screen, vibrates)"), type: "checkbox", value: false}] : [])];
};
DO.ofNewTask = async d => {
  const v = await ui.form(t("New task"), await ofTaskFields(), {okText: t("Create")});
  if (!v) return false;
  const r = await api("/office/tasks", "POST", {...v, kind: "task", thread_id: d && d.thread ? +d.thread : undefined}); flash(t("Task created:") + " " + r.task_no, true);
  if (!(d && d.thread)) { OF.tab = "tasks"; OF.task = r.id; }
};
DO.ofNewRequest = async () => {
  const v = await ui.form(t("Ask the superadmin to approve"), await ofTaskFields({kind: "request"}), {okText: t("Send"), hint: t("For example a purchase, a payment, a schedule change. The superadmin is notified at once.")});
  if (!v) return false; const r = await api("/office/tasks", "POST", {...v, kind: "request"}); flash(t("Sent for approval:") + " " + r.task_no, true); OF.tab = "tasks"; OF.task = r.id;
};
DO.ofOpenTask = d => { OF.tab = "tasks"; OF.task = +d.id; render(); return false; };
DO.ofTaskBack = () => { OF.task = null; render(); return false; };
DO.ofTaskEdit = async () => {
  const k = (await api(`/office/tasks/${OF.task}`)).task;
  const v = await ui.form(t("edit") + " " + k.task_no, await ofTaskFields(k), {okText: t("Save")}); if (!v) return false; delete v.urgent;
  await api(`/office/tasks/${OF.task}`, "PATCH", v); flash(t("saved"), true);
};
DO.ofStep = async d => {
  const to = d.to; let note = "";
  if (to === "cancelled") { note = await ui.ask(t("Cancel task"), {label: t("Why is it cancelled?"), required: true, multiline: true}); if (note == null) return false; }
  else if (to === "submitted") { note = await ui.ask(t("Send for approval"), {label: t("Note for the superadmin (optional)"), multiline: true}); if (note == null) return false; }
  await api(`/office/tasks/${OF.task}/status`, "POST", {status: to, note}); flash(t("saved"), true);
};
DO.ofDecide = async d => {
  const dec = d.d; let note = "";
  if (dec === "approve") { note = await ui.ask(t("Approve"), {label: t("Note (optional)"), multiline: true, okText: t("Approve")}); if (note == null) return false; }
  else { note = await ui.ask(t(dec === "return" ? "Send back" : "Decline"), {label: t("Say why (the person sees this)"), required: true, multiline: true, okText: t(dec === "return" ? "Send back" : "Decline"), danger: dec === "reject"}); if (note == null) return false; }
  await api(`/office/tasks/${d.id}/decide`, "POST", {decision: dec, note}); flash(t(dec === "approve" ? "Approved." : dec === "return" ? "Sent back." : "Declined."), true); staleBadges();
};

/* ---------------- urgent alert senders (superadmin) ---------------- */
async function ofUrgent() {
  const j = await api("/office/urgent-senders");
  const row = p => `<div class="cl"><div><b>${esc(p.full_name)}</b> · ${esc(t(p.is_super ? "Superadmin" : p.role))} ${p.allowed ? tag(t("Can send urgent alerts"), "ok") : ""}</div>`
    + (p.is_super ? `<span class="hint">${esc(t("always"))}</span>` : `<button type="button" class="btn sm${p.allowed ? " alt" : ""}" data-do="ofUrgentSet" data-id="${p.id}" data-on="${p.allowed ? 0 : 1}" data-name="${esc(p.full_name)}">${esc(t(p.allowed ? "Stop" : "Allow"))}</button>`) + `</div>`;
  return `<div class="panel"><h2>${esc(t("Who can send urgent alerts"))}</h2><p class="hint">${esc(t("An urgent alert is a pop-up that stays on screen until it is tapped, vibrates, and reaches everyone in the conversation even if they muted it. It goes through Do Not Disturb on phones where the person let the portal through. Allow only the people who really need it."))}</p>${j.people.map(row).join("") || `<p>${esc(t("empty"))}</p>`}</div>`;
}
DO.ofUrgentSet = async d => {
  if (d.on === "1" && !await ui.confirm(t("Let this person send urgent alerts?"), {okText: t("Allow"), details: [d.name || ""]})) return false;
  await api("/office/urgent-senders", "POST", {user_id: +d.id, allowed: d.on === "1"}); flash(t("saved"), true);
};

/* ---------------- notes (v0.8.76, admins) ----------------
   Cards like sticky notes. Private (🔒 only me) or shared with every admin (👥). Lines "[ ] ..." become tick boxes on the card.
   Done / Reopen; pin; colour; due date (reminded on the day by the daily reminder run). OF.nst = open|done|all, OF.nsc = all|mine|shared. */
const OF_NCOL = [["plain", "White"], ["yellow", "Yellow"], ["green", "Green"], ["blue", "Blue"], ["pink", "Pink"], ["purple", "Purple"]];
function ofNoteBody(n) {
  if (!n.body) return "";
  let k = -1;
  return n.body.split("\n").map(l => {
    const m = l.match(/^\s*\[( |x|X)\]\s(.*)$/);
    if (!m) return `<span>${ofLinks(l)}</span>`;
    k++; const on = m[1] !== " ";
    return `<label class="ck${on ? " on" : ""}"><input type="checkbox" data-note="${n.id}" data-item="${k}" ${on ? "checked" : ""}><span dir="auto">${ofLinks(m[2])}</span></label>`;
  }).join("\n").replace(/\n(?=<label)|(<\/label>)\n/g, "$1");
}
function ofNoteCard(n) {
  const due = n.due_date ? `<span class="ofchip${n.overdue ? " late" : n.due_today ? " today" : ""}">📅 ${esc(n.overdue ? t("Overdue") + " · " : n.due_today ? t("Today") + " · " : "")}${esc(n.due_date)}</span>` : "";
  const prog = n.checks ? `<span class="ofchip ofprog">☑ ${n.checked}/${n.checks}</span>` : "";
  const who = n.mine ? (n.updated_by && n.updated_by !== n.created_by && n.editor ? t("edited by") + " " + n.editor : "") : t("by") + " " + n.writer + (n.updated_by && n.updated_by !== n.created_by && n.editor ? " · " + t("edited by") + " " + n.editor : "");
  return `<article class="ofn c-${esc(n.color)}${n.status === "done" ? " done" : ""}" id="ofn${n.id}">
    <button type="button" class="ofnpin" data-do="ofNotePin" data-id="${n.id}" data-on="${n.pinned ? 0 : 1}" aria-pressed="${n.pinned}" aria-label="${esc(t(n.pinned ? "Unpin" : "Pin"))}">📌</button>
    ${n.title ? `<h3 class="ofnt" dir="auto">${esc(n.title)}</h3>` : `<div class="ofnt"></div>`}
    <div class="ofnb" dir="auto">${ofNoteBody(n)}</div>
    <div class="ofnm">${due}${prog}<span class="ofchip">${n.shared ? "👥 " + esc(t("Shared with admins")) : "🔒 " + esc(t("Only me"))}</span>
      ${n.status === "done" ? `<span class="ofchip">✓ ${esc(t("Done"))}${n.doner ? " · " + esc(n.doner) : ""}</span>` : ""}
      <span>${esc(who)}${who ? " · " : ""}${ofTime(n.updated_at || n.created_at)}</span></div>
    <div class="ofna"><button type="button" data-do="ofNoteDone" data-id="${n.id}" data-to="${n.status === "done" ? "open" : "done"}">${esc(t(n.status === "done" ? "Reopen" : "Mark done"))}</button>
      <button type="button" data-do="ofNoteEdit" data-id="${n.id}">${esc(t("edit"))}</button>
      ${n.can_delete ? `<button type="button" class="dg" data-do="ofNoteDel" data-id="${n.id}">${esc(t("delete"))}</button>` : ""}</div></article>`;
}
async function ofNotes() {
  const q = new URLSearchParams({status: OF.nst || "open", scope: OF.nsc || "all"}); if (OF.nq) q.set("q", OF.nq);
  const j = await api("/office/notes?" + q); OF.notes = j.notes;
  mount(() => {
    document.querySelectorAll(".ofnb input[type=checkbox][data-note]").forEach(cb => cb.onchange = async () => {
      cb.disabled = true;
      try {
        await api(`/office/notes/${cb.dataset.note}/check`, "POST", {item: +cb.dataset.item, done: cb.checked}); cb.closest(".ck").classList.toggle("on", cb.checked);
        const card = cb.closest(".ofn"), all = card.querySelectorAll(".ck input"), pr = card.querySelector(".ofprog");
        if (pr) pr.textContent = `☑ ${[...all].filter(x => x.checked).length}/${all.length}`;
      }
      catch (x) { cb.checked = !cb.checked; flash(x.message); render(); } finally { cb.disabled = false; }
    });
    const f = $("#ofn_f"); if (f) f.onsubmit = e => { e.preventDefault(); OF.nq = val("ofn_q"); render(); };
    const sc = $("#ofn_sc"); if (sc) { sc.value = OF.nsc || "all"; sc.onchange = () => { OF.nsc = sc.value; render(); }; }
    if (OF.noteHL) { const el = document.getElementById("ofn" + OF.noteHL); OF.noteHL = null; if (el) { el.scrollIntoView({block: "center"}); el.classList.add("hl"); setTimeout(() => el.classList.remove("hl"), 2500); } }
  });
  const st = OF.nst || "open", c = j.counts;
  const seg = [["open", t("Open") + ` (${c.open})`], ["done", t("Done") + ` (${c.done})`], ["all", t("All")]].map(([k, l]) => `<button type="button" data-do="ofNoteSt" data-k="${k}" aria-pressed="${st === k}">${esc(l)}</button>`).join("");
  return `<button type="button" class="ofquick" data-do="ofNoteNew">✎ ${esc(t("Take a note…"))}</button>
    <div class="panel"><form id="ofn_f" class="rowflex"><span class="ofseg" role="group" aria-label="${esc(t("Status"))}">${seg}</span>
      ${field("ofn_sc", "Show", "", [["all", t("All my notes and shared notes")], ["mine", t("Only my private notes")], ["shared", t("Only shared notes")]])}
      <label>${esc(t("search"))}<input id="ofn_q" type="search" value="${esc(OF.nq || "")}"></label><button class="btn alt">${esc(t("search"))}</button></form>
      ${c.due ? `<p class="msg err m0">📅 ${c.due} ${esc(t(c.due === 1 ? "note is due today or overdue" : "notes are due today or overdue"))}</p>` : ""}
      <p class="hint m0">${esc(t("🔒 Private notes are seen only by you. 👥 Shared notes are seen and edited by every admin, and changes to them are in the activity log. Start a line with [ ] to make a checklist."))}</p></div>
    <div class="ofnotes">${j.notes.map(ofNoteCard).join("") || `<p class="hint">${esc(t(st === "done" ? "No finished notes." : "No notes yet. Tap “Take a note…” to write one."))}</p>`}</div>`;
}
const ofNoteFields = (n = {}) => [{id: "title", label: t("Title"), maxlength: 160, value: n.title || ""},
  {id: "body", label: t("Note"), type: "textarea", rows: 8, value: n.body || "", hint: t("Start a line with [ ] to make a checklist item, for example: [ ] Call the printer")},
  ...(n.id && !n.mine ? [] : [{id: "shared", label: t("Who can see it"), type: "select", value: n.shared ? "1" : "0", options: [["0", t("🔒 Only me")], ["1", t("👥 All admins (shared)")]]}]),
  {id: "color", label: t("Colour"), type: "select", value: n.color || "plain", options: OF_NCOL.map(([k, l]) => [k, t(l)])},
  {id: "due_date", label: t("Due date (optional)"), type: "date", value: n.due_date || ""},
  {id: "remind", label: t("Remind me on the due date"), type: "checkbox", value: n.remind !== false},
  {id: "pinned", label: t("Pin to the top"), type: "checkbox", value: !!n.pinned}];
const ofNoteOk = v => (v.title || "").trim() || (v.body || "").trim() ? null : t("Write a title or some text");
DO.ofNoteNew = async () => {
  const v = await ui.form(t("New note"), ofNoteFields(), {okText: t("Save"), validate: ofNoteOk}); if (!v) return false;
  await api("/office/notes", "POST", v); flash(t("saved"), true); if ((OF.nst || "open") === "done") OF.nst = "open";
};
DO.ofNoteEdit = async d => {
  const n = (OF.notes || []).find(x => x.id === +d.id); if (!n) return false;
  const v = await ui.form(t("Edit note"), ofNoteFields(n), {okText: t("Save"), validate: ofNoteOk}); if (!v) return false;
  await api(`/office/notes/${n.id}`, "PATCH", v); flash(t("saved"), true);
};
DO.ofNoteDone = async d => { await api(`/office/notes/${d.id}`, "PATCH", {status: d.to}); flash(t(d.to === "done" ? "Marked done." : "Reopened."), true); };
DO.ofNotePin = async d => { await api(`/office/notes/${d.id}`, "PATCH", {pinned: d.on === "1"}); };
DO.ofNoteSt = d => { OF.nst = d.k; };
DO.ofNoteDel = async d => {
  const n = (OF.notes || []).find(x => x.id === +d.id);
  if (!await ui.confirm(t(n && n.shared ? "Delete this shared note for every admin?" : "Delete this note?"), {danger: true, okText: t("delete"), details: [n ? (n.title || (n.body || "").slice(0, 80)) : ""]})) return false;
  await api(`/office/notes/${d.id}`, "DELETE"); flash(t("deleted"), true);
};

/* ---------------- activity ---------------- */
async function ofActivity() {
  const j = await api("/office/activity?limit=300");
  const words = a => t(({office_task_create: "gave a task", office_request_create: "asked for approval", office_task_start: "started a task", office_task_submit: "sent a task for approval",
    office_task_done: "finished a task", office_task_cancel: "cancelled a task", office_task_reopen: "reopened a task", office_task_approved: "approved", office_task_returned: "sent back",
    office_task_rejected: "declined", office_task_edit: "changed a task", office_task_comment: "commented on a task", office_doc_add: "added a document", office_doc_open: "opened a document",
    office_doc_rename: "renamed a document", office_doc_delete: "deleted a document", office_group_create: "made a group", office_group_rename: "renamed a group", office_group_archive: "closed a group",
    office_group_unarchive: "reopened a group", office_member_add: "added people", office_member_remove: "removed someone", office_chat_start: "started a direct chat", office_message_remove: "removed a message", office_urgent_message: "sent an urgent alert", office_urgent_task: "gave an urgent task",
    office_urgent_allow: "allowed urgent alerts for", office_urgent_disallow: "stopped urgent alerts for",
    office_note_add: "wrote a shared note", office_note_edit: "changed a shared note", office_note_done: "marked a shared note done", office_note_reopen: "reopened a shared note",
    office_note_share: "shared a note", office_note_unshare: "made a note private", office_note_check: "ticked a checklist item", office_note_delete: "deleted a shared note"})[a] || a);
  const rows = j.items.map(x => `<tr><td data-label="${esc(t("When"))}">${ofTime(x.at)}</td><td data-label="${esc(t("Who"))}">${esc(x.who || "")}</td><td data-label="${esc(t("What"))}">${esc(words(x.action))}</td>`
    + `<td data-label="${esc(t("Details"))}" dir="auto">${esc(x.detail || "")}${x.old_value || x.new_value ? ` <span class="hint">${esc(x.old_value || "")} → ${esc(x.new_value || "")}</span>` : ""}</td></tr>`).join("");
  return `<div class="panel"><p class="hint">${esc(t("Everything done in the Office: tasks, approvals, documents (including who opened them) and conversations. The full record is also in the Activity log."))}</p>
    <div class="scrollx"><table class="tbl"><caption class="sr-only">${esc(t("Office activity"))}</caption><thead><tr><th scope="col">${esc(t("When"))}</th><th scope="col">${esc(t("Who"))}</th><th scope="col">${esc(t("What"))}</th><th scope="col">${esc(t("Details"))}</th></tr></thead>
    <tbody>${rows || `<tr><td colspan="4">${esc(t("Nothing yet."))}</td></tr>`}</tbody></table></div></div>`;
}

/* ---------------- v0.8.78: updates (admins) ----------------
   What changed in each version of the portal, newest first, read by the server from the CHANGES files. The server marks every version as
   seen when this list loads; OF.upNew keeps the "New" marks on screen until the admin leaves the tab. */
const upCss = document.createElement("style");
upCss.textContent = `.upc{background:#fff;border:1px solid var(--line);border-radius:12px;margin:.5rem 0;overflow:hidden}
.upc.new{border-inline-start:4px solid #138a43}.upc>summary{display:flex;align-items:center;gap:.5rem;flex-wrap:wrap;padding:.75rem .9rem;cursor:pointer;list-style:none}
.upc>summary::-webkit-details-marker{display:none}.upc>summary::after{content:"▾";margin-inline-start:auto;color:var(--ink2);transition:transform .15s}
.upc[open]>summary::after{transform:rotate(180deg)}.upc[open]>summary{border-bottom:1px solid var(--line)}
.upv{font-weight:700;color:var(--lagoon);white-space:nowrap}.upt{flex:1 1 14rem;min-width:0;font-weight:600}.upd{font-size:.8rem;color:var(--ink2);white-space:nowrap}
.upb{padding:.3rem 1rem 1rem;line-height:1.5;overflow-wrap:anywhere}.upb h3{font-size:1rem;margin:1rem 0 .3rem;color:var(--lagoon)}.upb h4,.upb h5{font-size:.95rem;margin:.8rem 0 .2rem}
.upb ul,.upb ol{padding-inline-start:1.3rem;margin:.3rem 0}.upb li{margin:.15rem 0}.upb li>p{margin:.3rem 0}.upb p{margin:.4rem 0}
.upb code{background:var(--mist);border-radius:4px;padding:0 .25rem;font-size:.85em}.upb pre{background:var(--mist);padding:.6rem;border-radius:8px;overflow-x:auto}
.uptech{margin-top:1rem;border-top:1px dashed var(--line);padding-top:.5rem}.uptech>summary{cursor:pointer;color:var(--ink2);font-size:.88rem}
.upnone{display:none}`;
document.head.appendChild(upCss);
async function ofUpBody(det) {
  const box = det.querySelector(".upb"); if (!box || box.dataset.ok) return;
  box.dataset.ok = "1";
  try {
    const j = await api(`/office/updates/${encodeURIComponent(det.dataset.ver)}`);
    const main = j.sections.filter(x => !x.technical), tech = j.sections.filter(x => x.technical);
    const sec = x => `<h3>${x.heading_html}</h3>${x.html}`;   // HTML made safe by the server (portalupdates.md_html)
    box.innerHTML = j.intro + main.map(sec).join("")
      + (tech.length ? `<details class="uptech"><summary>${esc(t("Technical details (for the developer)"))}</summary>${tech.map(sec).join("")}</details>` : "")
      || `<p class="hint">${esc(t("Nothing more was written about this version."))}</p>`;
  } catch (x) { box.dataset.ok = ""; box.innerHTML = `<p class="msg err">${esc(x.message)}</p>`; }
}
async function ofUpdates() {
  const j = await api("/office/updates");
  if (!OF.upNew) OF.upNew = new Set(j.items.filter(x => x.new).map(x => x.version));
  const open = OF.upHL || j.current; OF.upHL = null;
  mount(() => {
    document.querySelectorAll("details.upc").forEach(d => { d.addEventListener("toggle", () => d.open && ofUpBody(d)); if (d.open) ofUpBody(d); });
    const q = $("#up_q"); if (q) q.oninput = () => {
      const w = q.value.trim().toLowerCase(); let n = 0;
      document.querySelectorAll("details.upc").forEach(d => { const hit = !w || d.dataset.find.includes(w); d.classList.toggle("upnone", !hit); n += hit; });
      $("#up_none").classList.toggle("upnone", n > 0);
    };
    const hl = document.querySelector(`details.upc[data-ver="${CSS.escape(open || "")}"]`); if (hl && open !== j.current) hl.scrollIntoView({block: "start"});
  });
  const card = x => {
    const isNew = OF.upNew.has(x.version);
    return `<details class="upc${isNew ? " new" : ""}" data-ver="${esc(x.version)}" data-find="${esc(("v" + x.version + " " + x.title).toLowerCase())}"${x.version === open ? " open" : ""}>
      <summary><span class="upv">v${esc(x.version)}</span><span class="upt">${esc(x.title)}</span>${isNew ? tag(t("New"), "ok") : ""}${x.version === j.current ? tag(t("Running now")) : ""}
      ${x.date ? `<span class="upd"><bdi dir="ltr">${esc(fmtDate(x.date))}</bdi></span>` : ""}</summary><div class="upb"><p class="hint">${esc(t("Loading…"))}</p></div></details>`;
  };
  const nNew = OF.upNew.size;
  return `<div class="panel"><p class="hint m0">${esc(t("Every change made to the portal, newest first. When a new version goes live, every admin gets a notification and it is marked New here."))}</p>
      ${nNew ? `<p class="msg ok m0">🆕 ${esc(t(nNew === 1 ? "1 new update since you last looked" : "{n} new updates since you last looked").replace("{n}", nNew))}</p>` : ""}
      <label>${esc(t("search"))}<input id="up_q" type="search" placeholder="${esc(t("Search updates, for example: chat"))}"></label></div>
    <div id="up_list">${j.items.map(card).join("")}<p id="up_none" class="hint upnone">${esc(t("No update matches."))}</p></div>
    ${j.items.length ? "" : `<p class="hint">${esc(t("No updates yet."))}</p>`}`;
}

/* ---------------- the screen ---------------- */
views.office = async () => {
  const link = S.ofl || window.__pendingLink && String(window.__pendingLink).replace(/^office:/, "");
  if (window.__pendingLink && /^office:/.test(window.__pendingLink)) window.__pendingLink = null;
  if (link) { S.ofl = null; if (link[0] === "n") { OF.tab = "notes"; OF.nst = "open"; OF.noteHL = +link.slice(1); } else if (link[0] === "c") { OF.tab = "chats"; S.ofc = +link.slice(1); } else if (link[0] === "t") { OF.tab = "tasks"; OF.task = +link.slice(1); } else if (link[0] === "u") { OF.tab = "updates"; OF.upHL = link.slice(1); } }
  const sm = await api("/office/summary"), admin = S.user.role === "admin";
  OF.canUrgent = !!sm.can_urgent;
  const items = [["chats", t("Chats") + (sm.unread_messages ? ` (${sm.unread_messages})` : "")], ["tasks", t("Tasks") + (sm.my_open_tasks ? ` (${sm.my_open_tasks})` : "")],
    ...(admin ? [["notes", t("Notes") + (sm.notes_due ? ` (${sm.notes_due})` : "")]] : []),
    ...(sm.is_super ? [["approvals", t("Approvals") + (sm.approvals_waiting ? ` (${sm.approvals_waiting})` : "")]] : []), ["files", t("Files")], ...(admin ? [["activity", t("Activity")], ["updates", t("Updates") + (sm.updates_new ? ` (${sm.updates_new})` : "")]] : []), ...(sm.is_super ? [["urgent", t("Urgent alerts")]] : [])];
  if (!items.some(i => i[0] === OF.tab)) OF.tab = "chats";
  const top = `<h1>${esc(t("office"))}</h1><p class="hint ofintro">${esc(t(admin ? "Talk with the admins and teachers, give tasks, get them approved, and keep every document in one place." : "Messages from the office, tasks given to you, and their documents."))}</p>`
    + await PUSH.strip()
    + tabs({id: "of", items, current: OF.tab, label: t("office"), onSelect: k => { OF.tab = k; OF.task = null; OF.older = null; OF.upNew = null; if (k !== "files") OF.fthread = null; }});
  const body = OF.tab === "tasks" ? await ofTasks(false) : OF.tab === "notes" ? await ofNotes() : OF.tab === "approvals" ? await ofTasks(true) : OF.tab === "files" ? await ofFiles() : OF.tab === "activity" ? await ofActivity() : OF.tab === "urgent" ? await ofUrgent() : OF.tab === "updates" ? await ofUpdates() : await ofChats();
  return top + body;
};
