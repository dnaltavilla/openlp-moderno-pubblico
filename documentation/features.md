# Functions of this version, and where they are

What this version adds to OpenLP, with the files to begin with and the checks which use them. The paths start at `openlp/`. The checks are in `scripts/e2e` and described in [checks.md](checks.md). How the parts work together is in [architecture.md](architecture.md), what does not work or was never tried in [limits.md](limits.md).

## Songs

| Function | Files | Checks |
|---|---|---|
| Change a verse in the list of the slides | `core/widgets/slideeditor.py`, `plugins/songs/lib/verseedit.py` | `inline` |
| Order of the verses, also only for this time | `core/lib/verseorder.py`, `core/widgets/versebar.py` | `verses` |
| One to six lines per slide, with the progress | `core/lib/slidelines.py`, `core/widgets/verseprogress.py` | `lines`, `linesweb` |
| Long texts in parts, or with their own lines | `core/lib/textblocks.py`, `core/display/html/display.js` | `parts`, `fit`, `keeplines` |
| Versions of one song | `plugins/songs/lib/versions.py`, `forms/songversionsform.py`, `forms/joinversionsform.py` | `versions`, `versionsweb` |
| Duplicates: three rules (text, title, song for Innari.it), choices for one song, merge, divide, undo, delete. The database is copied first | `plugins/songs/lib/duplicates.py`, `mergerules.py`, `forms/duplicatesform.py` | `duplicates`, `duplicatesreal` |
| Song books which are not listed. The names are in the table `metadata` | `plugins/songs/lib/hiddenbooks.py`, `quicksearch.py` | `hiddenbooks` |
| History of the changes, in a file of its own, `songs/history.sqlite` | `plugins/songs/lib/songhistory.py`, `forms/songhistoryform.py` | `temporary` |
| Songs from a text or a picture | `plugins/songs/lib/textstructure.py`, `textcleanup.py`, `ocr.py`, `forms/textimportform.py` | `ocr` |
| A service from a picture of its plan | `core/ui/servicepictureform.py`, `plugins/songs/lib/titlefinder.py`, `plugins/bibles/lib/writtenreference.py` | `servicepicture` |
| Browser which imports songs and pictures | `core/ui/webbrowserform.py`, `core/lib/webimport.py` | `web` |
| Innari.it: read songs and collections, share what is live. Only offered in Italian | `plugins/songs/lib/innari.py`, `innarisite.py`, `innarisync.py`, `forms/innariform.py` | `innari`, `innaribook`, `innarisync` |

## Voice

| Function | Files | Checks |
|---|---|---|
| Bible verses which are named, in seven languages (Vosk) | `core/lib/speech.py`, `plugins/bibles/lib/spokenreference.py`, `spokenwords.py` | `listen` |
| The song which is sung (Whisper) | `core/lib/singing.py`, `plugins/songs/lib/songfinder.py`, `verseindex.py` | `sing` |
| The panel for both | `core/ui/listeningform.py`, `core/widgets/fitting.py` | `listen`, `narrow` |

The models are downloaded once, when the user asks for it. They are not in this repository.

## Translation

| Function | Files | Checks |
|---|---|---|
| Packages and services | `core/lib/translation.py`, `core/ui/translationmanager.py`, `translationform.py`, `translationtab.py` | `translate`, `centering` |
| Hebrew which is written with Latin letters | `core/lib/hebrew.py`, `hebrewwords.py`, `hebrewsongs.py`, data in `core/lib/json` | `hebrew` |
| Page for the guests in their language, with their own Bible | `core/lib/guests.py`, `core/ui/guestmanager.py`, `core/api/pages/guests.html`, `plugins/bibles/lib/otherbibles.py` | `guests`, `guestbible` |

## Phones and tablets

| Function | Files | Checks |
|---|---|---|
| Remote | `core/api/pages/remote.html` | `newremote`, `custom`, `remotefit`, `remoteload`, `tapchoice` |
| Pages for the singers, the stage and the chords | `core/api/pages/singers.html`, `stage.html` | `stageview` |
| Editor of songs | `core/api/pages/song-editor.html`, `core/api/versions/v2/songs.py` | `phonepages`, `remote` |
| Access with a request, a code or a password | `core/api/access.py`, `pairing.py`, `devices.py`, `pages/login.js` | `access`, `accesssettings`, `devicename` |
| Who is connected, and what happens when OpenLP is closed | `core/api/presence.py`, `pages/connection.js` | `connection`, `closing` |
| Why a request did not work | `core/ui/notices.py` | `notices` |
| Texts of the pages in all languages | `core/api/pages/translations.js` | `languages` |

