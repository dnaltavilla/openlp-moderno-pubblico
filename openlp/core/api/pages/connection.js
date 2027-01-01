// Go back to the page from which the user came, with everything as it was there. Without one it is the address.
window.openlpBack = address => {
  'use strict';
  let from = null;
  try { from = new URL(document.referrer); } catch (error) { /* It was opened directly */ }
  // The link leads to the remote. What was opened from another page, like the chords from the stage, does not go back there.
  const others = ['/stage', '/chords', '/singers', '/presenter', '/song-editor', '/main', location.pathname];
  if (from && from.origin === location.origin && !others.includes(from.pathname) && history.length > 1) { history.back(); }
  else { location.href = address; }
};
// Tells at once when OpenLP is closed or cannot be reached, and tells OpenLP that this page is open. The attribute
// "data-quiet" is for the pages which the audience can see, or which say it in their own way.
window.openlpConnection = (() => {
  'use strict';
  const isQuiet = document.currentScript.hasAttribute('data-quiet');
  const TEXTS = {
    en: {closed: 'OpenLP was closed on the computer. This page goes on by itself when it is open again.',
      lost: 'No connection to OpenLP. Check the Wi-Fi: this page tries again by itself.', back: 'Connected to OpenLP again.',
      allowed: 'This device is allowed again.'},
    it: {closed: 'OpenLP è stato chiuso sul computer. Alla riapertura il collegamento riprende da solo.',
      lost: 'Collegamento con OpenLP perso. Verificare il Wi-Fi: la pagina riprova da sola.', back: 'Collegamento con OpenLP ripristinato.',
      allowed: 'Accesso del dispositivo ripristinato.'}
  };
  // The page speaks every five seconds, and OpenLP has to answer. Without this, a lost Wi-Fi would not be noticed.
  const BEAT = 5000, PATIENCE = 4000, RETRY = 1500;
  // A browser holds back the connections of a page after some of them have failed, for up to five seconds
  const OPEN_PATIENCE = 7000, NEXT_TRY = 900;
  // What was wrong the last time: OpenLP which was closed stays closed until it answers
  let port = 0, isOn = true, last = 'lost', bar = null, timer = 0, hasWorked = false, failures = 0, retry = 0, answers = 0;
  const waiting = new Set(), tries = new Set(), realFetch = window.fetch.bind(window);
  const GOOD = ['back', 'allowed'];
  function show(kind) {
    if (isQuiet || document.hidden || kind === 'back' && !bar) { return; }
    const T = window.openlpTexts.get(TEXTS, window.openlpTexts.find(TEXTS));
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'connection-bar';
      bar.setAttribute('role', 'alert');
      bar.style.cssText = 'box-sizing:border-box;color:#fff;font-weight:600;left:0;line-height:1.35;padding:14px 16px;' +
        'padding-top:calc(14px + env(safe-area-inset-top));position:fixed;right:0;text-align:center;top:0;z-index:2147483647;';
      document.body.append(bar);
    }
    clearTimeout(timer);
    bar.hidden = false;
    bar.textContent = T[kind];
    bar.style.background = GOOD.includes(kind) ? '#23713f' : '#a32020';
    if (GOOD.includes(kind)) { timer = setTimeout(() => { bar.hidden = true; }, 2500); }
  }
  function setOn(value, kind) {
    if (!value) {
      last = kind || (isOn ? 'lost' : last);
      show(last);
    } else if (!isOn) { show('back'); }
    const isBack = value && !isOn;
    isOn = value;
    if (isBack) {
      [...waiting].forEach(go => go());
      window.dispatchEvent(new Event('openlp-back'));
    }
  }
  // The user of the computer can take the access from this device, and give it back
  let isSuspended = false, isRefused = false;
  function setSuspended(value) {
    if (value === isSuspended) { return; }
    isSuspended = value;
    if (value) { return; }
    // Who has not noticed anything does not have to know it now
    if (isRefused) { show('allowed'); }
    isRefused = false;
    if (window.openlpLogin) { window.openlpLogin.hideSuspended(); }
    window.dispatchEvent(new Event('openlp-back'));
  }
  const ask = async values => {
    const response = await realFetch(...values);
    if (response.status === 403 && response.headers.get('X-OpenLP-Access') === 'suspended') {
      setSuspended(true);
      isRefused = true;
      if (window.openlpLogin) { window.openlpLogin.showSuspended(); }
    }
    return response;
  };
  // While OpenLP is closed, the firewall of the computer lets requests wait without an answer. The browser tries them
  // again more and more seldom, and new ones have to wait behind them, so OpenLP would be back long before the page
  // notices it. For this reason nothing is asked until the connection below, which is always a new one, works again.
  window.fetch = (...values) => isOn || !hasWorked ? ask(values) : Promise.reject(new TypeError('OpenLP is closed'));
  // Wait for some time, or less when OpenLP is back
  function wait(time) {
    return new Promise(resolve => {
      const go = () => { waiting.delete(go); clearTimeout(end); resolve(); }, end = setTimeout(go, time);
      waiting.add(go);
    });
  }
  // Several connections are tried one after the other, without waiting for the end of the one before. The first one wins.
  function look() {
    clearTimeout(retry);
    retry = setTimeout(look, NEXT_TRY);
    failures += 1;
    // The port could be another one now, so it is asked again sometimes
    if (failures % 10 === 0) { start(); }
    const own = new WebSocket(`ws://${location.hostname}:${port}/presence`);
    tries.add(own);
    const end = setTimeout(() => own.close(), OPEN_PATIENCE);
    own.onclose = () => { clearTimeout(end); tries.delete(own); };
    own.onopen = () => {
      clearTimeout(end);
      tries.delete(own);
      if (!retry) { own.close(); return; }
      clearTimeout(retry);
      retry = 0;
      [...tries].forEach(other => other.close());
      connect(own);
    };
  }
  function tryAgain() {
    clearTimeout(retry);
    if (hasWorked) { look(); } else { retry = setTimeout(() => { retry = 0; start(); }, RETRY); }
  }
  function connect(own) {
    let isOver = false, beat = 0, patience = 0;
    const end = kind => {
      if (isOver) { return; }
      isOver = true;
      clearTimeout(beat);
      clearTimeout(patience);
      own.close();
      setOn(false, kind);
      tryAgain();
    };
    const speak = text => {
      if (isOver) { return; }
      own.send(text);
      clearTimeout(patience);
      patience = setTimeout(() => end(), PATIENCE);
    };
    patience = setTimeout(() => end(), PATIENCE);
    const greet = () => speak(JSON.stringify({token: window.openlpLogin ? window.openlpLogin.get() || '' : ''}));
    if (own.readyState === WebSocket.OPEN) { greet(); } else { own.onopen = greet; }
    own.onmessage = event => {
      if (event.data === 'closed') { end('closed'); return; }
      clearTimeout(patience);
      hasWorked = true;
      failures = answers = 0;
      setOn(true);
      setSuspended(event.data === 'suspended');
      clearTimeout(beat);
      beat = setTimeout(() => speak('1'), isSuspended ? BEAT / 2 : BEAT);
    };
    own.onclose = () => end();
  }
  async function start() {
    try {
      const answer = await realFetch('/api/v2/core/system', {cache: 'no-store', credentials: hasWorked ? 'omit' : 'same-origin',
        signal: AbortSignal.timeout ? AbortSignal.timeout(PATIENCE) : undefined});
      port = (await answer.json()).websocket_port;
      if (!hasWorked) { connect(new WebSocket(`ws://${location.hostname}:${port}/presence`)); }
      // OpenLP is there, but not this connection, for example because of a firewall. The pages can do without it.
      else if (!isOn && ++answers > 1) { hasWorked = false; }
    } catch (error) {
      if (!hasWorked) { setOn(false); tryAgain(); }
    }
  }
  // A phone which was asleep needs a moment to connect again. This is only told when it does not succeed.
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && retry) { tryAgain(); }
    if (!document.hidden) { setTimeout(() => { if (!isOn) { show(last); } }, 2 * RETRY); }
  });
  document.addEventListener('DOMContentLoaded', start);
  return {isOn: () => isOn, isSuspended: () => isSuspended, wait};
})();
