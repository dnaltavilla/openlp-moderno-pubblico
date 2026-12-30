/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

import android.net.Uri;

/** Where to send the screen. It comes from the page of OpenLP, and is only valid once and for some minutes. */
final class ShareTarget {
    final String host;
    final int port;
    final String ticket;
    final String fingerprint;
    /** The address of the page, to open it the next time */
    final String page;
    /** What lets the page in without the password, or null */
    final String pair;

    /** This OpenLP can receive a video without losing anything. Older ones only know WebRTC. */
    final boolean canStream;

    private ShareTarget(String host, int port, String ticket, String fingerprint, String page, String pair,
            boolean canStream) {
        this.canStream = canStream;
        this.host = host;
        this.port = port;
        this.ticket = ticket;
        this.fingerprint = fingerprint;
        this.page = page;
        this.pair = pair;
    }

    /** The same computer after OpenLP was opened again */
    ShareTarget renew(int port, String ticket, String fingerprint) {
        return new ShareTarget(host, port, ticket, fingerprint, page, pair, canStream);
    }

    /**
     * Read "host=...&port=...&ticket=...&fingerprint=...&page=...&pair=..."
     *
     * @return The target, or null if something is missing or strange
     */
    static ShareTarget parse(String query) {
        if (query == null) {
            return null;
        }
        Uri uri = Uri.parse("openlp://share?" + query);
        String host = uri.getQueryParameter("host");
        String port = uri.getQueryParameter("port");
        String ticket = uri.getQueryParameter("ticket");
        String fingerprint = uri.getQueryParameter("fingerprint");
        if (host == null || !Address.isLocal(host) || port == null || !port.matches("[0-9]{1,5}")
                || Integer.parseInt(port) > 65535 || ticket == null || !ticket.matches("[A-Za-z0-9_-]{16,128}")
                || fingerprint == null || !fingerprint.matches("[0-9a-f]{64}")) {
            return null;
        }
        String page = Address.normalize(uri.getQueryParameter("page"));
        if (page != null && !Address.getHost(page).equals(host)) {
            page = null;
        }
        String pair = uri.getQueryParameter("pair");
        if (pair != null && !pair.matches("[A-Za-z0-9_-]{16,128}")) {
            pair = null;
        }
        return new ShareTarget(host, Integer.parseInt(port), ticket, fingerprint, page, pair,
                "1".equals(uri.getQueryParameter("stream")));
    }
}
