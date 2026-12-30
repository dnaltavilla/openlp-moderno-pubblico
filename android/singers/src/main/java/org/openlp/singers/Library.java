/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.singers;

import android.content.Context;
import android.graphics.pdf.PdfRenderer;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.util.AtomicFile;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipOutputStream;

/**
 * The PDF files of the singer, each with the song it belongs to. They are in the private folder of the app.
 *
 * The list is only changed in the main thread. Files are copied in another thread.
 */
final class Library {
    /** A PDF and its song */
    static final class Sheet {
        final String id;
        final Song song;

        Sheet(String id, Song song) {
            this.id = id;
            this.song = song;
        }
    }

    /** What another device has exported, before it is put with the rest */
    static final class Import {
        final File folder;
        final List<Sheet> sheets;

        Import(File folder, List<Sheet> sheets) {
            this.folder = folder;
            this.sheets = sheets;
        }
    }

    interface Work<T> {
        T run() throws IOException, JSONException;
    }

    interface Done<T> {
        /** @param error What went wrong, or null */
        void onDone(T result, Exception error);
    }

    /** The file is not a PDF, or it has a password */
    static final class WrongFileException extends IOException {
        WrongFileException(Throwable cause) {
            super(cause);
        }
    }

    private static final String INDEX = "index.json";
    private static final String FORMAT = "openlp-singers";
    private static final long MAX_FILE = 200L << 20;
    private static final long MAX_ALL = 2L << 30;
    private static final int MAX_INDEX = 16 << 20;
    private static final int MAX_SHEETS = 5000;
    private static Library library;

    private final Context context;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final ExecutorService network = Executors.newSingleThreadExecutor();
    private final File folder;
    private final AtomicFile index;
    private final AtomicFile titlesFile;
    private final List<Sheet> sheets;
    /** The songs of OpenLP, also when the computer is far away */
    private List<Song> titles;

    private Library(Context context) {
        this.context = context;
        folder = new File(context.getFilesDir(), "sheets");
        if (!folder.isDirectory() && !folder.mkdirs()) {
            Log.w("OpenLP", "The folder can not be made");
        }
        index = new AtomicFile(new File(context.getFilesDir(), "sheets.json"));
        titlesFile = new AtomicFile(new File(context.getFilesDir(), "titles.json"));
        sheets = readSheets();
        titles = readTitles();
        delete(new File(context.getCacheDir(), "import"));
    }

    static Library get(Context context) {
        if (library == null) {
            library = new Library(context.getApplicationContext());
        }
        return library;
    }

    // ---- The list ----

    List<Sheet> getSheets() {
        List<Sheet> sorted = new ArrayList<>(sheets);
        Collections.sort(sorted, (one, two) -> Song.simplify(one.song.getLabel()).compareTo(
                Song.simplify(two.song.getLabel())));
        return sorted;
    }

    List<Song> getTitles() {
        return titles;
    }

    File getFile(Sheet sheet) {
        return new File(folder, sheet.id + ".pdf");
    }

    Sheet getSheet(String id) {
        for (Sheet sheet : sheets) {
            if (sheet.id.equals(id)) {
                return sheet;
            }
        }
        return null;
    }

    /** The sheet of a song: the one of its version, or one which is for every version */
    Sheet find(Song song) {
        Sheet general = null;
        for (Sheet sheet : sheets) {
            if (sheet.song.hasNameOf(song)) {
                if (sheet.song.hasVersionOf(song)) {
                    return sheet;
                }
                if (sheet.song.version.isEmpty()) {
                    general = sheet;
                }
            }
        }
        return general;
    }

    /** The sheet which another one for this song replaces */
    private Sheet findSame(Song song, String exceptId) {
        for (Sheet sheet : sheets) {
            if (!sheet.id.equals(exceptId) && sheet.song.hasNameOf(song) && sheet.song.hasVersionOf(song)) {
                return sheet;
            }
        }
        return null;
    }

