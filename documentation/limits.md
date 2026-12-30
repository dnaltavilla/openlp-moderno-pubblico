# Known limits, and where help is welcome

## Never tried on the real thing

Most checks use simulated phones, screens and voices. Reports from real use are worth a lot, above all about:

- macOS and Linux. The program is built and started there automatically, but nobody has used it for a service.
- Android phones and tablets of different makers, on a real Wi-Fi. Some makers stop apps in the background to save energy.
- iPhone and iPad.
- PowerPoint 2019 and older. The checks used a newer one.
- Recognition of verses and songs with real voices, instruments and the sound of a hall.
- MySQL and PostgreSQL as databases, and the tests of `display.js`, which need Node.js.

## Limits

- **Browsers of phones** cannot share their screen. On Android the app does it; on iPhone and iPad it is not possible from the page.
- **Android** lets every app forbid the recording of its picture and sound. It then arrives black or silent.
- **PowerPoint:** logos are not shown over it. LibreOffice and Keynote always use the whole screen, also when the output to the projector is off.
- **macOS:** no spell checker, as the package lacks its library. PowerPoint cannot be followed animation by animation as on Windows.
- **NDI:** an output with only the text does not contain videos or presentations.
- **Translation** is automatic and has to be read again, above all from Hebrew written with Latin letters. The numbers of the verses can differ between two Bibles, and are not converted.
- **Network:** the pages use HTTP without encryption, so OpenLP belongs in a network which you trust.
- **Not signed:** Windows and macOS ask for a confirmation at the first start.

## Ideas

- Recognise a song from the music alone, without words.
- Sign the programs.
- Bring single functions back to the original OpenLP. They would have to be separated and discussed there first.
