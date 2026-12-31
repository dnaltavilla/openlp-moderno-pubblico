/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.singers;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * The names of a song. Every computer with OpenLP has its own numbers for the songs, so a song is known by its names.
 */
final class Song {
    final String title;
    /** The title and the alternate titles */
    final List<String> names;
    /** The name of the version, or nothing */
    final String version;
    /** The number of the song on Innari.it, or nothing */
    final String innariId;

    Song(String title, List<String> names, String version) {
        this(title, names, version, "");
    }

    private Song(String title, List<String> names, String version, String innariId) {
        this.title = title;
        this.names = names;
        this.version = version;
        this.innariId = innariId;
    }

    /** What the page or OpenLP tells: the names, or the title with the alternate titles after each "@" */
    static Song read(JSONObject data) throws JSONException {
        String title = data.optString("title").trim();
        Set<String> names = new LinkedHashSet<>();
        JSONArray given = data.optJSONArray("names");
        if (given != null) {
            for (int index = 0; index < given.length(); index++) {
                names.add(given.getString(index).trim());
            }
        } else {
            names.add(title);
            for (String name : data.optString("alternate_title").split("@")) {
                names.add(name.trim());
            }
        }
        names.remove("");
        return new Song(title, new ArrayList<>(names), data.optString("version").trim(),
                Innari.checkId(data.optString("innari")));
    }

    JSONObject write() throws JSONException {
        return new JSONObject().put("title", title).put("names", new JSONArray(names)).put("version", version);
    }

    /** What the user reads */
    String getLabel() {
        return version.isEmpty() ? title : title + " (" + version + ")";
    }

    boolean hasNameOf(Song other) {
        for (String name : names) {
            for (String otherName : other.names) {
                if (simplify(name).equals(simplify(otherName))) {
                    return true;
                }
            }
        }
        return false;
    }

    boolean hasVersionOf(Song other) {
        return simplify(version).equals(simplify(other.version));
    }

    /** Capital letters, accents and punctuation make no difference */
    static String simplify(String text) {
        String simple = Normalizer.normalize(text, Normalizer.Form.NFD).replaceAll("\\p{M}+", "")
                .toLowerCase(Locale.ROOT).replaceAll("[^\\p{L}\\p{N}]+", " ").trim();
        return simple.isEmpty() ? text.trim() : simple;
    }
}
