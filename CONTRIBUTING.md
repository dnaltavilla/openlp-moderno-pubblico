# Contributing

Corrections, translations and new functions are welcome. This page tells how to get from a copy of the code to a change which works.

## What you need

- [Python](https://www.python.org/downloads/) 3.10 or later. The installers are made with 3.12, which is the safest choice.
- [Git](https://git-scm.com/).
- Windows 10 or later, macOS, or Linux.

On Linux the libraries of the system which Qt and PyICU need are listed in `.github/workflows/build.yml`, in the step "Install the libraries of the system".

## Start it from the code

```
python -m venv .venv
.venv\Scripts\activate          (on macOS and Linux: source .venv/bin/activate)
pip install -c constraints.txt -e ".[bundle,screen-sharing,test]"
python run_openlp.py
```

Some functions need more packages. Add their names to the list between the brackets:

| Name | Function |
|---|---|
| `ocr` | Songs and services from a photo |
| `speech` | Recognition of Bible verses and songs from the voice |
| `ndi` | NDI inputs and outputs. The package contains the NDI library, which is not free software |
| `screen-sharing` | Screen and sound of a phone, tablet or computer. The tests need it |
| `translation` | Translation without a connection |
| `spellcheck`, `sword-bibles`, `mysql` | Spell checker, SWORD Bibles, databases on a server |

OpenLP starts without them too, and only leaves out what is missing.

**Your data.** Started like this, the program uses the same settings and songs as an installed OpenLP. To keep them apart, use a folder of its own:

```
python run_openlp.py -p -P <an empty folder>
```

**The version** comes from the tags of Git. If you downloaded a ZIP file, or your copy has no tags, set it by hand before starting, installing or building:

```
$env:SETUPTOOLS_SCM_PRETEND_VERSION = '4.0rc2'      (PowerShell)
export SETUPTOOLS_SCM_PRETEND_VERSION=4.0rc2        (macOS and Linux)
```

## Test it

Unit tests, and the style of the code. On Windows change `APPDATA` first: some tests write into the folder of the data.

```
$env:QT_QPA_PLATFORM = 'offscreen'; $env:APPDATA = "$env:TEMP\openlp-test"      (PowerShell)
export QT_QPA_PLATFORM=offscreen                                                (macOS and Linux)

python -m pytest tests --disable-warnings --deselect tests/openlp_plugins/songs/forms/test_editverseform.py::test_exec
python -m flake8 openlp tests
```

`test_exec` opens a window and waits for somebody to close it.

The scripts in `scripts/e2e` start the real program with temporary data and use it like a person does. What each one checks, and which arguments it takes, is in [documentation/checks.md](documentation/checks.md). For most of them it is the folder of the code:

```
python scripts/e2e/duplicates.py .
```

They were written on Windows. Start one at a time, or give each one another port in `OPENLP_E2E_PORT`. Some need PowerPoint, a microphone, an Android emulator or a finished program.

The tests of `display.js` need Node.js and pnpm: `pnpm install`, `pnpm test`, `pnpm lint`.

## Build it

PyInstaller only builds for the system on which it runs.

| System | Command | Result, in `dist` |
|---|---|---|
| Windows | `pip install -c constraints.txt ".[bundle,ocr,speech,ndi,screen-sharing,translation,spellcheck,sword-bibles,mysql]"`, then `python scripts/bundle_app.py` | Installer. [Inno Setup 6](https://jrsoftware.org/isinfo.php) is needed |
| macOS | `bash scripts/build_mac.command` | Disk images |
| Linux | like Windows, without `spellcheck` | Folder with the program |

`constraints.txt` holds the versions of the libraries which were tested. The build stops if others are installed; `--other-versions` allows them.

To put the Android apps into the program, copy the two files of `android/prebuilt` into `openlp/core/api/pages` before building.

On GitHub, the workflow `build` does all of this for the three systems and publishes a release. In your own copy (fork): *Actions*, *build*, *Run workflow*, then write the version.

### The apps for Android

`python scripts/build_android.py` builds both apps. It needs a JDK 17 or later, the Android SDK and Gradle 8.13 or later.

The first time it makes a key of your own in `android/signing`. Keep it, and never publish it. Android only updates an app with one which was signed with the same key. The key of the published apps is not in this repository, so your build cannot replace an app which is already installed: uninstall that one first.

## Change it

- Follow the style of the code around your change. Lines have at most 120 characters.
- Add a test which fails without your change.
- Every text for the user goes through `translate()` in Python, or `openlp/core/api/pages/translations.js` in the web pages. English is the language of the code. The translations are in `resources/i18n`.
- Windows and web pages are only touched from the thread of the interface. See [the architecture](documentation/architecture.md).
- Nothing which changes data may be open to a device without access. Sound and pictures of the users stay on the local network.
- Use only libraries and pictures whose licence fits the GPL, version 3 or later. Do not add songs or Bibles which are protected by copyright.
- After changing an address of the server or a script in `scripts/e2e`, run `python scripts/make_docs.py documentation`.
- After changing `resources/images`, run `scripts/generate_resources.sh`, which makes `openlp/core/resources.py`.

## Propose it

1. Make a fork, and a branch for your change.
2. Test it, also by hand in the program.
3. Open a pull request. Tell what changes for the user, how you tested it and on which system.

For a problem, open an issue with the version, the system, what you did and what happened. Look into the log before you attach it: it can contain names of songs, files and devices.

Your contribution is published under the licence of the project, the GNU GPL, version 3 or later.
