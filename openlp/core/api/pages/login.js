// The login which the web remote and the pages of OpenLP share. A device which is trusted keeps its key, the others only
// have one until the browser is closed or OpenLP is restarted.
window.openlpLogin = (() => {
  'use strict';
  const TOKEN = 'openlp-token';
  let last = '';
  const read = store => { try { return window[store].getItem(TOKEN) || ''; } catch (error) { return ''; } };
  const write = (store, value) => {
    try { if (value) { window[store].setItem(TOKEN, value); } else { window[store].removeItem(TOKEN); } }
    catch (error) { /* It is only kept on this page */ }
  };
  // Ask the user of the computer to be let in. Both sides show the same number.
  const TEXTS = {
    en: {ask: 'Ask for access', askHelp: 'Without a code or a password: whoever is at the computer allows it.',
      askWait: 'Waiting for the computer. In OpenLP, allow the device with this number:', askCancel: 'Cancel',
      askDenied: 'The computer has refused the access.', askExpired: 'Nobody has answered. Try again.',
      askOff: 'This computer does not accept requests. Use the code or the password.',
      askBlocked: 'Another request is not possible now. Wait a minute.', askLost: 'OpenLP does not answer.', close: 'Close',
      suspended: 'The access of this device is suspended. To change or present something, ask for access again.'},
    it: {ask: 'Richiedi l’accesso', askHelp: 'Senza codice né password: l’accesso viene approvato da chi è al computer.',
      askWait: 'In attesa del computer. In OpenLP, consentire il dispositivo con questo numero:', askCancel: 'Annulla',
      askDenied: 'L’accesso è stato rifiutato dal computer.', askExpired: 'Nessuna risposta dal computer. Riprovare.',
      askOff: 'Questo computer non accetta richieste. Usare il codice o la password.',
      askBlocked: 'Al momento non è possibile inviare un’altra richiesta. Attendere un minuto.', askLost: 'OpenLP non risponde.', close: 'Chiudi',
      suspended: 'L’accesso di questo dispositivo è sospeso. Per modificare o presentare, richiedere di nuovo l’accesso.'}
  };
  async function send(method, path, body) {
    const token = read('localStorage') || read('sessionStorage') || last, headers = {'Content-Type': 'application/json'};
    if (token) { headers.Authorization = token; }
    try {
      const response = await fetch('/api/v2/core/' + path, {method, headers, cache: 'no-store', body: JSON.stringify(body || {})});
      return {status: response.status, data: await response.json().catch(() => ({}))};
    } catch (error) { return {status: 0, data: {}}; }
  }
  // Put the button into a page. "done" gets the key when the device was let in. The function which comes back ends it.
  function addRequest(place, done) {
    const T = window.openlpTexts.get(TEXTS, window.openlpTexts.find(TEXTS));
    const add = (name, text) => { const element = document.createElement(name); element.textContent = text; place.append(element); return element; };
    const button = add('button', T.ask), help = add('p', T.askHelp), number = add('strong', ''), stop = add('button', T.askCancel);
    let current = '';
    place.style.cssText = 'text-align:center;margin:0 0 14px;';
    help.style.cssText = 'font-size:.9rem;margin:6px 0;opacity:.85;';
    help.setAttribute('role', 'status');
    number.style.cssText = 'display:block;font-size:2.6rem;letter-spacing:.1em;line-height:1.2;margin:4px 0 8px;';
    button.type = stop.type = 'button';
    button.className = 'main ask-access';
    button.style.width = '100%';
    const show = (text, value) => {
      help.textContent = text;
      number.textContent = value || '';
      number.hidden = stop.hidden = !value;
      number.style.display = value ? 'block' : 'none';
      stop.style.display = value ? '' : 'none';
      button.style.display = value ? 'none' : '';
    };
    const end = () => { if (current) { send('DELETE', 'access', {request: current}); current = ''; show(T.askHelp); } };
    stop.onclick = end;
    button.onclick = async () => {
      button.disabled = true;
      const result = await send('POST', 'access');
      button.disabled = false;
      if (!result.data.request) {
        show(result.status === 403 ? T.askOff : result.status === 429 ? T.askBlocked : T.askLost);
        return;
      }
      const mine = current = result.data.request;
      show(T.askWait, result.data.number);
      let lost = 0;
      while (current === mine) {
        await new Promise(resolve => setTimeout(resolve, 1000));
        if (current !== mine) { return; }
        const answer = await send('POST', 'access/answer', {request: mine});
        if (current !== mine) { return; }
        lost = answer.status === 200 ? 0 : lost + 1;
        if (answer.data.state === 'waiting' || lost && lost < 10) { continue; }
        current = '';
        if (answer.data.token) { show(T.askHelp); done(answer.data.token); return; }
        show(answer.data.state === 'denied' ? T.askDenied : lost ? T.askLost : T.askExpired);
      }
    };
    show(T.askHelp);
    return end;
  }
  // The computer has taken the access from this device. It is only told when the user wants to do something.
  let suspendedBox = null;
  function showSuspended() {
    if (suspendedBox) { return; }
    const T = window.openlpTexts.get(TEXTS, window.openlpTexts.find(TEXTS));
    const box = suspendedBox = document.createElement('dialog');
    const make = (name, text) => { const element = document.createElement(name); element.textContent = text; box.append(element); return element; };
    box.id = 'suspended-box';
    box.style.cssText = 'background:#fff;border:0;border-radius:16px;box-shadow:0 6px 30px #0007;color:#1b1b1f;' +
      'font:16px/1.4 system-ui,sans-serif;max-width:min(24rem,calc(100vw - 32px));padding:20px;';
    make('p', T.suspended).style.margin = '0 0 14px';
    const end = addRequest(make('div', ''), () => hideSuspended()), close = make('button', T.close);
    close.type = 'button';
    close.onclick = () => box.close();
    box.querySelectorAll('button').forEach(button => {
      const isMain = button.classList.contains('ask-access');
      button.style.cssText += `;background:${isMain ? '#1a66c2' : '#eef3fa'};border:0;border-radius:10px;` +
        `color:${isMain ? '#fff' : '#0d3f7d'};font:inherit;min-height:44px;padding:9px 12px;width:100%;`;
    });
    box.onclose = () => { end(); box.remove(); if (suspendedBox === box) { suspendedBox = null; } };
    document.body.append(box);
    box.showModal();
  }
  function hideSuspended() { if (suspendedBox) { suspendedBox.close(); } }
  return {
    addRequest, showSuspended, hideSuspended,
    get() { return read('localStorage') || read('sessionStorage') || last; },
    set(token, isTrusted) {
      last = token;
      write('localStorage', isTrusted ? token : '');
      write('sessionStorage', isTrusted ? '' : token);
    },
    // Without a key it is always forgotten. With one only if nobody has logged in again in the meantime.
    forget(token) {
      if (token === undefined || token === this.get()) { this.set('', false); }
    },
    isTrusted() { return Boolean(read('localStorage')); }
  };
})();