    boolean has(Song song, String exceptId) {
        return findSame(song, exceptId) != null;
    }

    /** What the user has written, or the song of OpenLP with that name */
    Song getSong(String text) {
        String wanted = text.trim();
        for (Song song : titles) {
            if (song.getLabel().equals(wanted)) {
                return song;
            }
        }
        Song written = new Song(wanted, Collections.singletonList(wanted), "");
        for (Song song : titles) {
            if (Song.simplify(song.getLabel()).equals(Song.simplify(wanted))
                    || (song.version.isEmpty() && song.hasNameOf(written))) {
                return song;
            }
        }
        return written;
    }

    /** Give a sheet to another song. What that song had is deleted. */
    void move(Sheet sheet, Song song) throws IOException {
        List<Sheet> changed = new ArrayList<>(sheets);
        Sheet old = findSame(song, sheet.id);
        changed.remove(old);
        changed.set(changed.indexOf(sheet), new Sheet(sheet.id, song));
        save(changed);
        deleteFile(old);
    }

    void remove(Sheet sheet) throws IOException {
        List<Sheet> changed = new ArrayList<>(sheets);
        changed.remove(sheet);
        save(changed);
        deleteFile(sheet);
    }

    private void put(Sheet sheet) throws IOException {
        List<Sheet> changed = new ArrayList<>(sheets);
        Sheet old = findSame(sheet.song, sheet.id);
        changed.remove(old);
        changed.add(sheet);
        save(changed);
        deleteFile(old);
    }

    private void deleteFile(Sheet sheet) {
        if (sheet != null) {
            delete(getFile(sheet));
        }
    }

    // ---- Files ----

    /** Copy a PDF, and give it to a song */
    void add(Uri uri, Song song, Done<Sheet> done) {
        Sheet sheet = new Sheet(UUID.randomUUID().toString(), song);
        File file = getFile(sheet);
        run(worker, () -> {
            try {
                try (InputStream input = open(uri); OutputStream output = new FileOutputStream(file)) {
                    copy(input, output, MAX_FILE);
                }
                check(file);
            } catch (IOException | RuntimeException error) {
                delete(file);
                throw error;
            }
            return sheet;
        }, (result, error) -> {
            if (error == null) {
                try {
                    put(sheet);
                } catch (IOException saveError) {
                    delete(file);
                    done.onDone(null, saveError);
                    return;
                }
            }
            done.onDone(result, error);
        });
    }

    /** Put all the sheets and their songs into one file */
    void exportTo(Uri uri, Done<Integer> done) {
        List<Sheet> all = getSheets();
        run(worker, () -> {
            OutputStream file = context.getContentResolver().openOutputStream(uri, "wt");
            if (file == null) {
                throw new FileNotFoundException();
            }
            try (ZipOutputStream zip = new ZipOutputStream(new BufferedOutputStream(file))) {
                zip.putNextEntry(new ZipEntry(INDEX));
                zip.write(new JSONObject().put("format", FORMAT).put("version", 1).put("sheets", write(all)).toString()
                        .getBytes(StandardCharsets.UTF_8));
                zip.closeEntry();
                // A PDF is already compressed
                zip.setLevel(1);
                for (Sheet sheet : all) {
                    zip.putNextEntry(new ZipEntry(sheet.id + ".pdf"));
                    try (InputStream input = new FileInputStream(getFile(sheet))) {
                        copy(input, zip, MAX_FILE);
                    }
                    zip.closeEntry();
                }
            }
            return all.size();
        }, done);
    }

    /** Read what another device has exported. Nothing is changed before finishImport. */
    void readImport(Uri uri, Done<Import> done) {
        File temporary = new File(context.getCacheDir(), "import");
        run(worker, () -> {
            delete(temporary);
            if (!temporary.mkdirs()) {
                throw new IOException("No folder");
            }
            try {
                return readZip(uri, temporary);
            } catch (IOException | JSONException | RuntimeException error) {
                delete(temporary);
                throw error;
            }
        }, done);
    }

