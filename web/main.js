// start: first load, then poll every second
refresh().then(() => { showPage(); loadLastReport(); if (window.__pendingImport) { importGuide(window.__pendingImport); window.__pendingImport = null; } });
setInterval(refresh, 1000);
