# flake8: noqa
"""singersapp.py <repo> <adb> <folder for pictures, or -> <1|2>: part 2 needs what part 1 has left. on an emulator, a singer gives a PDF to a song, and it opens when the song comes. Then all is exported, the app is installed again, and it is imported"""
import io, subprocess, sys, threading, time, re, tempfile
sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
ADB, out = sys.argv[2], sys.argv[3] if sys.argv[3] != '-' else None; PART = sys.argv[4]; HOST = '10.0.2.2:4390'; APP = 'org.openlp.singers'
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
    if PART == '1': adb('uninstall', APP)
    adb('shell', 'am force-stop com.google.android.documentsui; am force-stop com.android.documentsui'); adb('logcat', '-c'); adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'); adb('shell', 'wm', 'dismiss-keyguard'); adb('shell', 'rm -f /sdcard/Download/OpenLP-*.zip')
    live('Primo canto')
    if PART == '1':
        start()
        check('the words are there', shows('Primo canto riga 2')); shot('singers_words')
        tap('My PDF'); check('it tells that there is no PDF', shows('No PDF for “Primo canto”')); shot('singers_empty')
        tap('Add a PDF for this song'); pick('uno.pdf'); check('the PDF is there at once', wait(lambda: colour() == 'red'), colour()); shot('singers_pdf')
        live('Terzo'); check('a song without a PDF shows the words', shows('Terzo riga 1'))
        tap('More options'); tap('My PDF files'); tap('Add PDF'); pick('perche si.pdf'); check('the song is found by the name of the file', shows('text="Perché sì"')); shot('singers_dialog'); tap('Save')
        check('both are in the list', shows('Perché sì') and 'Primo canto' in tree()); shot('singers_list'); tap('Back')
        live('Perché sì'); check('its PDF opens alone', wait(lambda: colour() == 'blue'), colour())
        live('Primo canto'); check('   and the one of the next song', wait(lambda: colour() == 'red'), colour())
    else:
        check('an app which was open before OpenLP connects alone', wait(lambda: colour() == 'red', 25), colour()); shot('singers_later')
        tap('Words'); check('the words can still be read', shows('Primo canto riga 1')); spin(6000); check('   and they stay', 'riga 1' in tree())
        tap('My PDF'); wait(lambda: colour() == 'red'); size = adb('shell', 'wm', 'size').decode().split()[-1].split('x'); x, y = int(size[0]) // 4, int(size[1]) * 3 // 4
        def white():
            # Where the words of the page are
            picture = Image.open(io.BytesIO(adb('exec-out', 'screencap', '-p'))).convert('RGB'); picture = picture.crop((0, picture.height // 10, picture.width, picture.height * 9 // 10)); box = picture.getchannel('G').point(lambda v: 255 if v > 200 else 0).getbbox(); return box or (0, 0, 0, 0)
        start_box = white(); adb('shell', 'input keyevent KEYCODE_PAGE_DOWN'); spin(900); check('a pedal turns the page at the first time', white()[1] != start_box[1], (start_box, white())); adb('shell', 'input keyevent KEYCODE_PAGE_UP'); spin(900); check('   and back', white() == start_box, (start_box, white()))
        twice = f'input tap {x} {y}; sleep 0.08; input tap {x} {y}'; adb('shell', twice); spin(1200); shot('singers_zoom'); big = white(); check('two taps make it bigger', big != start_box, (start_box, big)); adb('shell', twice); spin(1200); check('   and normal again', white() == start_box, (start_box, white()))
        tap('More options'); tap('My PDF files'); tap('Export'); tap('Save'); check('exported', wait(lambda: b'.zip' in adb('shell', 'ls /sdcard/Download /sdcard/Documents'))); spin(800)
        print('--- another phone'); adb('uninstall', APP); live('Terzo'); start(); shows('Terzo riga 1'); tap('More options'); tap('My PDF files'); check('nothing is there', shows('No PDF yet'))
        tap('Import'); pick(r'OpenLP-.*\.zip'); check('imported', shows('Perché sì') and 'Primo canto' in tree()); tap('Import'); pick(r'OpenLP-.*\.zip'); check('again: it asks before replacing', shows('already have a PDF here: 2')); shot('singers_import'); tap('Keep mine')
        tap('Back'); live('Primo canto'); check('the PDF opens there too', wait(lambda: colour() == 'red'), colour())
        adb('shell', 'am', 'force-stop', APP); adb('shell', 'am', 'start', '-n', f'{APP}/.MainActivity'); check('it connects alone the next time', wait(lambda: colour() == 'red', 20), colour())
    log = adb('logcat', '-d', '-s', 'AndroidRuntime:E', 'OpenLP:W').decode('utf-8', 'replace'); check('no crash', 'FATAL' not in log, log[-1500:])
boot.run(sys.argv[1], scenario, {'api/password': 'prova-e2e', 'api/port': 4390, 'api/websocket port': 4391, 'api/ip address': '0.0.0.0'}, web=True, timeout=165)
