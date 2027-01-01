# flake8: noqa
"""singerslook.py <repo> <adb> [folder for pictures]: on an emulator, a singer chooses that only the words of OpenLP open by themselves, and the light mode in the app and in its page"""
import io, subprocess, sys, threading, time, re, tempfile
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
ADB, out = sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None; HOST = '10.0.2.2:4390'; APP = 'org.openlp.singers'
def scenario(check, spin, root):
    import pymupdf
    from PIL import Image
    from openlp.core.api import discovery
    from openlp.core.api.versions.v2.presenter import APP_PATH
    from openlp.core.common.registry import Registry
    from openlp.core.threading import run_thread
    from openlp.plugins.songs.lib.db import Song
    from openlp.plugins.songs.lib.openlyricsxml import SongXML
    r = Registry(); item = r.get('songs_plugin').media_item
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
    adb = lambda *a: thread(lambda: subprocess.run([ADB, *a], capture_output=True, timeout=90).stdout)
    def tree(): return adb('exec-out', 'uiautomator dump /sdcard/ui.xml > /dev/null; cat /sdcard/ui.xml').decode('utf-8', 'replace')
    def tap(*names, tries=10):
        for _ in range(tries):
            text = tree()
            for name in names:
                m = re.search(rf'<node[^>]*(?:text|content-desc)="{name}"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', text, re.I)
                if m: a = list(map(int, m.groups())); adb('shell', 'input', 'tap', str((a[0] + a[2]) // 2), str((a[1] + a[3]) // 2)); return name
            spin(300)
        print('NOT FOUND', names, re.findall(r'(?:text|content-desc)="([^"]+)"', text)[:30]); return None
    def pick(name):
        # What is recent is not always listed
        if not tap(name, tries=2): tap('Show roots'); tap('Downloads'); tap(name)
    def shot(name):
        if out: open(f'{out}/{name}.png', 'wb').write(adb('exec-out', 'screencap', '-p'))
    shows = lambda text, seconds=12: wait(lambda: re.search(text, tree()) is not None, seconds)
    def colour():
        picture = Image.open(io.BytesIO(adb('exec-out', 'screencap', '-p'))).convert('RGB'); red, green, blue = picture.getpixel((picture.width // 2, picture.height // 3))
        return 'red' if red > 200 and blue < 60 else 'blue' if blue > 200 and red < 60 else (red, green, blue)
    def live(title):
        ids = [s.id for s in item.plugin.manager.get_all_objects(Song) if s.title == title]
        for n in range(item.list_view.count()):
            if item.list_view.item(n).data(0x100) == ids[0]: item.list_view.setCurrentRow(n)
        item.on_live_click(); spin(300)
    for title, version in (('Primo canto', ''), ('Perché sì', ''), ('Terzo', '')):
        xml = SongXML(); [xml.add_verse_to_lyrics('v', str(v), f'{title} riga {v}') for v in (1, 2)]
        song = Song(); song.title = title; song.alternate_title = 'Altro nome' if title == 'Primo canto' else ''; song.lyrics = str(xml.extract_xml(), 'utf-8'); song.search_title = title.lower(); song.search_lyrics = 'riga'; song.verse_order = ''; song.init_on_load(); item.plugin.manager.save_object(song)
    item.on_clear_text_button_click(); item.on_search_text_button_clicked(); wait(lambda: item.list_view.count() >= 3)
    folder = tempfile.mkdtemp()
    for name, fill in (('uno', (1, 0, 0)), ('perche si', (0, 0, 1))):
        document = pymupdf.open()
        for number in range(3): page = document.new_page(); page.draw_rect((0, 0, 595, 842), fill=fill, color=fill); page.insert_text((60, 700), f'{name} pagina {number + 1}', fontsize=30, color=(1, 1, 1))
        document.save(f'{folder}/{name}.pdf'); adb('push', f'{folder}/{name}.pdf', f'/sdcard/Download/{name}.pdf'); adb('shell', f"content call --uri content://media --method scan_file --arg '/sdcard/Download/{name}.pdf'")
    apk = str(APP_PATH.parent / 'openlp-singers.apk')
    def start():
        check('installed', b'Success' in adb('install', '-r', apk)); adb('shell', 'am', 'start', '-n', f'{APP}/.MainActivity')
        tap('.*4316'); adb('shell', 'input', 'text', HOST); adb('shell', 'input', 'keyevent', '111'); tap('Connect')
    def light():
        # The bar above, the page or the sheet in the middle
        picture = Image.open(io.BytesIO(adb('exec-out', 'screencap', '-p'))).convert('L'); w, h = picture.size
        return [sum(picture.crop((int(w * .05), int(h * top), int(w * .95), int(h * bottom))).resize((20, 20)).getdata()) / 400 > 128 for top, bottom in ((.045, .09), (.55, .85))]
    def has_words():
        # The words of a page which was just made again are not always told to uiautomator, but they are drawn
        picture = Image.open(io.BytesIO(adb('exec-out', 'screencap', '-p'))).convert('L'); w, h = picture.size
        return picture.crop((0, int(h * .13), w, int(h * .3))).getextrema()[0] < 90
    adb('uninstall', APP); adb('shell', 'am force-stop com.google.android.documentsui; am force-stop com.android.documentsui'); adb('logcat', '-c'); adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'); adb('shell', 'wm', 'dismiss-keyguard')
    live('Primo canto'); start(); check('the words are there', shows('Primo canto riga 2')); check('dark at first', light() == [False, False], light()); shot('singers_dark')
    tap('My PDF'); tap('Add a PDF for this song'); pick('uno.pdf'); check('the PDF is there', wait(lambda: colour() == 'red'), colour())
    tap('More options'); tap('To open first'); check('the three choices', shows('Always the words of OpenLP')); shot('singers_first'); tap('Always the words of OpenLP')
    check('the words at once', shows('Primo canto riga 1')); live('Terzo'); shows('Terzo riga 1'); live('Primo canto'); check('and with every song', shows('Primo canto riga 1') and colour() != 'red', colour()); tap('My PDF'); check('the PDF can still be opened by hand', wait(lambda: colour() == 'red'), colour())
    live('Terzo'); check('the next song comes back to the words', shows('Terzo riga 1'))
    tap('More options'); tap('Light mode'); check('all is light', wait(lambda: light() == [True, True]), light()); check('   and the words come back alone', wait(has_words, 30)); shot('singers_light')
    tap('More options'); check('the menu offers the dark one', shows('Dark mode')); shot('singers_light_menu'); tap('My PDF files'); spin(800); check('the list is light, too', light() == [True, True] or light()[1], light()); shot('singers_light_list'); tap('Back')
    adb('shell', 'am', 'force-stop', APP); adb('shell', 'am', 'start', '-n', f'{APP}/.MainActivity'); check('both choices stay', shows('Terzo riga 1') and wait(lambda: light() == [True, True]), light()); live('Primo canto'); check('   words first', shows('Primo canto riga 1') and colour() != 'red')
    tap('More options'); tap('To open first'); tap('My PDF'); check('the PDF first again', wait(lambda: colour() == 'red'), colour()); tap('More options'); tap('Dark mode'); check('dark again, and the PDF stays', wait(lambda: light()[0] is False and colour() == 'red'), (light(), colour()))
    log = adb('logcat', '-d', '-s', 'AndroidRuntime:E', 'OpenLP:W').decode('utf-8', 'replace'); check('no crash', 'FATAL' not in log, log[-1500:])
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '0.0.0.0'}, web=True, timeout=165)
