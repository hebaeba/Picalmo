# Picalmo

Customize Quick actions in the image editor. Select one album photo to edit its description. Slideshow now groups scenes, preview and settings in three columns.

[日本語](README.md) · [Image editor manual](ImageEditing.en.html) · [Album manual](Album.en.html) · [Slideshow manual](Slideshow.en.html)

Picalmo is a free Windows desktop application for editing photographs, sharing offline photo and video albums, and turning still images into MP4 slideshows with music and captions. The interface and built-in help are available in English and Japanese.

## Get started

For version 1.1, choose **Picalmo-v1.1-Windows.zip** from the release assets. Extract the entire ZIP to a writable folder and open **Picalmo.exe**. Keep its companion files together. The Windows package includes FFmpeg and the Python runtime.

The first run uses Japanese on Japanese-language Windows and English otherwise. To switch, choose **Language / 言語** at the upper right, select a language, then close and reopen the application. In each workspace, **F1** opens its manual and **F2** shows its keyboard shortcuts. Windows supplies the native file and printer dialogs in the language configured on the computer.

## What you can do

- **Image Editor** — crop and straighten photos, correct a color cast, repair scratches, add text and shapes, or cut out a subject on a transparent background. Rotate and resize a batch of pictures, find visually matching photos, and lay out several images on a printed sheet.
- **Album** — arrange photos and videos, rotate thumbnails, and build an album that opens in a browser. Readers can open a full-size view, move between photos with the arrow keys, and add notes. Save a PDF, print the album, or share the entire folder for offline browsing.
- **Slideshow** — arrange photos as individual scenes or horizontal panoramas, set camera movement and transitions, and add captions. Match the running time to a music track, set a total duration or calculate it from the photos for a silent MP4.

Album projects (.psa) and slideshow projects (.psm) use the same format in both languages. Your titles, captions, notes and filenames retain the text you enter.

## Build from source on Windows

Install standard 64-bit Python 3.12, 3.13 or 3.14 with Tcl/Tk. Extract the source ZIP, then run **Build-exe.bat** in the Picalmo folder. The first build requires internet access. Setup creates a virtual environment, installs the Python dependencies and obtains the FFmpeg tools. The executable is written to **dist/Picalmo/** and the Windows ZIP to **dist/**. To run the application directly, use **Run-source.bat**.

## Licensing

The original application code, icon and manual text are available under the [MIT License](LICENSE.txt). The photographs in the manuals belong to their contributors. Third-party components retain their own licenses. The Windows distribution uses Gyan’s FFmpeg Essentials executables as separate processes. See [third-party notices](THIRD_PARTY.md), the bundled license texts, and the corresponding-source information for the particular release.
