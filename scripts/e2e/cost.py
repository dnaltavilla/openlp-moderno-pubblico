# flake8: noqa
"""cost.py <repo> <off|guests|text|text2|slides|translate> [folder with the language packages]: memory and processor of OpenLP with a live song"""
import json, os, sys, time; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import boot; MODE = sys.argv[2]; MODELS = sys.argv[3] if len(sys.argv) > 3 else ''
out = lambda name, kind: {'enabled': True, 'name': name, 'kind': kind, 'style': {}}
conf = {'core/display on monitor': True}
if MODE == 'guests': conf.update({'guests/enabled': True, 'guests/port': 4419})
if MODE in ('text', 'text2', 'slides'): conf['core/ndi outputs'] = json.dumps([out('Costo A', 'lower third' if MODE == 'slides' else 'text')] + ([out('Costo B', 'text')] if MODE == 'text2' else []))
start = time.time()
def scenario(check, spin, root):
    import psutil
    from openlp.core.common.registry import Registry
    from openlp.plugins.songs.lib.db import Song; from openlp.plugins.songs.lib import clean_song; from openlp.plugins.songs.lib.openlyricsxml import SongXML
    ready = time.time() - start - 1.5
    r = Registry(); live = r.get('live_controller'); songs = r.get('songs'); me = psutil.Process()
    x = SongXML(); [x.add_verse_to_lyrics('v', str(i), f'Signore, tu sei la mia luce {i}\nCanterò per sempre la tua bontà') for i in range(1, 5)]
    s = Song(title='Prova', lyrics=str(x.extract_xml(), 'utf-8'), search_title='', search_lyrics='', verse_order='', copyright=''); s.init_on_load(True); clean_song(songs.plugin.manager, s); songs.plugin.manager.save_object(s)
    songs.go_live(s.id); spin(4000)
    procs = lambda: [me, *me.children(recursive=True)]
    mem = lambda: sum(p.memory_info().private for p in procs()) / 1e6
    cpu = lambda: sum(sum(p.cpu_times()[:2]) for p in procs())
    def measure(ms, step=None):
        c, t = cpu(), time.time()
        for _ in range(ms // 1000): spin(1000); step and step()
        return round((cpu() - c) / (time.time() - t) * 100, 1)
    idle = measure(8000); moving = measure(8000, lambda: live.on_slide_selected_next(True)); m = mem()
    text = f'COST {MODE}: start {ready:.1f} s, memory {m:.0f} MB, processor idle {idle} %, one slide a second {moving} % (100 % = one core), threads {me.num_threads()}'
    if MODE == 'translate':
        from pathlib import Path; from openlp.core.lib import translation as tr
        tr.get_packages_path = lambda: Path(MODELS); manager = r.get('translation_manager'); r.get('settings').setValue('translation/source', 'it'); peak = [m]; c, t = cpu(), time.time(); live.translate_item('en')
        while live.service_item.translation_language != 'en' and time.time() - t < 30: spin(20); peak.append(mem())
        took = time.time() - t; used = cpu() - c; spin(3000); text += f'; translation {took:.1f} s, {used:.1f} s of processor, peak +{max(peak) - m:.0f} MB, afterwards +{mem() - m:.0f} MB'
    print(text)
    for p in procs(): print('  PROC', p.name(), next((a for a in p.cmdline() if a.startswith('--type')), ''), round(p.memory_info().private / 1e6))
    print('  LOADED', [n for n in ('ctranslate2', 'sentencepiece', 'cyndilib', 'numpy', 'rapidocr', 'vosk', 'onnxruntime', 'cv2', 'fitz') if n in sys.modules])
boot.run(sys.argv[1], scenario, settings=conf, timeout=80)