    private Import readZip(Uri uri, File temporary) throws IOException, JSONException {
        List<Sheet> listed = null;
        Map<String, File> files = new HashMap<>();
        long size = 0;
        try (ZipInputStream zip = new ZipInputStream(new BufferedInputStream(open(uri)))) {
            for (ZipEntry entry = zip.getNextEntry(); entry != null; entry = zip.getNextEntry()) {
                String name = entry.getName();
                if (name.equals(INDEX) && listed == null) {
                    ByteArrayOutputStream text = new ByteArrayOutputStream();
                    copy(zip, text, MAX_INDEX);
                    JSONObject data = new JSONObject(text.toString("UTF-8"));
                    if (!data.optString("format").equals(FORMAT)) {
                        throw new WrongFileException(null);
                    }
                    listed = read(data.getJSONArray("sheets"));
                } else if (name.matches("[0-9a-f-]{36}\\.pdf") && files.size() < MAX_SHEETS) {
                    // The name can only be the one of a file in this folder
                    File file = new File(temporary, name);
                    try (OutputStream output = new FileOutputStream(file)) {
                        size += copy(zip, output, Math.min(MAX_FILE, MAX_ALL - size));
                    }
                    files.put(name.substring(0, 36), file);
                }
            }
        }
        if (listed == null) {
            throw new WrongFileException(null);
        }
        List<Sheet> complete = new ArrayList<>();
        for (Sheet sheet : listed) {
            File file = files.get(sheet.id);
            if (file != null && file.exists()) {
                check(file);
                // Another number, as the same file could be here already
                Sheet renamed = new Sheet(UUID.randomUUID().toString(), sheet.song);
                if (!file.renameTo(new File(temporary, renamed.id + ".pdf"))) {
                    throw new IOException("Not moved");
                }
                complete.add(renamed);
            }
        }
        return new Import(temporary, complete);
    }

    int countSame(Import data) {
        int count = 0;
        for (Sheet sheet : data.sheets) {
            count += has(sheet.song, null) ? 1 : 0;
        }
        return count;
    }

    /**
     * Put the sheets of the other device with those of this one
     *
     * @param replaces Whether they replace the sheets which the same songs have here
     * @return How many have been added
     */
    int finishImport(Import data, boolean replaces) throws IOException {
        int count = 0;
        try {
            for (Sheet sheet : data.sheets) {
                if (!replaces && has(sheet.song, null)) {
                    continue;
                }
                if (!new File(data.folder, sheet.id + ".pdf").renameTo(getFile(sheet))) {
                    throw new IOException("Not moved");
                }
                put(sheet);
                count++;
            }
        } finally {
            cancelImport(data);
        }
        return count;
    }

    void cancelImport(Import data) {
        delete(data.folder);
    }

    // ---- The names of the songs ----

    /** Get the names from OpenLP. Without an answer those of the last time stay. */
    void loadTitles(String address) {
        run(network, () -> {
            HttpURLConnection connection = (HttpURLConnection) new URL("http://" + address
                    + "/api/v2/plugins/songs/titles").openConnection();
            connection.setConnectTimeout(4000);
            connection.setReadTimeout(15000);
            connection.setInstanceFollowRedirects(false);
            try {
                if (connection.getResponseCode() != 200) {
                    throw new IOException("Answer " + connection.getResponseCode());
                }
                ByteArrayOutputStream text = new ByteArrayOutputStream();
                copy(connection.getInputStream(), text, MAX_INDEX);
                List<Song> found = readSongs(text.toString("UTF-8"));
                if (!found.isEmpty()) {
                    write(titlesFile, text.toByteArray());
                }
                return found;
            } finally {
                connection.disconnect();
            }
        }, (found, error) -> {
            if (error == null && !found.isEmpty()) {
                titles = found;
            }
        });
    }

