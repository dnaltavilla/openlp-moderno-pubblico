# Architecture

Python 3.10 or later, PySide6 (Qt Widgets and WebEngine), SQLAlchemy and Alembic, Flask with waitress, websockets. The web pages are plain HTML and JavaScript, the Android apps plain Java.

## Where to look

| Part | Files | Tests |
|---|---|---|
| Start, look | `openlp/core/app.py`, `openlp/core/ui/style.py` | `tests/openlp_core/ui` |
| Main window, panels | `openlp/core/ui/mainwindow.py`, `openlp/core/widgets/docks.py` | `tests/openlp_core/ui`, `.../widgets` |
| Shared objects, events | `openlp/core/common/registry.py` | `tests/openlp_core/common` |
| Settings, shortcuts | `openlp/core/common/settings.py` | `tests/openlp_core/common` |
| Live and preview | `openlp/core/ui/slidecontroller.py` | `tests/openlp_core/ui/test_slidecontroller.py` |
| Service | `openlp/core/ui/servicemanager.py`, `openlp/core/lib/serviceitem.py` | `test_servicemanager.py`, `test_serviceitem.py` |
| Projection | `openlp/core/display/window.py`, `render.py`, `screens.py`, `html/display.js` | `tests/openlp_core/display`, `tests/js` |
| Songs | `openlp/plugins/songs/lib/db.py`, `mediaitem.py`, `forms/editsongform.py` | `tests/openlp_plugins/songs` |
| Versions and duplicates of songs | `openlp/plugins/songs/lib/versions.py`, `duplicates.py`, `mergerules.py`, `forms/duplicatesform.py` | `test_duplicates.py`, `test_mergerules.py` |
| Import of songs | `openlp/plugins/songs/lib/importer.py`, `importers/` | `tests/openlp_plugins/songs` |
| Bibles | `openlp/plugins/bibles/lib/__init__.py`, `mediaitem.py` | `tests/openlp_plugins/bibles` |
| Presentations | `openlp/plugins/presentations/lib/powerpointcontroller.py` and the other controllers | `tests/openlp_plugins/presentations` |
| Server for the devices | `openlp/core/api/` | `tests/openlp_core/api` |
| Audio and video | `openlp/core/ui/media/` | `tests/openlp_core/ui/media` |
| NDI | `openlp/core/lib/ndi.py`, `openlp/core/ui/streammanager.py` | `scripts/e2e/ndi*.py` |
| Listening | `openlp/core/ui/listeningform.py` | `scripts/e2e/listen.py`, `sing.py` |
| Installers | `scripts/bundle_app.py`, `installer.iss`, `build_mac.command` | `scripts/e2e/installer.py`, `bundled.py` |

## How things flow

- **From a song to the screen:** `Song.lyrics` (XML), `SongMediaItem.generate_slide_data`, `ServiceItem.slides`, `display_slides` and `rendered_slides`, `SlideController`, `DisplayWindow` (`display.js`).
- **From a verse to slides:** one verse can make several slides, and can come more than once (`verse_order`). The labels of the slides use the *translated* tags: in some languages two kinds of verse start with the same letter.
- **Saving a song:** `clean_song`, `DBManager.save_object`, then the event `song_changed`.
- **Devices:** `openlp/core/api/versions/v2` answers to the pages in `openlp/core/api/pages`. The changes of the live arrive through `websockets.py`. The apps for Android show the same pages, and add what a browser cannot do.
- **Presenting from a device:** `presenter.html`, `api/versions/v2/presenter.py`, `core/lib/presenter.py`. PDF files and pictures become images, PowerPoint is driven by the plugin of the presentations.
- **Shared screen:** `core/lib/screenshare.py` only carries the messages which start the connection. The pictures and the sound go directly between the device and the computer, with WebRTC.
- **Translation:** `core/lib/translation.py` has the packages and services, `core/ui/translationmanager.py` a queue in a thread. The result is in `slide['translation']`.
- **Listening:** `Microphone`, `RecognitionWorker` (Vosk), `CandidateFinder`, then `SlideController`. The sound never leaves the computer.
- **Outputs:** every screen gets the same content (`SlideController.displays`). `NdiDisplay` is one more display with its own theme. Outputs with only text are drawn by `core/lib/textoutput.py`.

## Rules which avoid problems

- **Threads:** Flask and the WebSocket server do not run in the thread of the interface. Reach the interface with signals of Qt or `run_in_gui_thread`, and read the settings with `settings_thread`.
- **Slides** are made with WebEngine, only in the thread of the interface. Never wait for an answer of a page inside a signal of the same page: on macOS it only arrives afterwards.
- **The live comes first:** nothing in the path of the slides may wait for the network.
- **Finished program:** `AppLocation.AppDir` is the folder of the libraries, `ProgramDir` the one of the executable. A package which is loaded by name has to be in `scripts/bundle_app.spec` too.

## Access from the devices

The server listens on the whole local network, without encryption, except for the shared screen. A new installation asks for a password, which is random. Without access a device can only read. `login_required` checks nothing when the user switched the access off; songs and presentations use `get_login_problem`, which always asks for it. A device can also enter with a code shown by the computer, which works once and for five minutes, or with a request which is approved on the computer.
