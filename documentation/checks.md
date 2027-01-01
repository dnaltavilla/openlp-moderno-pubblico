# Checks which use the real program

This list is made from the scripts in `scripts/e2e` by `scripts/make_docs.py`. Each of them starts OpenLP with data which is thrown away afterwards. `<repo>` is the folder of the code; what is in square brackets can be left out. How to run them is in [CONTRIBUTING.md](../CONTRIBUTING.md).

| Script | What it checks |
|---|---|
| `access.py` | access.py &lt;repo> [folder for pictures]: a phone without a code or a password asks to be let in, and the user of the computer decides. Then the remote with the verses in parts |
| `accesssettings.py` | accesssettings.py &lt;repo>: a device asks to be let in while the settings are open, or the settings are opened afterwards. The question can be answered with the mouse, and it stops nothing when the settings are closed |
| `android.py` | android.py &lt;repo> &lt;adb> [folder for pictures]: the app in an emulator or device which is connected with adb sends its screen to the real application |
| `androidvideo.py` | androidvideo.py &lt;repo> &lt;adb> [folder for pictures]: the app in an emulator sends a video, only its sound and opens the copied link. A page of its browser shows a moving picture. |
| `appguide.py` | appguide.py &lt;repo> &lt;adb> &lt;folder for pictures>: on an emulator, both apps explain themselves the first time and when the user wants it, and the computer asks for the name of the phone |
| `appinvite.py` | appinvite.py &lt;repo> [folder for pictures]: who opens the remote with Android is invited to install the app, and the app finds OpenLP in the network |
| `apply.py` | apply.py &lt;repo> &lt;folder for the pictures> [windows, for the real fonts]: the button "Apply" of the settings, with the real pages, and the font of a NDI output |
| `apppair.py` | apppair.py &lt;repo> &lt;adb> [folder for pictures]: on an emulator without the app, the remote invites to install it. Then the app lists every OpenLP which is open, connects to the chosen one, and pauses what it shares |
| `appupdate.py` | appupdate.py &lt;repo> &lt;adb> &lt;folder for pictures> &lt;old app of the singers, the first one> &lt;old app of the singers, the second one> &lt;old presenter app> &lt;1\|2>: on an emulator, every app gets the new one from the page, and the browser really asks OpenLP for it |
| `arrows.py` | arrows.py &lt;repo>: after a click on a slide the arrows go on from it, in the live list as in the preview, and never leave it |
| `backup.py` | End to end check of the backups, which starts OpenLP three times in the real application, offscreen and with throw-away data. Usage: e2e.py &lt;repo> &lt;outdir> |
| `bars.py` | bars.py &lt;repo> [folder for pictures]: when the live panel has more than one notice there is a space between them, and none is left when they are gone |
| `blankreload.py` | What is hidden stays hidden when the outputs are made again, for example after the settings were changed. python blankreload.py &lt;repo> |
| `boot.py` | Start the real application offscreen with throw-away data, then run scenario(check, spin, root). |
| `builtforms.py` | builtforms.py &lt;repo> &lt;program>: the windows for the duplicate songs and for a service from a picture open in the program as it is installed, with a logo in the settings (Windows). Use it with hidden.py. |
| `builtnew.py` | builtnew.py &lt;repo> &lt;program>: the lines per slide, the projector output, the hidden songbooks and the tour in the program as it is installed (Windows). Use it with hidden.py. |
| `bundled.py` | bundled.py &lt;repo> &lt;picture> [program or 'source'] [a recorded video of androidvideo.py]: start the built application with throw-away data, use it through the remote and close it (Windows) |
| `centering.py` | centering.py &lt;repo>: the text is in the same place with the same size after the translation has been shown and hidden |
| `closing.py` | closing.py &lt;repo> [program]: close OpenLP while phones are connected, which never go away by themselves (Windows). It has to end soon and without an error |
| `connection.py` | connection.py &lt;repo> [folder for pictures]: the pages of a phone while OpenLP, in another process, is closed, opened again and killed. The settings have to show who is there |
| `cost.py` | cost.py &lt;repo> &lt;off\|guests\|text\|text2\|slides\|translate> [folder with the language packages]: memory and processor of OpenLP with a live song |
| `custom.py` | custom.py &lt;repo> [folder for pictures] ["look" or "keys", which can run at the same time]: the look, the language, what stays where it is, the buttons and the themes of the web remote, on a phone, with real taps |
| `devicename.py` | devicename.py &lt;repo> &lt;folder for pictures>: the computer asks for the name of a new device which has logged in |
| `duplicates.py` | duplicates.py &lt;repo> [folder for pictures] [songs.sqlite]: find the songs which are there twice, merge, delete and keep them apart; the last argument is a copy of a real database, which is changed |
| `earlyslides.py` | earlyslides.py &lt;repo>: what is sent to a display while its page is still loading is shown when it is ready, without errors in the page |
| `editor.py` | End to end check of the editors which do not block the main window in the real application, offscreen and with throw-away data. Usage: e2e.py &lt;repo> &lt;outdir> |
| `energy.py` | run it with meter.py: energy.py &lt;repo> &lt;folder with vosk/, tts/, packs/> &lt;video.mp4> [phases]: how much of the computer OpenLP uses, from rest to everything together. A real window and the real graphics. One hundred per cent is the whole computer. |
| `fastkeys.py` | fastkeys.py &lt;repo> [phone] [ndi] [monitor]: the arrows are pressed at fixed times, also while the slide before is still being shown, like a fast hand does. No key may be lost, live as in the preview |
| `fit.py` | End to end check of the size of the text for long verses in the real application, offscreen and with throw-away data. Usage: e2e.py &lt;repo> &lt;outdir> |
| `freeze.py` | freeze.py &lt;repo> [folder for pictures]: a shared screen is paused from the other device, here, in the remote and in the page of the presenter. And: the pages do not say that OpenLP is gone when one request is lost |
| `guestbible.py` | guestbible.py &lt;repo> [folder for pictures]: a Bible is live, and the guests read the same verses in the Bible of their language |
| `guests.py` | End to end check of the page of the guests. The language packages have to be in the folder of the third argument in the real application, offscreen and with throw-away data. Usage: e2e.py &lt;repo> &lt;outdir> |
| `hebrew.py` | hebrew.py &lt;repo> &lt;packages> [folder for pictures]: a song with verses in Hebrew, with our letters, and in Italian is translated in the real application. The folder needs the packages he-en and en-it |
| `hidden.py` | hidden.py &lt;output file> &lt;script> [arguments]: run one of these scripts with the real windows of Windows, on a desktop which nobody sees |
| `hiddenbooks.py` | hiddenbooks.py &lt;repo> [folder for pictures]: the songs which are only in hidden song books are not listed or found, and stay in the services |
| `inline.py` | inline.py &lt;repo> &lt;out>: edit a verse right in the list, live and in the preview, with real clicks and keys |
| `innari.py` | innari.py &lt;repo> &lt;folder for pictures> [live]: songs of Innari.it from a copy of its answers with invented songs, or with "live" a few real requests. The collections are in innaribook.py |
| `innaribook.py` | innaribook.py &lt;repo> &lt;folder for pictures>: import whole collections of Innari.it, from a small copy of the site with invented songs |
| `innarisearch.py` | innarisearch.py &lt;repo> &lt;folder for pictures>: the browser of OpenLP asks the real Innari.it to search in the words too, once. It uses a new profile. |
| `innarisync.py` | innarisync.py &lt;repo> &lt;folder for pictures>: the live songs are shared with a group of Innari.it. The site is a small copy on this computer, with the messages of the real one |
| `installer.py` | installer.py &lt;setup program> &lt;empty folder>: install for the current user, start, update, uninstall (Windows). OpenLP must not be installed already. The data of the user is only looked at, to check that nothing touches it. |
| `insync.py` | insync.py &lt;repo> [file.pptx for PowerPoint]: the slide on the phone and the one which the audience sees are always the same, with a slow network, quick taps, lost pictures and a PowerPoint which is busy |
| `keeplines.py` | keeplines.py &lt;repo> [folder for pictures]: a theme which keeps the lines of a song, with one size for all of it |
| `languages.py` | languages.py &lt;repo> [folder for pictures]: songs in many alphabets from the remote to the screen, and the pages in every language |
| `latency.py` | latency.py &lt;repo> &lt;file.pptx>: how long after the audience the presenter sees the same picture, and how long a command takes |
| `lines.py` | lines.py &lt;repo> [folder for pictures]: songs are shown a few lines at a time, and everybody sees how much of the verse has been shown |
| `linesweb.py` | linesweb.py &lt;repo> [folder for pictures]: the lines per slide, their progress and the projector output in the web pages, in a real browser |
| `listen.py` | listen.py &lt;repo> &lt;folder with vosk/ and tts/>: real Vosk, real windows, synthetic voices instead of a microphone |
| `liststeps.py` | liststeps.py &lt;repo> [picture]: while a key runs along the songs the selected line is always visible, and the corner between the scroll bars has no box |
| `logo.py` | logo.py &lt;repo> &lt;video> [folder for pictures]: the logos of the projector and of the livestream, over songs, videos and shared screens |
| `look.py` | look.py &lt;repo> &lt;out> &lt;light\|dark>: pictures of the main windows, as large as on a screen with a scale of 150 % |
| `mainview.py` | mainview.py &lt;repo> &lt;clip.mp4> [folder for pictures] [file.pptx]: the page /main shows what the audience sees, also videos |
| `meter.py` | meter.py &lt;command ...>: start a program which writes "@name seconds" when something is to be measured, and measure it from outside, with all its processes. One hundred per cent is the whole computer. A line "!pid" names a process which does not count. |
| `moremenu.py` | moremenu.py &lt;repo> [folder for pictures]: what does not fit into a toolbar is in the menu of its last button, with a name, and it works |
| `muteclose.py` | muteclose.py &lt;repo> &lt;folder for pictures> &lt;file.pptx with a video>: loading, muting and closing a presentation of PowerPoint, from the computer, the page of the presenter and the remote |
| `narrow.py` | narrow.py &lt;repo> [folder for pictures]: the panel which listens fits into every width without losing anything, and it does not look like a part of the panel above |
| `ndi.py` | ndi.py &lt;repo> &lt;folder for the picture>: a real NDI source is sent and received |
| `ndibible.py` | ndibible.py &lt;repo> &lt;folder for the pictures>: one NDI output with a look for the songs and another one for the Bible |
| `ndilines.py` | ndilines.py &lt;repo> [picture]: the arrow goes through all the lines when the livestream and the projection have different numbers of them |
| `ndisend.py` | ndisend.py &lt;name> &lt;seconds>: send a test picture and a tone over NDI, like OBS does |
| `ndistyle.py` | ndistyle.py &lt;repo> &lt;folder for the pictures>: two outputs with only the text, received as another program does |
| `newremote.py` | newremote.py &lt;repo> &lt;folder with the web remote> [folder for pictures]: the web remote of OpenLP on a phone and on a tablet, in a real browser, with real taps |
| `notes.py` | notes.py &lt;repo> [folder for pictures]: who presents can always read the notes, also on a phone or a tablet which is turned |
| `notices.py` | notices.py &lt;repo> &lt;folder for pictures>: when something from a remote does not work the remote tells why, and the computer opens a window with a button for it |
| `ocr.py` | ocr.py &lt;repo> &lt;folder for pictures>: a song is read from a picture with two columns, and changed before it is saved |
| `office.py` | It uses PowerPoint, or LibreOffice when OPENLP_E2E_LIBREOFFICE is set. office.py &lt;repo> &lt;folder of LibreOffice> &lt;file.pptx with 3 slides, notes, an animation on the 2nd> [folder for pictures] [seconds to go on for a browser] |
| `panels.py` | panels.py &lt;repo>: the panels, how wide they are the first time, and the ones which listen |
| `parts.py` | parts.py &lt;repo> [folder for pictures]: long texts are divided in parts on the screen, at once and without changing the settings of the livestream |
| `pastend.py` | pastend.py &lt;repo> &lt;file.pptx with 3 slides>: who clicks in PowerPoint after the last slide ends the show, and PowerPoint does not ask to save the file |
| `pause.py` | pause.py &lt;repo> [folder for pictures] [file.pptx, for PowerPoint]: a song takes the place of a presentation, which goes on afterwards where it was |
| `pauseplace.py` | pauseplace.py &lt;repo> &lt;animations.pptx> &lt;video.pptx>: after a verse PowerPoint goes on at the same animation and at the same second of the video. The first file needs two clicks on its first slide, the second one a video on its second slide. MONITOR=1 uses the whole screen. |
| `phonepages.py` | phonepages.py &lt;repo> [folder for pictures] [site]: the pages of the phone, after the computer has forgotten it. It gets in with a code everywhere, reads a photo, and sends a new song live. With "site" it also searches on Innari.it |
| `phonephoto.py` | phonephoto.py &lt;repo> &lt;adb> [folder for pictures]: the app on an emulator, which the computer has forgotten, gets in with a code again without a restart. Then it makes a song from a photo and sends it live |
| `phoneresume.py` | phoneresume.py &lt;repo> &lt;adb> [kind: video, slides or audio] [folder for pictures] [replace]: OpenLP is closed and opened again while a device shares (Windows, with an emulator). With "replace" another device takes its place instead. Use it with hidden.py. |
| `pptoutput.py` | pptoutput.py &lt;repo> &lt;file.pptx>: PowerPoint leaves the screen of the audience when the projector output is off, goes on at the same slide in a small window, and comes back. Use it with hidden.py. |
| `present.py` | present.py &lt;repo> [folder for pictures] [language]: the window "Present": every choice, a device which gets in with the code, and a whole screen of this computer, in the real application |
| `presenter.py` | presenter.py &lt;repo> [folder for a picture] [seconds to go on for a browser]: present a PDF from a tablet, in the real application |
| `projector.py` | projector.py &lt;repo> [folder for pictures]: with two screens the output to the projector is switched off and on, while the livestream, the remote and the previews go on |
| `reconnect.py` | reconnect.py &lt;repo> &lt;adb> &lt;remote\|presenter> &lt;seconds>...: on an emulator (as root) the computer does not answer for a while, as behind the firewall of Windows while OpenLP is closed. How long after it is back do the pages of the app work again? |
| `recvcheck.py` | recvcheck.py &lt;name part> &lt;seconds> &lt;out prefix>: receive an NDI source and report every second |
| `remote.py` | remote.py &lt;repo> [seconds to go on for a browser] [folder with the language packages] [folder with the web remote]: a song is made and changed from a phone, only with a login, and a change which comes too late is refused |
| `remotefit.py` | remotefit.py &lt;repo> [folder for pictures]: no text of the web remote is cut off, on phones of three widths and in every language |
| `remoteload.py` | remoteload.py &lt;repo>: the commands of the web remote while OpenLP is busy, and wrong ones. Nothing may get lost or go wrong. |
| `remotepage.py` | remotepage.py &lt;repo> &lt;folder with the web remote> [folder for pictures]: what OpenLP adds to the web remote, in a real browser |
| `samples.py` | The samples of the first time wizard: argv[2] = folder for the pictures |
| `screen.py` | screen.py &lt;repo>: another process shares a moving picture with sound, which is accepted on the computer and goes live |
| `sends.py` | sends.py &lt;repo>: whatever is sent live from the web remote, also many times in a row, is what the audience sees in the end |
| `separate.py` | separate.py &lt;separate setup> &lt;another built OpenLP.exe> &lt;empty folder> &lt;folder for the pictures>: install the OpenLP which stays beside another one, start it while the other one is running, copy the data of the user into it, close and uninstall it (Windows). The OpenLP of the user must be closed. Its data and settings are only read, and compared at the end. What this makes is deleted. |
| `servicepicture.py` | servicepicture.py &lt;repo> &lt;folder>: a service is made out of a picture of its plan, with songs, references, wrong letters and things which are not there |
| `sharer.py` | sharer.py &lt;url> &lt;code> &lt;seconds> [sound]: opens the real page in another process, with a moving picture instead of the screen |
| `sharesound.py` | sharesound.py &lt;repo>: only Windows. The sound of another device really comes out of the chosen output of this computer. It is almost silent. |
| `showbar.py` | showbar.py &lt;repo> &lt;file.pptx with animations> [folder for pictures]: the live panel of OpenLP shows every animation of PowerPoint, also when somebody clicks in PowerPoint itself, and the presentation can be stopped, resumed and started again |
| `sing.py` | sing.py &lt;repo> &lt;folder with songs.json, meta.json and the sung verses> &lt;folder of the model>: the real engine and the real window. The sound comes as fast as from a microphone. |
| `singersapp.py` | singersapp.py &lt;repo> &lt;adb> &lt;folder for pictures, or -> &lt;1\|2>: part 2 needs what part 1 has left. on an emulator, a singer gives a PDF to a song, and it opens when the song comes. Then all is exported, the app is installed again, and it is imported |
| `singersinnari.py` | singersinnari.py &lt;repo> &lt;adb> &lt;folder for pictures, or -> &lt;1\|2\|3>: each part needs what the one before has left. On an emulator with the Internet, the app for the singers shows the real page of Innari.it of the song which is live. It only reads the site: nobody logs in, and nothing is sent to a group |
| `smallest.py` | smallest.py &lt;repo> [folder for pictures]: how small the main window can become, and what does not let it |
| `smooth.py` | smooth.py &lt;repo> &lt;video.mkv> &lt;its length in seconds> [folder for pictures]: a video from a device in real time. Counts how often the picture changes on this computer, in the window and in the live panel (needs a desktop) |
| `speed.py` | speed.py &lt;repo> [profile]: how long the usual actions block the window, with 1000 songs and 25 items in the service |
| `stageview.py` | stageview.py &lt;repo> [folder for pictures]: the pages for the stage and for the chords, reached from the web remote and back, in a real browser |
| `starttime.py` | starttime.py &lt;repo> [times] [program or 'source']: how long it takes until something is on the screen, and until the main window answers (Windows) |
| `startup.py` | startup.py &lt;repo> &lt;program> [what] ...: start the built application as a user does, with nothing switched off (Windows). The other checks switch off the splash screen, the news and the check for updates: here they are on, with throw-away data. "my data" uses a copy of the data and the settings of the user of this computer. PICTURES=&lt;folder> keeps a picture of each main window. OpenLP must be closed, and only one of these can run at a time. |
| `steadypreview.py` | steadypreview.py &lt;repo> [folder for pictures]: the picture of the slide keeps its size and its place while the user goes through songs with few and with many verses |
| `stream.py` | stream.py &lt;repo>: a video over the network, like the one of OBS, goes live, is interrupted and comes back |
| `tapchoice.py` | tapchoice.py &lt;repo> [folder for pictures]: who uses the remote chooses what a tap does. It asks before it replaces what is live, and shows the words of a song or of the Bible first |
| `temporary.py` | temporary.py &lt;repo> [folder for pictures] [file.pptx]: files sent by a phone are deleted after their use, "Keep" adds them to the library, and the history of a song, in the real application |
| `textsize.py` | textsize.py &lt;repo> [folder for pictures]: the size of the text in the page of the phone, with real taps, is for everything and is remembered |
| `themepictures.py` | themepictures.py &lt;repo> [folder with themes] [folder for pictures]: damaged pictures of themes are made again without a window, and a changed theme gets a new one |
| `themevideo.py` | themevideo.py &lt;repo> &lt;video> [folder for pictures]: a video as the background of a theme |
| `tour.py` | tour.py &lt;repo> [folder for pictures]: the tour opens by itself, every page points at something which is there, and every button opens its window |
| `translate.py` | End to end check of the translation. The language packages have to be in the folder of the third argument in the real application, offscreen and with throw-away data. Usage: e2e.py &lt;repo> &lt;outdir> |
| `twosharers.py` | twosharers.py &lt;repo> [folder for pictures]: a second device wants to share while another one does. It is asked first, and only then the other one is interrupted and told. Then Esc hides what is shared, and the computer tells how it comes back. |
| `udpsend.py` | Send a synthetic MPEG-TS (H264+AAC) stream over UDP as OBS does. udpsend.py port seconds |
| `verses.py` | End to end check of the bar with the order of the verses in the real application, offscreen and with throw-away data. Usage: e2e.py &lt;repo> &lt;outdir> |
| `versions.py` | versions.py &lt;repo> &lt;outdir>: the versions of a song in the library, in the editor, in the service and live |
| `versionsweb.py` | versionsweb.py &lt;repo> [folder for pictures]: the versions of a song in the web remote and in the web editor, in a real browser |
| `videos.py` | videos.py &lt;repo> &lt;video.pptx: text, a video which starts by itself, a video which starts with a click, text, text>: PowerPoint while videos play. Its slides are on the screen for half a minute. |
| `web.py` | web.py &lt;repo> &lt;folder for pictures> [live]: the browser of OpenLP imports pictures and songs from a small site on this computer, or with "live" from the real one |
| `windowsound.py` | windowsound.py &lt;repo> &lt;python program which opens a window with a title and plays a very quiet sound: title seconds>: only Windows. The volume of the program of a captured window |
| `zoom.py` | zoom.py &lt;repo> [file.pptx] [folder for pictures]: from the page of the presenter a part of the slide is made bigger with two fingers, two taps or the button, and the audience sees the same part |