    private static List<Song> readSongs(String text) throws JSONException {
        JSONArray data = new JSONArray(text);
        List<Song> songs = new ArrayList<>();
        for (int position = 0; position < data.length(); position++) {
            Song song = Song.read(data.getJSONObject(position));
            if (!song.names.isEmpty()) {
                songs.add(song);
            }
        }
        return songs;
    }

    private List<Song> readTitles() {
        try {
            return readSongs(new String(titlesFile.readFully(), StandardCharsets.UTF_8));
        } catch (IOException | JSONException error) {
            return Collections.emptyList();
        }
    }

    // ---- Tools ----

    private List<Sheet> readSheets() {
        try {
            return read(new JSONArray(new String(index.readFully(), StandardCharsets.UTF_8)));
        } catch (FileNotFoundException error) {
            return new ArrayList<>();
        } catch (IOException | JSONException error) {
            Log.w("OpenLP", "The list can not be read", error);
            return new ArrayList<>();
        }
    }

    private void save(List<Sheet> changed) throws IOException {
        try {
            write(index, write(changed).toString().getBytes(StandardCharsets.UTF_8));
        } catch (JSONException error) {
            throw new IOException(error);
        }
        sheets.clear();
        sheets.addAll(changed);
    }

    private static void write(AtomicFile file, byte[] data) throws IOException {
        FileOutputStream output = file.startWrite();
        try {
            output.write(data);
            file.finishWrite(output);
        } catch (IOException error) {
            file.failWrite(output);
            throw error;
        }
    }

    private static List<Sheet> read(JSONArray data) throws JSONException {
        List<Sheet> found = new ArrayList<>();
        for (int position = 0; position < Math.min(data.length(), MAX_SHEETS); position++) {
            JSONObject item = data.getJSONObject(position);
            Song song = Song.read(item);
            if (item.getString("id").matches("[0-9a-f-]{36}") && !song.names.isEmpty()) {
                found.add(new Sheet(item.getString("id"), song));
            }
        }
        return found;
    }

    private static JSONArray write(List<Sheet> all) throws JSONException {
        JSONArray data = new JSONArray();
        for (Sheet sheet : all) {
            data.put(sheet.song.write().put("id", sheet.id));
        }
        return data;
    }

    private InputStream open(Uri uri) throws IOException {
        try {
            InputStream input = context.getContentResolver().openInputStream(uri);
            if (input == null) {
                throw new FileNotFoundException();
            }
            return input;
        } catch (SecurityException error) {
            throw new IOException(error);
        }
    }

    /** Only what can be shown is kept */
    private static void check(File file) throws IOException {
        try (ParcelFileDescriptor descriptor = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY);
             PdfRenderer renderer = new PdfRenderer(descriptor)) {
            if (renderer.getPageCount() < 1) {
                throw new WrongFileException(null);
            }
        } catch (IOException | RuntimeException error) {
            throw new WrongFileException(error);
        }
    }

    private static long copy(InputStream input, OutputStream output, long limit) throws IOException {
        byte[] buffer = new byte[1 << 16];
        long size = 0;
        for (int count = input.read(buffer); count >= 0; count = input.read(buffer)) {
            size += count;
            if (size > limit) {
                throw new IOException("Too big");
            }
            output.write(buffer, 0, count);
        }
        return size;
    }

    private static void delete(File file) {
        File[] inside = file.listFiles();
        if (inside != null) {
            for (File child : inside) {
                delete(child);
            }
        }
        if (file.exists() && !file.delete()) {
            Log.w("OpenLP", "Not deleted: " + file.getName());
        }
    }

    private <T> void run(ExecutorService executor, Work<T> work, Done<T> done) {
        executor.execute(() -> {
            T result = null;
            Exception problem = null;
            try {
                result = work.run();
            } catch (IOException | JSONException | RuntimeException error) {
                Log.w("OpenLP", "Not done", error);
                problem = error;
            }
            T finalResult = result;
            Exception finalProblem = problem;
            handler.post(() -> done.onDone(finalResult, finalProblem));
        });
    }
}
