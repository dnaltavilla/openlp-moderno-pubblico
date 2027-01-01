// What OpenLP adds to the web remote: a menu to change the live song, to translate it and to read all of its words.
// It is loaded before the web remote, whose files are not changed.
(() => {
  'use strict';
  // Only the new remote knows what to do with the code of the computer
  if (location.hash.startsWith('#pair=')) { location.replace('/?pair=1' + location.hash); return; }
  const TEXTS = {
    en: {
      remember: 'Remember this device', logout: 'Forget this device', yes: 'Yes', no: 'No',
      ask: 'Remember this device? You will not have to log in again.', isRemembered: 'This device is remembered.',
      scope: 'The button is for', one: 'Only this song', all: 'All the songs', on: 'Translation: on',
      off: 'Translation: off', nextSong: 'It will be translated from the next song.',
      live: 'Live: ', hidden: 'It is live, but the screen is hidden: ', unhide: 'Show the screen', saved: 'Song saved.',
      notLive: 'It did not go live. Load the list again, or look at the computer.',
      noAnswer: 'OpenLP cannot be reached: nothing has changed. Check the Wi-Fi and try again.',
      slow: 'OpenLP is busy. Look at the screen before you try again.', notDone: 'It did not work. Try again.',
      modern: 'New remote', menu: 'More commands', close: 'Close', edit: 'Change the live song', songs: 'Find or add a song',
      singers: 'Words for the singers', present: 'Present from this device', translation: 'Translation', show: 'Show the translation',
      hide: 'Hide the translation', language: 'Language', busy: 'Translating…', username: 'User name',
      password: 'Password', login: 'Log in', needsLogin: 'Log in to change the songs, the slides and the translation.',
      wrong: 'Wrong user name or password.', blocked: 'Too many attempts. Wait a minute.',
      offline: 'OpenLP cannot be reached.', failed: 'The translation did not work: look at the computer.',
      notPossible: 'What is live now cannot be translated.',
      'not-possible': 'What is live now cannot be translated.', 'no-language': 'Choose a language.',
      'same-language': 'The song is already in this language.',
      'package-missing': 'The language package is missing. Download it on the computer: Settings, Configure OpenLP, ' +
        'Translation.'},
    it: {
      remember: 'Ricorda questo dispositivo', logout: 'Dimentica questo dispositivo', yes: 'Sì', no: 'No',
      ask: 'Ricordare questo dispositivo? Non dovrai più accedere.', isRemembered: 'Questo dispositivo è ricordato.',
      scope: 'Il pulsante vale per', one: 'Solo questo brano', all: 'Tutti i brani', on: 'Traduzione: sì',
      off: 'Traduzione: no', nextSong: 'Attiva dal prossimo brano.',
      live: 'In diretta: ', hidden: 'È in diretta, ma lo schermo è nascosto: ', unhide: 'Mostra lo schermo',
      saved: 'Brano salvato.', notLive: 'Elemento non mandato in diretta. Aggiornare l’elenco o verificare sul computer.',
      noAnswer: 'OpenLP non risponde. Verificare la rete e riprovare.',
      slow: 'OpenLP è occupato. Verificare lo schermo prima di riprovare.', notDone: 'Operazione non riuscita. Riprovare.',
      modern: 'Nuovo Remote', menu: 'Altri comandi', close: 'Chiudi', edit: 'Modifica il brano in diretta', songs: 'Cerca o aggiungi un brano',
      singers: 'Testo per i cantanti', present: 'Presenta da questo dispositivo', translation: 'Traduzione', show: 'Mostra la traduzione',
      hide: 'Nascondi la traduzione', language: 'Lingua', busy: 'Traduzione in corso…', username: 'Nome utente',
      password: 'Password', login: 'Accedi', needsLogin: 'Accedi per cambiare i brani, le slide e la traduzione.',
      wrong: 'Nome utente o password errati.', blocked: 'Troppi tentativi. Riprovare tra un minuto.',
      offline: 'OpenLP non risponde.', failed: 'Traduzione non riuscita. Verificare sul computer.',
      notPossible: 'L’elemento in diretta non può essere tradotto.',
      'not-possible': 'L’elemento in diretta non può essere tradotto.', 'no-language': 'Scegli una lingua.',
      'same-language': 'Il brano è già in questa lingua.',
      'package-missing': 'Manca il pacchetto della lingua. Scaricalo sul computer: Impostazioni, Configura OpenLP, ' +
        'Traduzione.'}
  };
  const T = openlpTexts.get(TEXTS, openlpTexts.find(TEXTS));
  const memory = window.openlpLogin;

  // One login is enough for the web remote and for the pages of OpenLP. Some versions of the web remote send their
  // requests with XMLHttpRequest and others with fetch, so both of them are changed.
  // What is sent live, for which the user wants to know if it worked
  const LIVE = /^\/api\/v2\/(plugins\/[^/]+\/live|service\/(show|progress)(\/.*)?)$/;
  const describe = (method, url) => {
    const link = new URL(url, location.href);
    if (link.origin !== location.origin || !link.pathname.startsWith('/api/')) { return null; }
    return {isLogin: link.pathname.endsWith('/core/login'), isCommand: method.toUpperCase() === 'POST',
      isLive: LIVE.test(link.pathname), token: ''};
  };
  const finish = (own, status, readAnswer) => {
    if (own.isLogin) {
      // When it was wrong the web remote says so
      if (status !== 200) { return; }
      Promise.resolve(readAnswer()).then(answer => {
        if (answer && answer.token) { memory.set(answer.token, false); refresh(); askToRemember(); }
      }).catch(() => { /* It was not a login after all */ });
    } else if (status === 401) { memory.forget(own.token); refresh();
    } else if (own.isCommand && status >= 400) {
      if (status === 403) { memory.showSuspended(); return; }
      tell(status === 409 ? T.notLive : status === 503 ? T.slow : T.notDone, 'error');
    } else if (own.isLive) { tellWhatIsLive(); }
  };

  const open = XMLHttpRequest.prototype.open;
  const send = XMLHttpRequest.prototype.send;
  const setHeader = XMLHttpRequest.prototype.setRequestHeader;
  XMLHttpRequest.prototype.open = function (method, url, ...others) {
    this.openlp = describe(method, url);
    return open.call(this, method, url, ...others);
  };
  XMLHttpRequest.prototype.setRequestHeader = function (name, value) {
    if (this.openlp && name.toLowerCase() === 'authorization') {
      // The web remote does not know about a login on another page, or that a device is trusted now
      this.openlp.token = value;
      return undefined;
    }
    return setHeader.call(this, name, value);
  };
  XMLHttpRequest.prototype.send = function (body) {
    const own = this.openlp;
    if (own) {
      own.token = memory.get() || own.token;
      if (!own.isLogin && own.token) { setHeader.call(this, 'Authorization', own.token); }
      this.addEventListener('load', () => finish(own, this.status,
        () => this.responseType === 'json' ? this.response : JSON.parse(this.responseText)));
      if (own.isCommand) { this.addEventListener('error', () => tell(T.noAnswer, 'error')); }
    }
    return send.call(this, body);
  };

  const originalFetch = window.fetch.bind(window);
  window.fetch = async (input, options) => {
    const isRequest = input instanceof Request;
    const own = describe((options && options.method) || (isRequest && input.method) || 'GET',
      isRequest ? input.url : input);
    if (!own) { return originalFetch(input, options); }
    const headers = new Headers((options && options.headers) || (isRequest ? input.headers : undefined));
    own.token = memory.get() || headers.get('Authorization') || '';
    if (own.isLogin || !own.token) { headers.delete('Authorization'); } else { headers.set('Authorization', own.token); }
    let response;
    try {
      response = await originalFetch(input, {...options, headers});
    } catch (error) {
      // The web remote stops some of its own requests, which is not a problem
      if (own.isCommand && error.name !== 'AbortError') { tell(T.noAnswer, 'error'); }
      throw error;
    }
    const copy = own.isLogin ? response.clone() : null;
    finish(own, response.status, () => copy.json());
    return response;
  };

  const STYLE = `
    :host { all: initial; color-scheme: light; font: 16px/1.4 system-ui, sans-serif; }
    * { box-sizing: border-box; }
    [hidden] { display: none !important; }
    #open { align-items: center; background: #1a66c2; border: 0; border-radius: 28px; bottom: 88px; box-shadow:
      0 2px 8px #0006; color: #fff; cursor: pointer; display: flex; font: inherit; height: 56px; justify-content: center;
      left: 16px; margin: 0; position: fixed; width: 56px; z-index: 900; }
    #quick { align-items: center; background: #fff; border: 2px solid #1a66c2; border-radius: 28px; bottom: 88px;
      box-shadow: 0 2px 8px #0006; color: #0d3f7d; display: flex; font-weight: 600; height: 56px; left: 84px;
      margin: 0; max-width: calc(100vw - 100px); padding: 0 18px; position: fixed; width: auto; z-index: 900; }
    #new { background: #fff; border: 2px solid #1a66c2; border-radius: 22px; bottom: 152px; box-shadow: 0 2px 8px #0006;
      left: 16px; font-weight: 600; margin: 0; position: fixed; width: auto; z-index: 900; }
    #quick[aria-pressed=true] { background: #1a66c2; color: #fff; }
    #toast { align-items: center; background: #1f5c2e; border-radius: 12px; box-shadow: 0 4px 18px #0008; color: #fff;
      display: flex; flex-wrap: wrap; gap: 8px; left: 50%; max-width: calc(100vw - 32px); padding: 12px 16px;
      position: fixed; top: 72px; transform: translateX(-50%); width: max-content; z-index: 1100; }
    #toast.error { background: #97231a; } #toast.warning { background: #7a4a00; } #toast.ask { background: #1b3a5c; }
    #toast button { background: #fff; border: 0; color: #1b1b1f; margin: 0; width: auto; }
    fieldset { border: 0; margin: 0 0 8px; padding: 0; } legend { font-size: .9rem; margin: 0 0 4px; padding: 0; }
    .check { align-items: center; display: flex; font-size: 1rem; gap: 10px; min-height: 40px; }
    .check input { flex: none; height: 22px; margin: 0; min-height: 0; width: 22px; }
    #logout { background: none; color: inherit; }
    #panel { background: #fff; border-radius: 16px; bottom: 88px; box-shadow: 0 6px 30px #0007; color: #1b1b1f;
      left: 16px; max-height: calc(100vh - 110px); overflow: auto; padding: 16px; position: fixed;
      width: min(340px, calc(100vw - 32px)); z-index: 901; }
    header { align-items: center; display: flex; justify-content: space-between; margin-bottom: 8px; }
    h2, h3 { font-size: 1.05rem; margin: 0; }
    h3 { border-top: 1px solid #0002; margin: 12px 0 8px; padding-top: 12px; }
    a, button, select, input { border: 1px solid #8a93a0; border-radius: 10px; display: block; font: inherit;
      margin: 0 0 8px; min-height: 44px; padding: 9px 12px; width: 100%; }
    a { background: #eef3fa; border-color: #c5d3e6; color: #0d3f7d; text-decoration: none; }
    button { background: #1a66c2; border-color: #1a66c2; color: #fff; cursor: pointer; }
    button[aria-pressed=true] { background: #dce9f8; color: #0d3f7d; }
    button:disabled { cursor: default; opacity: .55; }
    header button { background: none; border: 0; color: inherit; margin: 0; width: auto; }
    label { display: block; font-size: .9rem; margin: 0 0 2px; }
    p { margin: 0 0 8px; }
    #error { color: #a3261c; }
    #error:empty { display: none; }
    :focus-visible { outline: 3px solid #f2a33a; outline-offset: 2px; }
    @media (prefers-color-scheme: dark) {
      #panel { background: #20262d; color: #f3f5f7; }
      a { background: #2c3743; border-color: #465463; color: #b9d8ff; }
      input, select { background: #171c21; color: #f3f5f7; }
      #error { color: #ffb4a9; }
      h3 { border-color: #fff3; }
    }`;
  const HTML = `
    <button id="open" aria-expanded="false"><svg width="26" height="26" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path d="M4 6h16M4 12h7M4 18h5"/><path d="M13 19l.7-3 5.3-5.3 2.3 2.3-5.3 5.3z"/></svg></button>
    <button id="quick" hidden></button>
    <a id="new" href="/?remote=new" data-t="modern"></a>
    <div id="toast" role="status" aria-live="polite" hidden></div>
    <div id="panel" role="dialog" hidden>
      <header><h2 data-t="menu"></h2><button id="close">✕</button></header>
      <a href="/singers" data-t="singers"></a>
      <form id="login" hidden>
        <p data-t="needsLogin"></p>
        <label for="username" data-t="username"></label><input id="username" autocomplete="username" required>
        <label for="password" data-t="password"></label>
        <input id="password" type="password" autocomplete="current-password" required>
        <label class="check"><input id="remember" type="checkbox" checked><span data-t="remember"></span></label>
        <button data-t="login"></button>
      </form>
      <div id="commands" hidden>
        <a href="/song-editor#live" data-t="edit"></a>
        <a href="/song-editor" data-t="songs"></a>
        <a href="/presenter" data-t="present"></a>
        <h3 data-t="translation"></h3>
        <p id="impossible" data-t="notPossible"></p>
        <div id="translation">
          <label for="language" data-t="language"></label><select id="language"></select>
          <button id="toggle"></button>
          <fieldset><legend data-t="scope"></legend>
            <label class="check"><input type="radio" name="scope" id="one"><span data-t="one"></span></label>
            <label class="check"><input type="radio" name="scope" id="all"><span data-t="all"></span></label>
          </fieldset>
        </div>
        <button id="logout" data-t="logout" hidden></button>
      </div>
      <p id="error" role="alert"></p>
    </div>`;
  let root = null, state = null, timer = 0, wanted = null, toastTimer = 0, wasBusy = false;
  const get = id => root.getElementById(id);

  async function call(method, path, body) {
    const token = memory.get();
    try {
      const response = await originalFetch('/api/v2/' + path, {method, cache: 'no-store',
        headers: {'Authorization': token, 'Content-Type': 'application/json'},
        body: body && JSON.stringify(body)});
      if (response.status === 401 && path !== 'core/login') { memory.forget(token); }
      return {status: response.status, data: await response.json().catch(() => ({}))};
    } catch (error) {
      return {status: 0, data: {}};
    }
  }
  function say(text) { get('error').textContent = text || ''; }

  // A short message over the web remote. What went wrong stays longer, and a question until it is answered.
  function tell(text, kind, choices) {
    if (!root) { return; }
    const toast = get('toast');
    toast.className = kind || '';
    toast.replaceChildren(Object.assign(document.createElement('span'), {textContent: text}));
    (choices || []).forEach(([name, action]) => {
      const button = Object.assign(document.createElement('button'), {textContent: name});
      button.onclick = () => { toast.hidden = true; action(); };
      toast.append(button);
    });
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, kind === 'ask' ? 30000 : kind ? 9000 : 2500);
  }
  async function tellWhatIsLive() {
    const {status, data} = await call('GET', 'controller/state');
    if (status !== 200 || !data.title) { return; }
    if (data.is_hidden) {
      tell(T.hidden + data.title, 'warning', [[T.unhide, async () => {
        const result = await call('POST', 'core/display', {display: 'show'});
        if (result.status === 204) { tell(T.live + data.title); } else { tell(T.notDone, 'error'); }
      }]]);
    } else { tell(T.live + data.title); }
    refresh();
  }
  function askToRemember() {
    tell(T.ask, 'ask', [[T.yes, async () => {
      const result = await call('POST', 'core/device');
      if (result.data.token) { memory.set(result.data.token, true); tell(T.isRemembered); refresh(); }
      else { tell(result.status ? T.notDone : T.noAnswer, 'error'); }
    }], [T.no, () => {}]]);
  }

  function show(result) {
    if (result.status === 401) { state = null; }
    else if (result.status === 200 || result.status === 409) { state = result.data; }
    get('login').hidden = result.status !== 401;
    get('commands').hidden = !state;
    get('logout').hidden = !memory.isTrusted();
    get('quick').hidden = !state || !get('panel').hidden || !(state.on || (state.possible && state.languages.length));
    if (!state) { if (result.status !== 401) { say(T.offline); } return; }
    // For all the songs it can be switched on and off also while something else is live
    const canChange = (state.possible || state.for_all) && state.languages.length > 0;
    get('impossible').hidden = state.possible;
    get('translation').hidden = !canChange;
    const codes = state.languages.map(item => item.code).join();
    if (get('language').dataset.codes !== codes) {
      get('language').dataset.codes = codes;
      get('language').replaceChildren(...state.languages.map(item => new Option(item.name, item.code)));
    }
    get('language').value = wanted || state.language;
    if (get('language').selectedIndex < 0) { get('language').selectedIndex = 0; }
    const isShown = state.on && get('language').value === state.language;
    get('toggle').textContent = state.busy ? T.busy : isShown ? T.hide : T.show;
    get('toggle').setAttribute('aria-pressed', isShown);
    get('toggle').disabled = state.busy;
    get(state.for_all ? 'all' : 'one').checked = true;
    get('quick').textContent = state.busy ? T.busy : state.on ? T.on : T.off;
    get('quick').setAttribute('aria-pressed', state.on);
    get('quick').disabled = state.busy;
  }
  async function refresh() {
    clearTimeout(timer);
    if (!root) { return; }
    const isOpen = !get('panel').hidden;
    if (document.hidden) { timer = setTimeout(refresh, 3000); return; }
    const result = await call('GET', 'controller/translation');
    show(result);
    if (result.status && get('error').textContent === T.offline) { say(''); }
    if (wasBusy && state && !state.busy && !state.visible && state.possible) {
      if (isOpen) { say(T.failed); } else { tell(T.failed, 'error'); }
    }
    wasBusy = Boolean(state && state.busy);
    clearTimeout(timer);
    // Without a login there is nothing new until somebody logs in
    if (result.status !== 401) { timer = setTimeout(refresh, wasBusy ? 700 : isOpen ? 3000 : 5000); }
  }
  async function setTranslation(isVisible, isForAll) {
    say('');
    const body = {visible: isVisible, language: get('language').value};
    if (isForAll !== undefined) { body.for_all = isForAll; }
    const result = await call('POST', 'controller/translation', body);
    wanted = result.status === 409 ? wanted : null;
    if (result.status === 403) { memory.showSuspended(); refresh(); return; }
    const problem = result.data.error ? T[result.data.error] || T.failed : result.status === 0 ? T.noAnswer :
      result.status === 401 ? T.needsLogin : result.status >= 400 ? T.slow : '';
    if (problem && get('panel').hidden) { tell(problem, 'error'); } else if (problem) { say(problem); }
    show(result);
    if (!problem && isVisible && state && state.on && !state.possible) { tell(T.nextSong); }
    wasBusy = Boolean(state && state.busy);
    clearTimeout(timer);
    timer = setTimeout(refresh, 700);
  }
  function toggle(isOpen) {
    get('panel').hidden = !isOpen;
    get('open').hidden = get('new').hidden = isOpen;
    if (isOpen) { get('quick').hidden = true; }
    get('open').setAttribute('aria-expanded', isOpen);
    say('');
    wanted = null;
    refresh();
    if (isOpen) { get('close').focus(); } else { get('open').focus(); }
  }
  function build() {
    const host = document.createElement('div');
    host.id = 'openlp-extras';
    root = host.attachShadow({mode: 'open'});
    root.innerHTML = `<style>${STYLE}</style>${HTML}`;
    root.querySelectorAll('[data-t]').forEach(item => { item.textContent = T[item.dataset.t]; });
    get('open').setAttribute('aria-label', T.menu);
    get('open').title = T.menu;
    get('close').setAttribute('aria-label', T.close);
    get('panel').setAttribute('aria-label', T.menu);
    get('open').onclick = () => toggle(true);
    get('close').onclick = () => toggle(false);
    get('panel').onkeydown = event => { if (event.key === 'Escape') { toggle(false); } };
    get('language').onchange = event => {
      wanted = event.target.value;
      // Who changes the language of what is shown wants to see it. Otherwise the button does it.
      if (state.on) { setTranslation(true); } else { show({status: 200, data: state}); }
    };
    get('toggle').onclick = () => setTranslation(get('toggle').getAttribute('aria-pressed') !== 'true');
    get('quick').onclick = () => setTranslation(get('quick').getAttribute('aria-pressed') !== 'true');
    get('one').onchange = () => setTranslation(state.on, false);
    get('all').onchange = () => setTranslation(state.on, true);
    get('logout').onclick = async () => {
      const result = await call('DELETE', 'core/device');
      if (result.status !== 204) { say(T.offline); return; }
      memory.forget();
      refresh();
    };
    get('login').onsubmit = async event => {
      event.preventDefault();
      say('');
      const result = await call('POST', 'core/login', {username: get('username').value,
        password: get('password').value, remember: get('remember').checked});
      if (result.data.token) { memory.set(result.data.token, get('remember').checked); get('password').value = ''; refresh(); }
      else { say(result.status === 429 ? T.blocked : result.status ? T.wrong : T.offline); }
    };
    document.body.append(host);
    try {
      if (sessionStorage.getItem('openlp-notice')) { sessionStorage.removeItem('openlp-notice'); tell(T.saved); }
    } catch (error) { /* It is only a message */ }
    // The pages which are shown on a screen stay clean
    const update = () => {
      host.style.display = /^\/(main|stage|chords|lower-third)/.test(location.pathname) ? 'none' : '';
    };
    setInterval(update, 500);
    update();
    refresh();
  }
  if (document.body) { build(); } else { document.addEventListener('DOMContentLoaded', build); }
})();
