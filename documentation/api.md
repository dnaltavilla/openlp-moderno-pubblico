# Server for the devices

This list is made from the code by `scripts/make_docs.py`. How a request is answered, and which data it takes, is in the file named under each title.

- **Address:** `http://<computer>:4316`. The port can be changed in the settings.
- **Changes of the live:** they arrive through a WebSocket on port 4317, as JSON. Its fields are in `openlp/core/api/websocketspoll.py`.
- **Access:** send the token of `POST /api/v2/core/login` in the header `Authorization`.
  - *no*: everybody on the local network can use it.
  - *yes*: a login is needed, unless the user switched the access off in the settings.
  - *always*: a login is needed, also when the access is switched off.

## Pages and files

`openlp/core/api/main.py`

| Method | Address | Access | What it does |
|---|---|---|---|
| GET | `/` | no | Serve the web remote of OpenLP. The one which was downloaded is still there with its own addresses, like /service. |
| GET | `/<path>` | no | Serve the downloaded web remote: its index file or other files from the remotes directory. |
| GET | `/assets/<path:path>` | no | Serve assets. |
| GET | `/chords` | no | Serve the page for the musicians and the speakers: the current slide, what comes next and the clock. The page finds out by its address whether it shows the chords. |
| GET | `/main` | no | Serve the page which shows what the audience sees, with everything which moves in it |
| GET | `/media/<path:path>` | no | Serve media files. |
| GET | `/openlp-app-update.js` | no | Serve what tells the app for Android that there is a newer one. |
| GET | `/openlp-connection.js` | no | Serve what tells a page that OpenLP is closed. |
| GET | `/openlp-login.js` | no | Serve how the pages keep the login. |
| GET | `/openlp-presenter.apk` | no | Give the app for Android, which sends the screen. It needs no login, as it contains nothing of this computer. |
| GET | `/openlp-singers.apk` | no | Give the app for Android which shows the singers the words and their own sheets. It needs no login, like their page. |
| GET | `/openlp-texts.js` | no | Serve the languages of the pages, and which letter this OpenLP uses for each kind of verse: "S" is a verse in Italian. |
| GET | `/presenter` | no | Serve the page to show a presentation from a tablet or a phone. |
| GET | `/remote-extras.js` | no | Serve what OpenLP adds to the web remote: the menu to change the live song, to translate it and to sing. |
| GET | `/singers` | no | Serve the page with the words of the whole live song. It does not need a login, as it can not change anything. |
| GET | `/song-editor` | no | Serve the page to create and change songs. It is part of OpenLP, so it works with every version of the web remote. |
| GET | `/stage` | no | Serve the page for the musicians and the speakers: the current slide, what comes next and the clock. The page finds out by its address whether it shows the chords. |
| GET | `/stage/<path:path>/<file>` | no | Serve stage asset files. |
| GET | `/stage/<path>/` | no | Serve stage HTML file. |

## Access, devices and the system

`openlp/core/api/versions/v2/core.py`

| Method | Address | Access | What it does |
|---|---|---|---|
| DELETE | `/api/v2/core/access` | no | A device does not want to wait any more. |
| POST | `/api/v2/core/access` | no | A device asks the user of the computer to be let in, without a code or a password. |
| POST | `/api/v2/core/access/answer` | no | A device asks if the user of the computer has decided. The secret is in the data, as addresses can be logged. |
| DELETE | `/api/v2/core/device` | no | The device of this request has to log in the next time. |
| POST | `/api/v2/core/device` | no | Trust the device of this request, which has already logged in. |
| POST | `/api/v2/core/display` | yes | Toggle the display state of the main display. |
| GET | `/api/v2/core/language` | no | Get the current language. |
| GET | `/api/v2/core/live-image` | no | Get a base64 encoded image of the current main display. |
| POST | `/api/v2/core/login` | no | Login to the API and get an authentication token. With "remember" the token is only for this device, and is still valid when OpenLP has been restarted. |
| POST | `/api/v2/core/pair` | no | Trust a device which has a code from the screen of the operator, so that nobody has to type a password. |
| GET | `/api/v2/core/plugins` | no | Get a list of active plugins that support searching. |
| GET | `/api/v2/core/shortcuts` | no | Get a list of all keyboard shortcuts. |
| GET | `/api/v2/core/system` | no | Get system information. |

## Live

