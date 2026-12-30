# flake8: noqa
"""innarisearch.py <repo> <folder for pictures>: the browser of OpenLP asks the real Innari.it to search in the words too, once. It uses a new profile."""
import sys; sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0]); import boot
def scenario(check, spin, root):
    from PySide6 import QtCore
    from openlp.core.common.applocation import AppLocation
    from openlp.core.ui import webbrowserform as w
    folder = AppLocation.get_directory(AppLocation.CacheDir); print('profile in', folder); check('a new profile', not (folder / 'web_browser').exists() and 'Roaming' not in str(folder), folder)
    if 'Roaming' in str(folder): return
    form = w.get_web_browser(); view = form.findChild(w.BrowserView); form.show()
    def js(code, world=0):
        r = []; view.page().runJavaScript(code, world, r.append)
        for _ in range(200):
            spin(30)
            if r: return r[0]
    def load():
        done = []; view.loadFinished.connect(done.append); view.load(QtCore.QUrl(w.INNARI_URL))
        for _ in range(300):
            spin(100)
            if done: break
        spin(2500)
    state = "JSON.stringify([document.cookie.includes('cercaNelCorpo=true'), localStorage.getItem('openlpSearchInWords'), localStorage.getItem('innari2026LastSearch'), [...document.querySelectorAll('input[type=checkbox]')].map(e => [e.id || e.name, e.checked])])"
    load(); print(js(state)); check('searching in the words is on', js("document.cookie.includes('cercaNelCorpo=true')") is True); view.grab().save(sys.argv[2] + '/innari_search.png')
    js("document.cookie='cercaNelCorpo=false; path=/; max-age=31536000'"); load(); print(js(state)); check('the choice of the user stays', js("document.cookie.includes('cercaNelCorpo=true')") is False)
boot.run(sys.argv[1], scenario, timeout=100)
