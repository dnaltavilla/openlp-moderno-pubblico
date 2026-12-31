# -*- mode: python -*-
"""
Describes the application for PyInstaller. It is used by bundle_app.py, which prepares the translations and the version.

Everything which OpenLP reads from its folder is put together in the folder of the libraries, where the application
looks for it. In this way the same description works on Windows and on macOS, where only libraries and signed files are
allowed beside the program.
"""
import importlib.util
import os
import sys
from fnmatch import fnmatch
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent
PREPARED = Path(os.environ['OPENLP_PREPARED'])
VERSION = (PREPARED / '.version').read_text()
IS_MAC = sys.platform == 'darwin'
# These are not needed to run, or are so big that they have to be left out also when they are installed
# PyMuPDF is only for the tests, and has another licence (AGPL)
EXCLUDES = ['tkinter', 'matplotlib', 'IPython', 'pytest', 'av', 'PyInstaller', 'hatchling', 'hatch_vcs',
            'fitz', 'pymupdf', 'setuptools_scm', 'torch', 'paddle', 'openvino', 'tensorrt', 'MNN']

datas = [(str(PREPARED / '.version'), '.'), (str(PREPARED / 'i18n'), 'i18n'), (str(ROOT / 'LICENSE'), '.')]
for path in (ROOT / 'openlp').rglob('*'):
    folder = path.parent.relative_to(ROOT / 'openlp')
    if not path.is_file() or '__pycache__' in path.parts or path.name == '.version':
        continue
    # The plugins are found by looking for their files
    if folder.parts == ('core', 'api', 'pages'):
        # These are looked for beside the modules which use them
        datas.append((str(path), str('openlp' / folder)))
    elif path.suffix != '.py' or folder.parts[:1] == ('plugins',):
        datas.append((str(path), str(folder)))

binaries = []
hiddenimports = collect_submodules('openlp') + collect_submodules('alembic') + [
    'sqlalchemy.ext.baked', 'websockets.legacy.server', 'websockets.legacy.client', 'logging.config']
datas += collect_data_files('qtawesome') + collect_data_files('alembic')
if IS_MAC:
    hiddenimports += ['Pyro5', 'applescript']
# The optional components, when they are installed
excluded = os.environ.get('OPENLP_WITHOUT', '').split(',')
for name in ('rapidocr', 'vosk', 'cyndilib', 'ctranslate2', 'sentencepiece', 'pysword', 'pymysql', 'psycopg2'):
    if name in excluded:
        EXCLUDES.append(name)
    elif importlib.util.find_spec(name):
        found = collect_all(name, exclude_datas=['**/*.pyx', '**/*.pxd', '**/*.cpp', '**/*.h', '**/*.lib'])
        datas += found[0]
        binaries += found[1]
        hiddenimports += found[2]

analysis = Analysis([str(ROOT / 'openlp' / '__main__.py')], pathex=[str(ROOT)], binaries=binaries, datas=datas,
                    hiddenimports=hiddenimports, excludes=EXCLUDES)
# Libraries for other systems or for functions which OpenLP does not use
UNUSED = ('*.NDI.Lib.UWP.*', '*.NDI.Lib.DirectShow.*', '*opencv_videoio_ffmpeg*', '*.debug.pak', '*.debug.bin')
for table in ('binaries', 'datas'):
    setattr(analysis, table, [item for item in getattr(analysis, table)
                              if not any(fnmatch(item[0], pattern) for pattern in UNUSED)])
exe = EXE(PYZ(analysis.pure), analysis.scripts, [], exclude_binaries=True, name='OpenLP', console=False, upx=False,
          icon=str(ROOT / 'resources' / 'images' / ('openlp-logo-256x256.png' if IS_MAC else 'OpenLP.ico')))
folder = COLLECT(exe, analysis.binaries, analysis.datas, upx=False, name='OpenLP')
if IS_MAC:
    BUNDLE(folder, name='OpenLP.app', icon=str(ROOT / 'resources' / 'images' / 'openlp-logo-256x256.png'),
           bundle_identifier='org.openlp.OpenLP', version=VERSION.split('.dev')[0], info_plist={
               'NSHighResolutionCapable': True,
               'NSRequiresAquaSystemAppearance': False,
               'NSAppleEventsUsageDescription':
                   'OpenLP needs to control System Events to be able control Keynote and PowerPoint',
               'NSMicrophoneUsageDescription':
                   'OpenLP listens to find the songs and the Bible references. The sound stays on this computer.',
               'NSCameraUsageDescription': 'OpenLP shows the cameras which you add to the service',
               'NSLocalNetworkUsageDescription':
                   'OpenLP is controlled by the remote, and exchanges video with other computers',
               'NSBonjourServices': ['_ndi._tcp'],
               'CFBundleDocumentTypes': [
                   {'CFBundleTypeName': 'OpenLP Service', 'CFBundleTypeRole': 'Editor',
                    'CFBundleTypeExtensions': ['osz', 'oszl']},
                   {'CFBundleTypeName': 'OpenLP Theme', 'CFBundleTypeRole': 'Viewer',
                    'CFBundleTypeExtensions': ['otz']}]})