## Presentations and sharing

| Function | Files | Checks |
|---|---|---|
| Present a file from a phone or tablet | `core/api/pages/presenter.html`, `core/api/versions/v2/presenter.py`, `core/lib/presenter.py` | `presenter`, `office`, `insync`, `notes`, `temporary` |
| PowerPoint: animations, videos, stop and go on | `plugins/presentations/lib/powerpointcontroller.py`, `core/ui/showpicture.py`, `core/widgets/showbar.py` | `showbar`, `pauseplace`, `videos`, `muteclose` |
| LibreOffice | `plugins/presentations/lib/officebridge.py`, `officeclient.py` | `office` |
| Make a part of the slide bigger | `core/ui/slidezoom.py` | `zoom` |
| Screen and sound of another device | `core/lib/screenshare.py`, `core/ui/screenshareform.py`, `core/api/pages/screen-share.html` | `screen`, `present`, `freeze`, `twosharers`, `sharesound` |

## Livestream and outputs

| Function | Files | Checks |
|---|---|---|
| Up to eight NDI outputs with their own look | `core/lib/ndi.py`, `core/display/ndidisplay.py`, `core/lib/textoutput.py`, `core/ui/streammanager.py`, `streamtab.py` | `ndi`, `ndistyle`, `ndibible`, `ndilines` |
| Inputs from NDI and OBS | `core/ui/media/streams.py`, `plugins/media/forms/ndistreamform.py`, `obsstreamform.py` | `ndi`, `stream` |
| The output to the projector can be switched off | `has_audience_screen` in `core/display/screens.py` | `projector`, `pptoutput` |
| Logos | `core/lib/logo.py`, `core/widgets/logo.py` | `logo` |
| Page with what the audience sees | `core/api/mainpicture.py`, `core/api/pages/main.html` | `mainview` |

## Program

| Function | Files | Checks |
|---|---|---|
| Look, light and dark | `core/ui/style.py` | `look`, `smallest` |
| Panels | `core/widgets/docks.py` | `panels` |
| Menu of what does not fit into a toolbar | `core/widgets/toolbar.py` | `moremenu` |
| Tour. Raise `TOUR_VERSION` to show it again | `core/ui/tourform.py`, `core/widgets/tourscene.py` | `tour` |
| Backup and restore | `core/lib/backup.py`, `core/ui/backupform.py` | `backup` |
| A copy which stays beside another OpenLP | `core/lib/separatecopy.py`, `scripts/separate.txt` | `separate` |
| Songs and Bibles in Italian for the first start | `core/ui/samples`, `scripts/make_italian_samples.py` | `samples` |

## Apps for Android

| App | Folder | Checks |
|---|---|---|
| OpenLP Presenter: remote, presenting, screen and sound | `android/app` | `android`, `androidvideo`, `apppair`, `phoneresume` |
| OpenLP Singers: words of the live song, own PDF files and the page of the song on Innari.it | `android/singers` | `singersapp`, `singersinnari` |
| The introduction, which is the same in both | `Guide.java`, `GuideScene.java` | `appguide` |

The apps find OpenLP with `core/api/discovery.py` (UDP, ports 4320 to 4322).

## Parts which come from elsewhere

- `core/api/pages/remote.zip` is the older web remote of the OpenLP project, already built. Its source code is at <https://gitlab.com/openlp/web-remote>, version 1.3.1. This version of OpenLP adds `pages/remote-extras.js` when it is opened, and does not change its files. The remote which the user sees first is `pages/remote.html`, and is only in this repository.
- The fonts in `core/display/html/fonts` have their licences beside them.
- `core/resources.py` is made from `resources/images` by `scripts/generate_resources.sh`.
- `core/lib/json/hebrew_words.txt` is made by `scripts/make_hebrew_words.py`.
