// Tells who uses the app for Android that this computer has a newer one, and invites who has a phone or a tablet with
// Android and opens the page in the browser to install it.
window.openlpAppUpdate = (() => {
  'use strict';
  // The same number as versionCode in android/app/build.gradle
  const APP_VERSION = 18;
  const LATER = 'openlp-app-later', PATH = '/openlp-presenter.apk';
  const TEXTS = {
    en: {title: 'OpenLP app for Android', offer: 'Use the remote, show presentations and share the screen and the sound.',
      missing: 'The app is not installed on this device.', get: 'Install the app', open: 'Open in the app', notNow: 'Not now',
      steps: 'When the download is finished, open the file and confirm the installation. Then come back here and select “Open in the app”.',
      update: 'There is a new version of this app.', install: 'Update', later: 'Later',
      how: 'The browser downloads it: open the file and confirm. Your settings stay.'},
    it: {title: 'App OpenLP per Android', offer: 'Per usare il Remote, presentare e condividere schermo e audio.',
      missing: 'L’app non è installata su questo dispositivo.', get: 'Installa l’app', open: 'Apri nell’app', notNow: 'Non ora',
      steps: 'Al termine del download, aprire il file e confermare l’installazione. Poi tornare qui e selezionare “Apri nell’app”.',
      update: 'È disponibile una nuova versione dell’app.', install: 'Aggiorna', later: 'Più tardi',
      how: 'Il browser scarica il file: aprirlo e confermare. Le impostazioni vengono conservate.'}
  };
  const app = window.OpenLPApp;
  const isOld = Boolean(app) && !(app.getVersion && app.getVersion() >= APP_VERSION);
  // With "Desktop site" Android presents itself as a computer with Linux, but the finger remains its first pointer
  const isAndroid = /Android/i.test(navigator.userAgent) || /Linux/i.test(navigator.userAgent) &&
    !/CrOS/.test(navigator.userAgent) && navigator.maxTouchPoints > 0 &&
    (/arm|aarch/i.test(navigator.platform) || matchMedia('(pointer: coarse)').matches);
  // A copy of OpenLP can be without the app
  async function hasFile() {
    try { return (await fetch(PATH, {method: 'HEAD', cache: 'no-store'})).ok; } catch (error) { return false; }
  }
  const getTexts = () => window.openlpTexts.get(TEXTS, window.openlpTexts.find(TEXTS));
  const make = (tag, values, ...parts) => { const item = Object.assign(document.createElement(tag), values); item.append(...parts); return item; };
  // A text and two or more buttons above the page. The first button is the main one.
  function showBar(title, text, buttons) {
    const bar = make('div', {id: 'app-update'}, make('span', {}, make('b', {textContent: title}), ' ', make('span', {textContent: text})),
      ...buttons.map(([name, onclick]) => make('button', {type: 'button', textContent: name, onclick})));
    const style = 'border:0;border-radius:10px;cursor:pointer;font:inherit;font-weight:600;min-height:48px;padding:8px 16px;';
    bar.setAttribute('role', 'status');
    bar.style.cssText = 'align-items:center;background:#23513a;color:#fff;display:flex;flex:none;flex-wrap:wrap;gap:8px;' +
      'justify-content:flex-end;padding:8px 14px;';
    bar.firstChild.style.cssText = 'flex:1 1 300px;';
    [...bar.children].slice(1).forEach((button, index) => {
      button.style.cssText = style + (index ? 'background:transparent;box-shadow:inset 0 0 0 1px #fff;color:#fff;' : 'background:#fff;color:#12301f;');
    });
    const old = document.getElementById('app-update');
    if (old) { old.replaceWith(bar); } else { document.body.prepend(bar); }
    return bar;
  }
  async function check() {
    if (!isOld || document.getElementById('app-update')) { return; }
    try { if (sessionStorage.getItem(LATER)) { return; } } catch (error) { /* It is asked again */ }
    if (!await hasFile()) { return; }
    const T = getTexts();
    const bar = showBar(T.update, T.how, [[T.install, () => {
      // The app gives every other address to the browser, which can install files. With a name in it this is another one.
      location.href = `http://app@${location.host}${PATH}`;
    }], [T.later, () => {
      try { sessionStorage.setItem(LATER, '1'); } catch (error) { /* Only until the page is loaded again */ }
      bar.remove();
    }]]);
  }
  // A page can not know if the app is installed. When the app does not open, Android comes back to the page with this.
  const NO_APP = '#no-app', NOT_NOW = 'openlp-app-not-now', NOT_NOW_TIME = 7 * 24 * 3600 * 1000;
  const openWithoutLogin = () => {
    const isPresenter = location.pathname === '/presenter';
    location.href = `intent://open?${new URLSearchParams({page: location.host, view: isPresenter ? 'present' : 'remote'})}` +
      '#Intent;scheme=openlp;package=org.openlp.presenter;' +
      `S.browser_fallback_url=${encodeURIComponent(location.origin + location.pathname + NO_APP)};end`;
  };
  let openInApp = openWithoutLogin;
  function setOpenInApp(open) { openInApp = open; }
  // isMissing: the app has been tried and did not open, so it is told even to who did not want it before
  async function invite(isMissing) {
    if (!isAndroid || app || window.top !== window) { return; }
    try {
      if (!isMissing && Date.now() - Number(localStorage.getItem(NOT_NOW)) < NOT_NOW_TIME) { return; }
    } catch (error) { /* It is asked again */ }
    if (!await hasFile()) { return; }
    const T = getTexts();
    const show = text => {
      const bar = showBar(T.title, text, [[T.get, () => { show(T.steps); location.href = PATH; }], [T.open, () => openInApp()],
        [T.notNow, () => {
          try { localStorage.setItem(NOT_NOW, String(Date.now())); } catch (error) { /* Only until the page is loaded again */ }
          bar.remove();
        }]]);
    };
    if (isMissing || !document.getElementById('app-update')) { show(isMissing ? `${T.missing} ${T.offer}` : T.offer); }
  }
  function readNoApp() {
    if (location.hash !== NO_APP) { return false; }
    history.replaceState(null, '', location.pathname);
    return true;
  }
  if (isAndroid && !app) {
    // The page reads the address too, and empties it
    const isMissing = readNoApp();
    document.addEventListener('DOMContentLoaded', () => invite(isMissing));
    window.addEventListener('hashchange', () => { if (readNoApp()) { invite(true); } });
  }
  if (isOld) {
    document.addEventListener('DOMContentLoaded', check);
    // OpenLP can be updated while the app is open
    document.addEventListener('visibilitychange', () => { if (!document.hidden) { check(); } });
  }
  // The app has two pages, this computer's remote and the one to present. The page which is open shows the switch, so
  // that the app does not need a bar of its own.
  const SWITCH_TEXTS = {
    en: {present: 'Present', remote: 'Remote', pages: 'Page of the app', computer: 'Choose another computer',
      guide: 'Guide of the app'},
    it: {present: 'Presenta', remote: 'Remote', pages: 'Pagina dell’app', computer: 'Collega un altro computer',
      guide: 'Guida dell’app'}
  };
  const canSwitch = Boolean(app && app.chooseComputer);
  // Into the empty element: the two pages beside each other, with the one which is open marked
  function addSwitch(place, current) {
    if (!canSwitch) { return false; }
    const T = window.openlpTexts.get(SWITCH_TEXTS, window.openlpTexts.find(SWITCH_TEXTS));
    place.setAttribute('role', 'group');
    place.setAttribute('aria-label', T.pages);
    place.style.cssText = 'border:1px solid #8894a3;border-radius:20px;display:inline-flex;flex:none;overflow:hidden;';
    for (const [name, path] of [['present', '/presenter'], ['remote', '/']]) {
      const isOpen = name === current, button = document.createElement('button');
      button.type = 'button';
      button.textContent = T[name];
      button.setAttribute('aria-pressed', String(isOpen));
      button.style.cssText = 'border:0;border-radius:0;font-size:.85rem;font-weight:600;margin:0;min-height:40px;min-width:0;' +
        'padding:4px 11px;' + (isOpen ? 'background:#2b62ad;color:#fff;' : 'background:transparent;color:inherit;');
      if (!isOpen) { button.onclick = () => { location.href = path; }; }
      place.append(button);
    }
    place.hidden = false;
    return true;
  }
  function addComputer(button) {
    if (!canSwitch) { return; }
    const T = window.openlpTexts.get(SWITCH_TEXTS, window.openlpTexts.find(SWITCH_TEXTS));
    button.textContent = T.computer;
    button.onclick = () => app.chooseComputer();
    button.hidden = false;
    // The first apps do not have a guide
    if (!app.showGuide) { return; }
    const guide = button.cloneNode();
    guide.id = 'app-guide';
    guide.textContent = T.guide;
    guide.onclick = () => app.showGuide();
    button.after(guide);
  }
  return {isOld, isAndroid, check, invite, openInApp: openWithoutLogin, setOpenInApp, addSwitch, addComputer};
})();
