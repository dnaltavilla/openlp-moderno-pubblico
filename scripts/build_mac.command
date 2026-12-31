#!/bin/bash
# Creates OpenLP.app and its disk image on a Mac. Double click it in the Finder, or start it in the Terminal:
#
#     bash scripts/build_mac.command
#
# The whole folder of the project is needed, with its hidden folder ".git". Everything is free, and all that is
# downloaded stays in the folder ".venv-mac". Python 3.11 or later: https://www.python.org/downloads/macos/
set -e
cd "$(dirname "$0")/.."

if [ "$(uname)" != "Darwin" ]; then
    echo "This only works on a Mac."
    exit 1
fi
PYTHON=""
for name in python3.12 python3.13 python3.11; do
    if command -v "$name" > /dev/null; then
        PYTHON="$name"
        break
    fi
done
if [ -z "$PYTHON" ]; then
    echo "Python 3.12 is needed. Install it from https://www.python.org/downloads/macos/ and start this again."
    exit 1
fi
if ! git --version > /dev/null 2>&1; then
    echo "The developer tools of Apple are needed. Accept their installation, and start this again when it is over."
    xcode-select --install || true
    exit 1
fi

[ -d .venv-mac ] || "$PYTHON" -m venv .venv-mac
.venv-mac/bin/python -m pip install --upgrade pip
# PyICU needs more tools to be installed. OpenLP sorts without it too, so it is only used if it is easy.
# The spell checker is left out: unlike for Windows, its package for a Mac does not contain the library it needs,
# and PyInstaller stops because of it. OpenLP works without it.
.venv-mac/bin/python - > .venv-mac/requirements.txt <<'PYTHON'
import tomllib
with open('pyproject.toml', 'rb') as project_file:
    project = tomllib.load(project_file)['project']
wanted = list(project['dependencies'])
for name in ('bundle', 'ocr', 'speech', 'ndi', 'screen-sharing', 'translation', 'sword-bibles', 'mysql'):
    wanted += project['optional-dependencies'][name]
print('\n'.join(line for line in wanted if not line.startswith('PyICU')))
PYTHON
# Newer versions are not always ready for a Mac with an Intel processor, and to build them takes very long
.venv-mac/bin/python -m pip install --prefer-binary -c constraints.txt -r .venv-mac/requirements.txt
.venv-mac/bin/python -m pip install --only-binary :all: -c constraints.txt PyICU || echo "PyICU was left out."

.venv-mac/bin/python scripts/bundle_app.py --no-archive
[ -n "$CI" ] || open dist