`openlp/core/api/versions/v2/controller.py`

| Method | Address | Access | What it does |
|---|---|---|---|
| POST | `/api/v2/controller/clear/<controller>` | yes | Clears the slide controller display. |
| POST | `/api/v2/controller/close` | yes | End the presentation which is live and close its file. Nothing is live afterwards. |
| POST | `/api/v2/controller/freeze` | yes | Keep the last picture of the shared screen which is live, without its sound, or go on with it. |
| POST | `/api/v2/controller/interrupt` | yes | End what is live, like a presentation of PowerPoint or a shared screen, or go on with it at the same slide. |
| GET | `/api/v2/controller/lines-per-slide` | yes | Get how many lines of a verse are shown at once |
| POST | `/api/v2/controller/lines-per-slide` | yes | Change how many lines of a verse are shown at once. The live song is divided again at once. |
| GET | `/api/v2/controller/live-item` | no | This endpoint returns the current live service item with the currently selected slide only. |
| GET | `/api/v2/controller/live-items` | no | This endpoint returns the current live service item with all slides, marking the currently selected slide. |
| GET | `/api/v2/controller/live-text` | no | This endpoint returns only the words of the whole live item, and which slide is selected. It is much smaller than the live items, so that a whole choir can ask for it. |
| GET | `/api/v2/controller/live-theme` | no | Get the live theme's data. |
| POST | `/api/v2/controller/mute` | yes | Switch the sound of the presentation of another program off, or on again. |
| POST | `/api/v2/controller/paused` | yes | Go on with the presentation which has given its place to something else, or forget it. The action is "resume" or "forget". |
| POST | `/api/v2/controller/progress` | yes | Moves the current slide in the live controller forward or backward. |
| POST | `/api/v2/controller/projector-output` | yes | Use the screen of the audience, or leave it alone while the livestream and the web pages go on. |
| POST | `/api/v2/controller/show` | yes | Sets the current slide in the live controller. |
| GET | `/api/v2/controller/state` | no | This endpoint returns what is live, in a few words, and whether the screen is hidden |
| GET | `/api/v2/controller/theme` | no | Get the current theme name. |
| POST | `/api/v2/controller/theme` | yes | Set the current theme. |
| GET | `/api/v2/controller/theme-choice` | yes | Get the themes and the one of the live item, whatever the theme level is. |
| POST | `/api/v2/controller/theme-choice` | yes | Change the theme of the live item at once, or with "for_all" the one of everything. Without a theme the live item gets the usual one again. |
| GET | `/api/v2/controller/theme-level` | yes | Get the current theme level. |
| POST | `/api/v2/controller/theme-level` | yes | Set the current theme level. |
| GET | `/api/v2/controller/themes` | no | Gets a list of all existing themes. |
| GET | `/api/v2/controller/themes/<theme_name>` | no | Get a theme's data. |
| GET | `/api/v2/controller/translation` | yes | Get the languages into which the live item can be translated, and what is shown now. |
| POST | `/api/v2/controller/translation` | yes | Show or hide the translation of the live item. With "visible" it can be translated into another "language". "for_all" says if it is for all the songs, or only for this one. |

## Service

`openlp/core/api/versions/v2/service.py`

| Method | Address | Access | What it does |
|---|---|---|---|
| POST | `/api/v2/service/delete_item` | yes | Delete item |
| GET | `/api/v2/service/items` | no | Service items |
| GET | `/api/v2/service/new` | yes | New service |
| GET | `/api/v2/service/preview/<item_id>` | yes | Show what is in an item of the service, without sending it live. |
| POST | `/api/v2/service/progress` | yes | Service direction |
| POST | `/api/v2/service/show` | yes | Service set |
| POST | `/api/v2/service/show/<item_id>` | yes | Service set |

## Search and send

`openlp/core/api/versions/v2/plugins.py`

