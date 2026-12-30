# OpenLP, modified version (unofficial)

This is a **modified, unofficial** version of [OpenLP](https://openlp.org), the free program to show songs, Bible verses, images and presentations in a church. It is not made, checked or supported by the OpenLP project: please do not report problems of this version there. The original source code is at <https://gitlab.com/openlp/openlp>.

Changed since December 2026: a new look, remote control and presenting from the browser, translation of the songs, NDI outputs, sharing of the screen and the sound, recognition of Bible verses and songs from the voice, management of duplicate songs, apps for Android, and more.

## Download

The installers for Windows, macOS and Linux and the apps for Android are in the page of the [releases](../../releases). The programs are not signed: Windows and macOS ask for a confirmation the first time.

What is new, with pictures: [English](documentation/OpenLP-4.0-News-English.pdf), [italiano](documentation/OpenLP-4.0-News.pdf).

## Change it

Everything which is needed is in this repository.

```
git clone <address of this repository>
cd <its folder>
python -m venv .venv
.venv\Scripts\activate          (on macOS and Linux: source .venv/bin/activate)
pip install -e ".[bundle,screen-sharing,test]"
python run_openlp.py
```

- [CONTRIBUTING.md](CONTRIBUTING.md): how to start, test and build it, and how to propose a change.
- [documentation/architecture.md](documentation/architecture.md): how the program is made, and the rules which avoid problems.
- [documentation/features.md](documentation/features.md): every function of this version, with its files and checks. Begin here to change one of them.
- [documentation/api.md](documentation/api.md): the addresses which phones and other programs can use.
- [documentation/checks.md](documentation/checks.md): the checks which use the real program.
- [documentation/limits.md](documentation/limits.md): what does not work, what was never tried, and where help is welcome.

| Folder | Content |
|---|---|
| `openlp/core` | The program: windows, live, service, themes, server for the devices |
| `openlp/plugins` | Songs, Bibles, presentations, images, media and the other plugins |
| `openlp/core/api/pages` | The web pages for phones and tablets |
| `android` | The two apps for Android, OpenLP Presenter and OpenLP Singers |
| `resources` | Icons and translations |
| `scripts` | Programs which build the installers and the apps |
| `scripts/e2e` | Checks which start the real program and use it |
| `tests` | Unit tests |

It is a test version, without any warranty.

## Licence

GNU General Public License, version 3 or later, like OpenLP: see [LICENSE](LICENSE). You can use, study, change and share it. If you share a changed version, share its source code under the same licence too. The authors are in [copyright.txt](copyright.txt).
