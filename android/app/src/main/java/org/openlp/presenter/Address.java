/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

/** The address of the computer with OpenLP */
final class Address {
    static final int DEFAULT_PORT = 4316;

    private Address() {
    }

    /**
     * Understand what the user wrote: "192.168.1.5", "192.168.1.5:4316" or the whole address of the page
     *
     * @return "host:port", or null if it is not an address
     */
    static String normalize(String text) {
        if (text == null) {
            return null;
        }
        String value = text.trim().replaceFirst("^[A-Za-z]+://", "").replaceFirst("[/?#].*$", "");
        if (!value.matches("[A-Za-z0-9.-]+(:[0-9]{1,5})?")) {
            return null;
        }
        if (!value.contains(":")) {
            value += ":" + DEFAULT_PORT;
        }
        return Integer.parseInt(value.substring(value.indexOf(':') + 1)) > 65535 ? null : value;
    }

    /** @return The code which lets the page in, when the user has pasted the whole link, or null */
    static String getPair(String text) {
        String value = text == null ? "" : text.trim();
        int index = value.indexOf("#pair=");
        String pair = index < 0 ? "" : value.substring(index + 6);
        return pair.matches("[A-Za-z0-9_-]{16,128}") ? pair : null;
    }

    static String getHost(String address) {
        return address.substring(0, address.indexOf(':'));
    }

    /** The screen is only sent to a computer of the local network */
    static boolean isLocal(String host) {
        if (host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")) {
            String[] parts = host.split("\\.");
            int first = Integer.parseInt(parts[0]);
            int second = Integer.parseInt(parts[1]);
            return first == 10 || first == 127 || (first == 192 && second == 168)
                    || (first == 172 && second >= 16 && second <= 31) || (first == 169 && second == 254)
                    || (first == 100 && second >= 64 && second <= 127);
        }
        // A name without a domain, or one of the local network
        return host.matches("[A-Za-z0-9-]*[A-Za-z][A-Za-z0-9-]*(\\.(local|lan|home|internal))?");
    }
}
