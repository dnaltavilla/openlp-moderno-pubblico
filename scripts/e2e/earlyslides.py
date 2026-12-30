# flake8: noqa
"""earlyslides.py <repo>: what is sent to a display while its page is still loading is shown when it is ready, without errors in the page"""
import sys; sys.path.insert(0, __file__.rsplit('\\',1)[0].rsplit('/',1)[0]); import boot
def scenario(check, spin, root):
    import logging
    from openlp.core.common.registry import Registry
    from openlp.core.display.window import DisplayWindow
    errors = []
    class Keep(logging.Handler):
        def emit(self, record): errors.append(record.getMessage())
    logging.getLogger('openlp.core.display.webengine').addHandler(Keep(logging.WARNING))
    screen = Registry().get('live_controller').displays[0]; page = lambda v: [{'verse': f'V{i}', 'text': f'{v} {i}', 'footer': 'x'} for i in (1, 2, 3)]
    # The page can be asked at every moment of its loading
    for delay in (0, 20, 50, 80, 110, 140, 170, 200, 250, 300, 400):
        display = DisplayWindow(); display.resize(640, 360); display.show(); spin(delay) if delay else None
        early = not display.is_initialised; errors.clear()
        display.load_verses(page('old')); display.load_verses(page('new')); display.go_to_slide('V2'); spin(1200)
        text = display._run_javascript('Reveal.getCurrentSlide() ? Reveal.getCurrentSlide().innerText : ""', is_sync=True) or ''
        check(f'after {delay} ms ({"loading" if early else "ready"}) the last slides are shown', 'new 2' in text, repr(text[:60])); check(f'after {delay} ms no error', not errors, errors[:3])
        display.deregister_display(); display.close()
    display = DisplayWindow(); display.show(); errors.clear()
    display.set_scale(1); answer = display.run_in_display('measureTexts', ['a'], 'doesContentFit', [], is_sync=True); check('who needs an answer gets it', answer is not None, answer); spin(800); check('no error with an answer', not errors, errors[:3])
    display = DisplayWindow(can_show_startup_screen=True); display.show(); display.load_verses(page('new'))
    import json; display.alert('Avviso di prova', json.dumps({'backgroundColor': '#660000', 'location': 1, 'fontFace': 'Arial', 'fontSize': 40, 'fontColor': '#ffffff', 'timeout': 10, 'repeat': 1, 'scroll': False}))
    spin(1500); check('an alert is shown too', 'Avviso di prova' in (display._run_javascript('document.getElementById("alert-text").innerText', is_sync=True) or ''))
    check('the logo of the start does not cover them', 'new 1' in (display._run_javascript('Reveal.getCurrentSlide().innerText', is_sync=True) or '')); display.deregister_display(); display.close()
boot.run(sys.argv[1], scenario, timeout=70)
