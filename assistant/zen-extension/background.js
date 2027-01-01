const duz = s => (s || "").toLocaleLowerCase("tr").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/ı/g, "i");
const etkin = async () => (await browser.tabs.query({active: true, lastFocusedWindow: true}))[0]
                       || (await browser.tabs.query({active: true}))[0];
async function bul(ara) {
  if (!ara) return etkin();
  const k = duz(ara).split(/\s+/).filter(Boolean);
  const t = (await browser.tabs.query({})).filter(t => { const y = duz(t.title + " " + t.url); return k.every(w => y.includes(w)); });
  return t.sort((a, b) => (b.active - a.active) || (b.lastAccessed - a.lastAccessed))[0];
}
async function yap({is, ara}) {
  if (is === "geri_ac") {
    const s = (await browser.sessions.getRecentlyClosed({maxResults: 10})).find(x => x.tab);
    if (!s) return {hata: "yok"};
    await browser.sessions.restore(s.tab.sessionId); return {ad: s.tab.title};
  }
  if (is === "yeni") { await browser.tabs.create({}); return {ad: ""}; }
  const t = await bul(ara);
  if (!t) return {hata: "yok"};
  if (is === "kapat") await browser.tabs.remove(t.id);
  else if (is === "sec") await browser.tabs.update(t.id, {active: true});
  else if (is === "yenile") await browser.tabs.reload(t.id);
  else if (is === "geri") await browser.tabs.goBack(t.id);
  else if (is === "sonraki" || is === "onceki") {
    const h = (await browser.tabs.query({windowId: t.windowId, hidden: false})).sort((a, b) => a.index - b.index);
    const i = h.findIndex(x => x.id === t.id), y = h[(i + (is === "sonraki" ? 1 : h.length - 1)) % h.length];
    await browser.tabs.update(y.id, {active: true}); return {ad: y.title};
  } else return {hata: "unknown action"};
  return {ad: t.title};
}
function baglan() {
  const p = browser.runtime.connectNative("rei_tabs");
  p.onMessage.addListener(async m => {
    let c; try { c = await yap(m); } catch (e) { c = {hata: String(e)}; }
    p.postMessage({...c, no: m.no});
  });
  p.onDisconnect.addListener(() => setTimeout(baglan, 5000));
}
baglan();