| Method | Address | Access | What it does |
|---|---|---|---|
| POST | `/api/v2/plugins/<plugin>/add` | yes | Adds the given item to the service. |
| POST | `/api/v2/plugins/<plugin>/live` | yes | Sends the given item to live. |
| POST | `/api/v2/plugins/<plugin>/preview` | yes | Shows what is in the given item, without sending it live or adding it to the service. |
| GET | `/api/v2/plugins/<plugin>/search` | yes | Searches the given plugin for the given text. |
| GET | `/api/v2/plugins/<plugin>/search-options` | no | Gets the plugin's search options |
| POST | `/api/v2/plugins/<plugin>/search-options` | yes | Sets the plugin's search options. |
| POST | `/api/v2/plugins/alerts` | yes | Sends an alert to be displayed. |
| GET | `/api/v2/plugins/songs/find` | yes | Finds songs for the web remote, the ones which fit best first. Without a "text" the favourites come first. |
| GET | `/api/v2/plugins/songs/titles` | no | Get the names of all the songs, for the singers who prepare their own sheets. Like their page it needs no login, but it is only for the local network, and it tells nothing more than the names. |
| GET | `/api/v2/plugins/songs/transpose-live-item/<transpose_value>` | no | Transposes the live song by the given value. |

## Songs

`openlp/core/api/versions/v2/songs.py`

| Method | Address | Access | What it does |
|---|---|---|---|
| GET | `/api/v2/songs/` | always | Search the songs. Without a "text" parameter the first songs are returned. |
| POST | `/api/v2/songs/` | always | Create a song. A song with the same title is only accepted with "allow_duplicate". |
| GET | `/api/v2/songs/<int:song_id>` | always | Get a song with its verses and the revision that is needed to change it |
| PUT | `/api/v2/songs/<int:song_id>` | always | Change a song. The "revision" has to be the one of the song as it was read. |
| GET | `/api/v2/songs/innari` | always | Search the songs of Innari.it. Without a "text" parameter it only tells if this is offered. |
| POST | `/api/v2/songs/innari` | always | Read a song of Innari.it from its "address". Nothing is saved. |
| GET | `/api/v2/songs/live` | always | Get the song which is live now, like any other song |
| POST | `/api/v2/songs/parse` | always | Recognise the verses of a plain text. Nothing is saved. |
| POST | `/api/v2/songs/photo` | always | Read the text of the photo in the request, on this computer. Nothing is saved. |

## Presentations and sharing from a device

`openlp/core/api/versions/v2/presenter.py`

| Method | Address | Access | What it does |
|---|---|---|---|
| GET | `/api/v2/presenter/` | always | Get the presentations, and which one is live |
| POST | `/api/v2/presenter/` | always | Receive one PDF or PowerPoint file, or one or more pictures. Nothing is shown yet. |
| DELETE | `/api/v2/presenter/<presentation_id>` | always | Delete a presentation, unless it is on the screen |
| POST | `/api/v2/presenter/<presentation_id>/library` | always | Keep a presentation in the library of OpenLP, as the copy which was sent is deleted after its use |
| POST | `/api/v2/presenter/<presentation_id>/live` | always | Show a presentation to the audience |
| GET | `/api/v2/presenter/<presentation_id>/slides/<int:number>` | always | Get the picture of a page |
| POST | `/api/v2/presenter/hide` | always | Make the screen black, or show it again |
| POST | `/api/v2/presenter/interrupt` | always | End what is live, like a presentation of PowerPoint or a shared screen, or go on with it at the same slide |
| POST | `/api/v2/presenter/media` | always | Control the video of the slide which is live |
| POST | `/api/v2/presenter/pair` | always | Get a code for the app on the same device, which does not know the login of the browser |
| POST | `/api/v2/presenter/paused` | always | Something else, like a verse, has taken the place of the presentation: "resume" goes on with it, and "go" only looks at another "slide" in the meantime, from which it goes on |
| POST | `/api/v2/presenter/share` | always | Get what is needed to send the screen of this device. It goes live as soon as it is connected. While another device is sharing the user has to confirm it, and then the request comes again with "replace". |
| POST | `/api/v2/presenter/share/resume` | no | Let a device go on which was sharing when OpenLP was closed. It has no login, only the key which it got then. |
| POST | `/api/v2/presenter/step` | always | Go on or back by one animation or slide. It never leaves the presentation. |
| POST | `/api/v2/presenter/zoom` | always | Show a part of the live slide bigger. The factor 1 is the normal size, and the next slide always begins with it. |

## Audio and video

`openlp/core/ui/media/remote.py`

| Method | Address | Access | What it does |
|---|---|---|---|
| POST | `/api/v2/media/pause` | yes | Media pause |
| POST | `/api/v2/media/play` | yes | Media play |
| POST | `/api/v2/media/stop` | yes | Media stop |
