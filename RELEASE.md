Modified and **unofficial** version of OpenLP. It is a test version, without any warranty.

**New in 4.0 RC2**
- OpenLP Singers 1.2 has a tab with the page of the live song on Innari.it, where the singer can log in. It follows the song which is live, and opens by itself when there is no PDF file. Every singer chooses what opens first, the PDF file or Innari.it. The tab is there when OpenLP is in Italian and the song is linked to the site.
- A restore of a backup which was interrupted goes on at the next start.
- The phones also list the themes which have no small picture yet.
- The connection to Planning Center checks who answers, and the remote refuses requests which are too large.
- The builds for all the systems use the same versions of the libraries.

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
