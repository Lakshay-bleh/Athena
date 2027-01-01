// Reading other pages than chats is off until somebody switches it on here. The browser asks once more, and it can be taken back the same way.
const box = document.getElementById("every"), all = { origins: ["https://*/*", "http://*/*"] };
const show = async () => { box.checked = await chrome.permissions.contains(all); };
box.addEventListener("change", async () => { try { await (box.checked ? chrome.permissions.request(all) : chrome.permissions.remove(all)); } catch (e) { console.warn(e); } show(); });
show();
