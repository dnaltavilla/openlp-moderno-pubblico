# flake8: noqa
"""singersinnari.py <repo> <adb> <folder for pictures, or -> <1|2|3>: each part needs what the one before has left. On an emulator with the Internet, the app for the singers shows the real page of Innari.it of the song which is live. It only reads the site: nobody logs in, and nothing is sent to a group"""
import io, re, socket, subprocess, sys, tempfile, threading, time
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
ADB, out = sys.argv[2], sys.argv[3] if sys.argv[3] != '-' else None; PART = sys.argv[4]; HOST = '10.0.2.2:4390'; APP = 'org.openlp.singers'
def scenario(check, spin, root):
    import pymupdf
    from PIL import Image
    from openlp.core.api.versions.v2.presenter import APP_PATH
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib import innari
    from openlp.plugins.songs.lib.db import Song
    from openlp.plugins.songs.lib.openlyricsxml import SongXML
    item = Registry().get('songs_plugin').media_item
    def thread(function):
        result = {}; t = threading.Thread(target=lambda: result.update(r=function())); t.start()
        while t.is_alive(): spin(20)
        return result.get('r')
    def wait(function, seconds=15):
        end = time.time() + seconds
        while time.time() < end:
            if function(): return True
            spin(150)
        return False
    def adb(*a):
        def run():
            # The emulator sometimes does not answer at all
            for _ in range(3):
                try: return subprocess.run([ADB, *a], capture_output=True, timeout=40).stdout
                except subprocess.TimeoutExpired: print('adb again', a[:3], flush=True)
            return b''
        return thread(run)
    def tree(): return adb('exec-out', 'uiautomator dump /sdcard/ui.xml > /dev/null; cat /sdcard/ui.xml').decode('utf-8', 'replace')
    def tap(*names, tries=10):
        for _ in range(tries):
            text = tree()
            for name in names:
                m = re.search(rf'<node[^>]*(?:text|content-desc)="{name}"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', text, re.I)
                if m: a = list(map(int, m.groups())); adb('shell', 'input', 'tap', str((a[0] + a[2]) // 2), str((a[1] + a[3]) // 2)); return name
            spin(300)
        print('NOT FOUND', names, re.findall(r'(?:text|content-desc)="([^"]+)"', text)[:40]); return None
    def pick(name):
        if not tap(name, tries=2): tap('Show roots'); tap('Downloads'); tap(name)
    def shot(name):
        if out: open(f'{out}/{name}.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    shows = lambda text, seconds=25: wait(lambda: re.search(text, tree(), re.I) is not None, seconds)
    selected = lambda: (re.findall(r'text="(Words|My PDF|Innari\.it)"[^>]*selected="true"', tree(), re.I) or [''])[0].lower()
    comes = lambda tab, seconds=25: wait(lambda: selected() == tab.lower(), seconds)
    def is_red():
        try: picture = Image.open(io.BytesIO(adb('exec-out', 'screencap', '-p'))).convert('RGB'); red, green, blue = picture.getpixel((picture.width // 2, picture.height // 3))
        except OSError: return False  # The emulator was too busy for a picture
        return red > 200 and blue < 60
    def live(title):
        ids = [s.id for s in item.plugin.manager.get_all_objects(Song) if s.title == title]
        for n in range(item.list_view.count()):
            if item.list_view.item(n).data(0x100) == ids[0]: item.list_view.setCurrentRow(n)
        item.on_live_click(); spin(300)
    found = []
    for song in thread(lambda: innari.search('santo')):
        if song['title'].lower() not in [other['title'].lower() for other in found] and re.fullmatch(r"[\w ]{8,30}", song['title']): found.append(song)
    first, second, third, fourth = found[:4]; print('the site has', first['id'], second['id'], third['id'])
    word = lambda song: re.escape(song['title'])
    for title, number in (('Solo sito', first['id']), ('Con spartito', second['id']), ('Terzo sito', third['id']), ('Mai aperto', fourth['id']), ('Senza nulla', None)):
        xml = SongXML(); [xml.add_verse_to_lyrics('v', str(v), f'{title} riga {v}') for v in (1, 2)]
        song = Song(); song.title = title; song.alternate_title = ''; song.comments = f'{innari.BASE_URL}?iddoc={number}' if number else ''; song.lyrics = str(xml.extract_xml(), 'utf-8'); song.search_title = title.lower(); song.search_lyrics = 'riga'; song.verse_order = ''; song.init_on_load(); item.plugin.manager.save_object(song)
    item.on_clear_text_button_click(); item.on_search_text_button_clicked(); wait(lambda: item.list_view.count() >= 5)
    folder = tempfile.mkdtemp(); document = pymupdf.open(); page = document.new_page(); page.draw_rect((0, 0, 595, 842), fill=(1, 0, 0), color=(1, 0, 0)); document.save(f'{folder}/spartito.pdf')
    adb('push', f'{folder}/spartito.pdf', '/sdcard/Download/spartito.pdf'); adb('shell', "content call --uri content://media --method scan_file --arg '/sdcard/Download/spartito.pdf'")
    # Only the site is away: OpenLP is still there, as in a church without the Internet
    adb('root'); adb('wait-for-device'); address = socket.gethostbyname('innari.it')
    def block(is_blocked):
        for _ in range(4): adb('shell', f'iptables -D OUTPUT -d {address} -j DROP 2> /dev/null')
        if is_blocked: adb('shell', f'iptables -I OUTPUT -d {address} -j DROP')
    block(False); adb('shell', 'am', 'force-stop', APP); adb('logcat', '-c'); adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'); adb('shell', 'wm', 'dismiss-keyguard')
    if PART == '1':
        adb('uninstall', APP); live('Senza nulla')
        check('installed', b'Success' in adb('install', '-r', str(APP_PATH.parent / 'openlp-singers.apk'))); adb('shell', 'am', 'start', '-n', f'{APP}/.MainActivity')
        tap('.*4316'); adb('shell', 'input', 'text', HOST); adb('shell', 'input', 'keyevent', '111'); tap('Connect')
        check('a song without anything shows the words', shows('Senza nulla riga 1') and selected() == 'words', selected()); check('   and the tab of the site is there', 'innari.it' in tree().lower()); shot('innari_words')
        live('Solo sito'); check('a song without a PDF opens on the site', comes('innari.it')); check('   with its own page', shows(word(first))); spin(2500); shot('innari_page')
        live('Con spartito'); check('the next song follows, also when it is the site again', comes('innari.it') and shows(word(second)))
        tap('My PDF'); tap('Add a PDF for this song'); pick('spartito.pdf'); check('a PDF is given to it', wait(is_red))
        live('Senza nulla'); check('nothing: the words again', comes('words')); tap(r'Innari\.it'); check('   and the tab tells that it is not linked', shows('is not linked')); shot('innari_missing')
        live('Con spartito'); check('with both the PDF opens first', wait(is_red) and selected() == 'my pdf'); spin(4000); check('   and stays', is_red())
        tap('More options'); tap('To open first'); spin(700); shot('innari_choice'); tap(r'Innari\.it'); check('the site first: it opens at once', comes('innari.it') and shows(word(second)))
        live('Solo sito'); comes('innari.it'); shows(word(first)); live('Con spartito'); check('   and for the next songs', comes('innari.it') and shows(word(second)))
        tap('Words'); check('the words can be chosen', shows('Con spartito riga 1')); spin(6000); check('   and stay', selected() == 'words', selected())
    elif PART == '2':
        live('Solo sito'); adb('shell', 'am', 'start', '-n', f'{APP}/.MainActivity'); check('the choice is remembered', comes('innari.it', 40) and shows(word(first)))
        print('--- quick changes')
        for title in ('Solo sito', 'Con spartito', 'Senza nulla', 'Con spartito', 'Solo sito'): live(title)
        check('the last song wins', comes('innari.it') and shows(word(first))); spin(5000); check('   and stays', re.search(word(first), tree(), re.I) and not re.search(word(second), tree(), re.I))
        print('--- without the Internet'); block(True)
        live('Con spartito'); check('the site shows a song which it has kept', comes('innari.it', 30) and shows(word(second)))
        # A new device: the site has kept nothing yet
        adb('shell', 'am', 'force-stop', APP); adb('shell', f'rm -rf /data/data/{APP}/app_webview /data/data/{APP}/cache/*'); adb('shell', 'am', 'start', '-n', f'{APP}/.MainActivity')
        check('without it there is the PDF', wait(is_red, 30)); spin(20000); check('   and it stays', is_red())
        live('Mai aperto'); check('   or the words', comes('words') and shows('Mai aperto riga 1')); spin(20000); check('   which stay', selected() == 'words', selected())
        tap(r'Innari\.it'); check('the tab tells it', shows('can not be reached', 30)); shot('innari_offline')
        block(False); tap('Innari.it can not be reached[^"]*'); check('it can be tried again', shows(word(fourth), 40)); shot('innari_again')
    else:
        # Only something is written. The login itself is never sent.
        live('Solo sito'); adb('shell', 'am', 'start', '-n', f'{APP}/.MainActivity'); comes('innari.it', 40)
        shows(word(first)); tap('Solo tecnici')
        for title, song in (('Con spartito', second), ('Terzo sito', third)): live(title); shows(word(song)); spin(1500)
        check('the site offers its login', shows('Accedi con Google')); shot('innari_login')
        tap('Accedi con Google'); check('the login of Google is explained', shows('Google does not allow')); shot('innari_google'); tap('Close')
        # The site closes its window then, and offers it again in another session
        adb('shell', 'am', 'force-stop', APP); adb('shell', 'am', 'start', '-n', f'{APP}/.MainActivity'); shows(word(third), 40)
        for title, song in (('Con spartito', second), ('Solo sito', first)): live(title); shows(word(song)); spin(1500)
        shows('Accedi con Google')
        m = re.search(r'class="android.widget.EditText"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tree())
        if m: x1, y1, x2, y2 = map(int, m.groups()); adb('shell', 'input', 'tap', str((x1 + x2) // 2), str((y1 + y2) // 2)); spin(800); adb('shell', 'input', 'text', 'prova')
        check('a name can be written', 'prova' in tree()); shot('innari_writing')
        live('Terzo sito'); spin(8000); check('the next song waits while somebody logs in', 'prova' in tree()); started = time.time()
        check('   but not for ever', shows(word(third), 75) and 'prova' not in tree()); print('after', round(time.time() - started), 's')
    log = adb('logcat', '-d', '-s', 'AndroidRuntime:E').decode('utf-8', 'replace'); check('no crash', f'Process: {APP}' not in log, log[-1500:])
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '0.0.0.0', 'core/language': 'it'}, web=True, timeout=280)
