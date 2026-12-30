# flake8: noqa
"""installer.py <setup program> <empty folder>: install for the current user, start, update, uninstall (Windows).
OpenLP must not be installed already. The data of the user is only looked at, to check that nothing touches it."""
import json, os, subprocess, sys, time, winreg
from pathlib import Path
setup, folder = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(); app = folder / 'Open LP è'
UNINSTALL = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{CAD955CA-2CC9-4A58-BAC5-4D051614AEA2}_is1'
fails = []
def check(name, ok, info=''): print('PASS' if ok else 'FAIL', name, '' if ok else info, flush=True); ok or fails.append(name)
def registry(path, name=''):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key: return winreg.QueryValueEx(key, name)[0]
    except OSError: return None
def data():
    root = Path(os.environ['APPDATA']) / 'openlp'
    return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file() and p.name != 'error.log'}  # OpenLP empties that file whenever it starts
def run(*command): start = time.time(); code = subprocess.run([str(c) for c in command], timeout=900).returncode; print(f'     {time.time() - start:.0f} s'); return code
def install(language): return run(setup, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/LANG={language}', '/TASKS=desktopicon', f'/DIR={app}', f'/LOG={folder / "install.log"}')
def components():
    report = folder / 'report.json'; subprocess.run([str(app / 'OpenLP.exe'), '--check-components', str(report)], timeout=90, cwd=folder); found = json.loads(report.read_text(encoding='utf-8')); report.unlink(); return [(k, v) for k, v in found.items() if v]
if registry(UNINSTALL, 'DisplayName') or app.exists(): sys.exit('OpenLP is already installed')
folder.mkdir(parents=True, exist_ok=True); before = data(); shell = __import__('win32com.client').client.Dispatch('WScript.Shell')
menu, desktop = Path(shell.SpecialFolders('Programs')) / 'OpenLP.lnk', Path(shell.SpecialFolders('Desktop')) / 'OpenLP.lnk'
if menu.exists() or desktop.exists(): sys.exit('There is already an icon of OpenLP')
check('installs', install('it') == 0); check('program', (app / 'OpenLP.exe').is_file())
check('icons', menu.exists() and desktop.exists() and Path(shell.CreateShortcut(str(menu)).TargetPath) == app / 'OpenLP.exe', (menu, desktop))
check('in the list of the programs', registry(UNINSTALL, 'DisplayName') == 'OpenLP' and registry(UNINSTALL, 'DisplayVersion'), registry(UNINSTALL, 'DisplayName'))
check('services open with it', registry(r'Software\Classes\OpenLP.Service\shell\open\command') == f'"{app / "OpenLP.exe"}" "%1"' and registry(r'Software\Classes\OpenLP.Service') == 'Scaletta di OpenLP', registry(r'Software\Classes\OpenLP.Service\shell\open\command'))
wrong = components(); check('all the components work', not wrong, wrong)
old = app / '_internal' / 'openlp' / 'old.py'; old.write_text('raise RuntimeError'); check('updates', install('en') == 0); check('nothing old remains', not old.exists() and (app / 'OpenLP.exe').is_file())
wrong = components(); check('works after the update', not wrong, wrong)
if len(sys.argv) > 3: code = run(sys.executable, Path(__file__).with_name('bundled.py'), Path(__file__).parents[2], sys.argv[3], app / 'OpenLP.exe'); check('it can be used', code == 0)
check('uninstalls', run(app / 'unins000.exe', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') == 0)
for _ in range(60):
    if not app.exists(): break
    time.sleep(1)
check('nothing remains', not app.exists() and not menu.exists() and not desktop.exists() and registry(UNINSTALL, 'DisplayName') is None and registry(r'Software\Classes\OpenLP.Service') is None and registry(r'Software\Classes\.osz\OpenWithProgids', 'OpenLP.Service') is None, [str(p) for p in app.rglob('*')][:5] if app.exists() else (menu.exists(), desktop.exists()))
check('the data of the user is as it was', data() == before, set(data().items()) ^ set(before.items()))
print('RESULT', 'FAILED ' + str(fails) if fails else 'ALL PASSED'); sys.exit(bool(fails))
