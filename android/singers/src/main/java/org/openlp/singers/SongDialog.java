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
import android.view.View;
import android.view.WindowManager;
import android.widget.ArrayAdapter;
import android.widget.AutoCompleteTextView;

import java.util.ArrayList;
import java.util.List;

/** Asks which song a PDF belongs to. The songs of OpenLP are proposed while the user writes. */
final class SongDialog {
    interface Listener {
        void onSong(Song song);
    }

    private SongDialog() {
    }

    static void show(Activity activity, String text, Listener listener) {
        Library library = Library.get(activity);
        View view = View.inflate(activity, R.layout.song, null);
        AutoCompleteTextView field = view.findViewById(R.id.song_title);
        List<String> labels = new ArrayList<>();
        for (Song song : library.getTitles()) {
            labels.add(song.getLabel());
        }
        field.setAdapter(new ArrayAdapter<>(activity, android.R.layout.simple_dropdown_item_1line, labels));
        view.findViewById(R.id.song_help).setVisibility(labels.isEmpty() ? View.VISIBLE : View.GONE);
        field.setText(text, false);
        field.selectAll();
        AlertDialog dialog = new AlertDialog.Builder(activity).setTitle(R.string.which_song).setView(view)
                .setPositiveButton(R.string.save, null).setNegativeButton(R.string.cancel, null).create();
        if (dialog.getWindow() != null) {
            dialog.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
        }
        dialog.show();
        // The dialog stays open until there is a title
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(button -> {
            String title = field.getText().toString().trim();
            if (title.isEmpty()) {
                field.setError(activity.getString(R.string.title_missing));
                return;
            }
            dialog.dismiss();
            listener.onSong(library.getSong(title));
        });
    }
}
