Modified and **unofficial** version of OpenLP. It is a test version, without any warranty.

**Changed in 4.0 RC5** (it takes the place of RC4)
- **Listening:** the channels of the audio input can be chosen, one or two of them, for example for a mixer which is connected by USB. Every device keeps its own.
- **Library:** songs, Bibles, images, media, custom slides and presentations are on from the start.
- **Import menu:** songs, Bibles and Innari.it (in the Italian program) are always there. When the plugin which they need is off, OpenLP says so and offers to switch it on.
- **macOS:** PowerPoint files sent from a phone or a tablet are handed to PowerPoint in a way which needs fewer permissions. When it does not open one, Keynote or LibreOffice is tried, and the computer tells the reason, for example the permission which is missing.
- **macOS:** "Show Desktop" shows the desktop again instead of a black screen.
- **macOS:** the plugins which were on in an earlier OpenLP stay on.
- **Song search:** accents make no difference, in titles, words, authors, topics and song books.

**New in 4.0 RC3**
- **Duplicate songs:** three rules decide which words, title and song book are kept, and a list shows every song, where each choice can be changed. Merged songs can be divided again.
- **Devices:** a device can be suspended and allowed again. A question about a device can also be answered while the settings are open.
- **Song search:** typing errors are forgiven, and typing stays fluent in a large library.
- **Bible verses from the voice:** verses are recognised while they are read, in all the Bibles of the language. The text search ignores apostrophes and accents.
- **Translations:** the space above the translation belongs to the theme, and the language of a text can be chosen.
- **Web remote:** the remote which opens can be chosen, and "back" returns to the page before. OpenLP Singers 1.3 has a light mode and can show the words first.
- **NDI:** the outline and the shadow of the text can be switched on and off.
- **Cameras:** a camera, also a virtual one, goes live at once when it was in the preview.
- **Stability:** audio inputs which listen run in a process of their own, a new screen can be connected while OpenLP is open, and saved panels stay where they are.

**Windows**
- `...-Windows-AMD64-Setup.exe`: the normal OpenLP. It updates or replaces the one which is installed.
- `...-Windows-AMD64-Separato-Setup.exe`: **OpenLP Separato** ("separate"), with an orange icon. It stays beside another OpenLP and does not change it.

**macOS**
- `...-Darwin-arm64.dmg` for Apple Silicon (M1 or later), `...-Darwin-x86_64.dmg` for Intel: the normal OpenLP, which takes the place of the one which is installed.
- `...-Separato.dmg`: **OpenLP Separato**, with an orange icon. It stays beside another OpenLP and does not change it.

**Linux**
- `...-Linux-x86_64.tar.gz`: a folder with the program, to be extracted.

**Android**
- `OpenLP-Android.apk`: OpenLP Presenter, with the remote, presentations and sharing of the screen.
- `OpenLP-Singers.apk`: OpenLP Singers, for those who sing.

The programs are not signed. Windows can show a SmartScreen warning: choose "More info", then "Run anyway". macOS asks for a confirmation in System Settings, Privacy & Security, "Open Anyway". `SHA256.txt` has the checksums of the files for Windows and Android.

The source code is in this repository, at the tag of the release. GNU GPL, version 3 or later.
