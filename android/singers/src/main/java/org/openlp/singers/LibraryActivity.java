/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.singers;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.EditText;
import android.widget.ListView;
import android.widget.PopupMenu;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONException;

import java.io.IOException;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.zip.ZipException;

/** The PDF files of the singer: add, find, give to another song, delete, and take them to another device */
public class LibraryActivity extends Activity {
    private static final int PICK = 1;
    private static final int EXPORT = 2;
    private static final int IMPORT = 3;

    private Library library;
    private EditText search;
    private final List<Library.Sheet> visible = new ArrayList<>();
    private final BaseAdapter adapter = new Adapter();

    @Override
    protected void attachBaseContext(Context base) {
        super.attachBaseContext(Look.apply(base));
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.library);
        library = Library.get(this);
        search = findViewById(R.id.search);
        ListView list = findViewById(R.id.sheets);
        list.setEmptyView(findViewById(R.id.no_sheets));
        list.setAdapter(adapter);
        list.setOnItemClickListener((parent, view, position, id) -> {
            startActivity(new Intent(this, MainActivity.class).putExtra(MainActivity.EXTRA_SHEET,
                    visible.get(position).id).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP));
            finish();
        });
        search.addTextChangedListener(new TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence text, int start, int count, int after) {
            }

            @Override
            public void onTextChanged(CharSequence text, int start, int before, int count) {
            }

            @Override
            public void afterTextChanged(Editable text) {
                update();
            }
        });
        findViewById(R.id.back).setOnClickListener(view -> finish());
        findViewById(R.id.add).setOnClickListener(view -> start(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("application/pdf")
                .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true), PICK));
        findViewById(R.id.export_all).setOnClickListener(view -> start(new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("application/zip").putExtra(Intent.EXTRA_TITLE,
                        "OpenLP-" + new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).format(new Date()) + ".zip"),
                EXPORT));
        findViewById(R.id.import_all).setOnClickListener(view -> start(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*").putExtra(Intent.EXTRA_MIME_TYPES,
                        new String[]{"application/zip", "application/x-zip-compressed", "application/octet-stream"}),
                IMPORT));
        update();
        if (state == null && Intent.ACTION_SEND.equals(getIntent().getAction())) {
            Uri shared = getIntent().getParcelableExtra(Intent.EXTRA_STREAM);
            // Another app could give the address of a file of this one
            if (shared != null && "content".equals(shared.getScheme())) {
                addOne(shared);
            }
        }
    }

    private void start(Intent intent, int request) {
        try {
            startActivityForResult(intent, request);
        } catch (ActivityNotFoundException error) {
            toast(getString(R.string.no_files_app));
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (result != RESULT_OK || data == null) {
            return;
        }
        if (request == PICK && data.getClipData() != null && data.getClipData().getItemCount() > 1) {
            List<Uri> files = new ArrayList<>();
            for (int position = 0; position < data.getClipData().getItemCount(); position++) {
                files.add(data.getClipData().getItemAt(position).getUri());
            }
            addMany(files);
            return;
        }
        Uri file = data.getData() != null || data.getClipData() == null ? data.getData()
                : data.getClipData().getItemAt(0).getUri();
        if (file == null) {
            return;
        }
        if (request == PICK) {
            addOne(file);
        } else if (request == EXPORT) {
            setBusy(true);
            library.exportTo(file, (count, error) -> {
                setBusy(false);
                toast(error == null ? getString(R.string.exported, count) : getString(R.string.not_saved));
            });
        } else if (request == IMPORT) {
            setBusy(true);
            library.readImport(file, this::onImportRead);
        }
    }

    // ---- Adding ----

    private void addOne(Uri file) {
        SongDialog.show(this, library.getSong(getName(file)).getLabel(), song -> askReplace(song, null,
                () -> copy(file, song)));
    }

    private void copy(Uri file, Song song) {
        setBusy(true);
        library.add(file, song, (sheet, error) -> {
            setBusy(false);
            update();
            toast(error == null ? getString(R.string.added, song.getLabel()) : getString(
                    error instanceof Library.WrongFileException ? R.string.wrong_file : R.string.not_saved));
        });
    }

    /** Several files are given to the songs of their names. The list shows them, where a wrong one can be changed. */
    private void addMany(List<Uri> files) {
        setBusy(true);
        int[] counts = {files.size(), 0, 0};
        List<Song> given = new ArrayList<>();
        for (Uri file : files) {
            Song song = library.getSong(getName(file));
            boolean isTwice = library.has(song, null);
            for (Song other : given) {
                isTwice |= other.hasNameOf(song) && other.hasVersionOf(song);
            }
            if (isTwice) {
                // What is here is not replaced without asking
                String name = library.getSong(getName(file)).getLabel() + " – " + (given.size() + 1);
                song = new Song(name, java.util.Collections.singletonList(name), "");
            }
            given.add(song);
            library.add(file, song, (sheet, error) -> {
                counts[error == null ? 1 : 2]++;
                if (counts[1] + counts[2] == counts[0]) {
                    setBusy(false);
                    update();
                    toast(getString(R.string.added_many, counts[1], counts[0]));
                }
            });
        }
    }

    /** The name of a file, without its ending */
    private String getName(Uri file) {
        String name = null;
        try (Cursor cursor = getContentResolver().query(file, new String[]{OpenableColumns.DISPLAY_NAME}, null, null,
                null)) {
            if (cursor != null && cursor.moveToFirst()) {
                name = cursor.getString(0);
            }
        } catch (RuntimeException ignored) {
            // The other app does not tell it
        }
        return name == null || name.trim().isEmpty() ? "PDF" : name.replaceFirst("(?i)\\.pdf$", "").replace('_', ' ')
                .trim();
    }

    private void askReplace(Song song, String exceptId, Runnable action) {
        if (!library.has(song, exceptId)) {
            action.run();
            return;
        }
        new AlertDialog.Builder(this).setMessage(getString(R.string.replace_question, song.getLabel()))
                .setPositiveButton(R.string.replace, (dialog, button) -> action.run())
                .setNegativeButton(R.string.cancel, null).show();
    }

    // ---- From another device ----

    private void onImportRead(Library.Import data, Exception error) {
        setBusy(false);
        if (error != null) {
            toast(getString(error instanceof Library.WrongFileException || error instanceof JSONException
                    || error instanceof ZipException ? R.string.wrong_import : R.string.not_saved));
            return;
        }
        if (isDestroyed()) {
            library.cancelImport(data);
            return;
        }
        int same = library.countSame(data);
        if (same == 0) {
            finishImport(data, false);
            return;
        }
        new AlertDialog.Builder(this).setTitle(R.string.import_all)
                .setMessage(getString(R.string.import_same, data.sheets.size(), same))
                .setPositiveButton(R.string.import_replace, (dialog, button) -> finishImport(data, true))
                .setNegativeButton(R.string.import_keep, (dialog, button) -> finishImport(data, false))
                .setNeutralButton(R.string.cancel, (dialog, button) -> library.cancelImport(data))
                .setOnCancelListener(dialog -> library.cancelImport(data)).show();
    }

    private void finishImport(Library.Import data, boolean replaces) {
        try {
            toast(getString(R.string.imported, library.finishImport(data, replaces)));
        } catch (IOException error) {
            toast(getString(R.string.not_saved));
        }
        update();
    }

    // ---- The list ----

    private void showMenu(View anchor, Library.Sheet sheet) {
        PopupMenu menu = new PopupMenu(this, anchor);
        menu.getMenu().add(0, 1, 0, R.string.change_song);
        menu.getMenu().add(0, 2, 1, R.string.delete);
        menu.setOnMenuItemClickListener(item -> {
            if (item.getItemId() == 1) {
                SongDialog.show(this, sheet.song.getLabel(), song -> askReplace(song, sheet.id,
                        () -> change(() -> library.move(sheet, song))));
            } else {
                new AlertDialog.Builder(this).setMessage(getString(R.string.delete_question, sheet.song.getLabel()))
                        .setPositiveButton(R.string.delete, (dialog, button) -> change(() -> library.remove(sheet)))
                        .setNegativeButton(R.string.cancel, null).show();
            }
            return true;
        });
        menu.show();
    }

    private interface Change {
        void run() throws IOException;
    }

    private void change(Change change) {
        try {
            change.run();
        } catch (IOException error) {
            toast(getString(R.string.not_saved));
        }
        update();
    }

    private void update() {
        String wanted = Song.simplify(search.getText().toString());
        List<Library.Sheet> all = library.getSheets();
        visible.clear();
        for (Library.Sheet sheet : all) {
            if (Song.simplify(sheet.song.getLabel() + " " + String.join(" ", sheet.song.names)).contains(wanted)) {
                visible.add(sheet);
            }
        }
        ((TextView) findViewById(R.id.no_sheets)).setText(all.isEmpty() ? R.string.library_empty
                : R.string.nothing_found);
        findViewById(R.id.export_all).setEnabled(!all.isEmpty());
        adapter.notifyDataSetChanged();
    }

    private void setBusy(boolean isBusy) {
        findViewById(R.id.busy).setVisibility(isBusy ? View.VISIBLE : View.INVISIBLE);
        for (int id : new int[]{R.id.add, R.id.import_all, R.id.export_all}) {
            findViewById(id).setEnabled(!isBusy);
        }
        if (!isBusy) {
            update();
        }
    }

    private void toast(String text) {
        Toast.makeText(this, text, Toast.LENGTH_LONG).show();
    }

    private final class Adapter extends BaseAdapter {
        @Override
        public int getCount() {
            return visible.size();
        }

        @Override
        public Object getItem(int position) {
            return visible.get(position);
        }

        @Override
        public long getItemId(int position) {
            return position;
        }

        @Override
        public View getView(int position, View old, ViewGroup parent) {
            View line = old != null ? old : getLayoutInflater().inflate(R.layout.sheet, parent, false);
            Library.Sheet sheet = visible.get(position);
            ((TextView) line.findViewById(R.id.sheet_title)).setText(sheet.song.getLabel());
            line.findViewById(R.id.sheet_menu).setOnClickListener(view -> showMenu(view, sheet));
            return line;
        }
    }
}
