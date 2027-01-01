/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

import android.os.Build;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.cert.CertificateEncodingException;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Locale;

import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** Talks with the part of OpenLP which receives screens. All of this blocks, so it runs in its own thread. */
final class Signaling {
    private static final int TIMEOUT = 8000;
    /** In the local network a computer answers at once, or it is not there */
    private static final int CONNECT_TIMEOUT = 3000;
    /** How long it waits for OpenLP to be open again, in milliseconds */
    static final long LOST_TIME = 10 * 60 * 1000;
    private static final int MAX_ANSWER = 1 << 20;

    // The network of a video has its own thread
    private volatile ShareTarget target;
    private volatile SSLContext context;
    private volatile String token = "";
    /** What lets this device go on after OpenLP was closed and opened again. Older ones do not give it. */
    private String replacedBy = "";
    private String resumeKey = "";
    private String name;
    private Sender.Kind kind;
    /** What the user wants, until OpenLP knows it */
    private Boolean wantedPause;
    /** Whether the audience only sees the last picture, or null for an older OpenLP which can not do it */
    private Boolean isPaused;

    Signaling(ShareTarget target) throws GeneralSecurityException {
        setTarget(target);
    }

    private void setTarget(ShareTarget target) throws GeneralSecurityException {
        SSLContext created = SSLContext.getInstance("TLS");
        created.init(null, new TrustManager[]{new PinnedCertificate(target.fingerprint)}, null);
        context = created;
        this.target = target;
    }

    /** What the user of OpenLP can recognize */
    static String getDeviceName() {
        return Build.MODEL.startsWith(Build.MANUFACTURER) ? Build.MODEL : Build.MANUFACTURER + " " + Build.MODEL;
    }

    JSONObject request(String name, Sender.Kind kind) throws IOException {
        this.name = name;
        this.kind = kind;
        JSONObject answer = post("request", "ticket", target.ticket, "name", name, "kind",
                kind.name().toLowerCase(Locale.ROOT), "resume", resumeKey);
        token = answer.optString("token");
        resumeKey = answer.optString("resume");
        return answer;
    }

    /**
     * Go on after OpenLP was closed and opened again
     *
     * @return false when it does not want this device any more, or does not know how to do it
     * @throws IOException It is not open yet
     */
    boolean resume() throws IOException {
        if (resumeKey.isEmpty() || target.page == null) {
            return false;
        }
        HttpURLConnection connection = (HttpURLConnection)
                new URL("http://" + target.page + "/api/v2/presenter/share/resume").openConnection();
        try {
            connection.setConnectTimeout(CONNECT_TIMEOUT);
            connection.setReadTimeout(TIMEOUT);
            connection.setRequestMethod("POST");
            connection.setRequestProperty("Content-Type", "application/json");
            connection.setDoOutput(true);
            byte[] body = new JSONObject().put("resume", resumeKey).toString().getBytes(StandardCharsets.UTF_8);
            connection.setFixedLengthStreamingMode(body.length);
            try (OutputStream output = connection.getOutputStream()) {
                output.write(body);
            }
            int status = connection.getResponseCode();
            if (status == 403 || status == 404) {
                InputStream stream = connection.getErrorStream();
                if (stream != null) {
                    // Another device has begun to share in the meantime
                    replacedBy = new JSONObject(read(stream)).optString("by", replacedBy);
                }
                return false;
            }
            if (status != 200) {
                // It has just started
                throw new IOException("OpenLP is not ready: " + status);
            }
            JSONObject answer = new JSONObject(read(connection.getInputStream()));
            setTarget(target.renew(answer.getInt("port"), answer.getString("ticket"),
                    answer.getString("fingerprint")));
        } catch (JSONException | GeneralSecurityException error) {
            throw new IOException(error);
        } finally {
            connection.disconnect();
        }
        // The audience must not see what the user has hidden
        boolean wasPaused = wantedPause == null ? Boolean.TRUE.equals(isPaused) : wantedPause;
        if (request(name, kind).optString("token").isEmpty()) {
            return false;
        }
        wantedPause = wasPaused ? Boolean.TRUE : null;
        return true;
    }

    JSONObject getStatus() throws IOException {
        return getStatus(new JSONObject());
    }

    /** OpenLP keeps the last picture. It is told with the next question, and again until it has answered. */
    void setPaused(boolean isPaused) {
        wantedPause = isPaused;
    }

    /** The name of the device which shares now instead of this one, or nothing */
    String getReplacedBy() {
        return replacedBy;
    }

    Boolean isPaused() {
        return isPaused;
    }

    /** @param numbers How it goes on this device, for the window of OpenLP */
    JSONObject getStatus(JSONObject numbers) throws IOException {
        JSONObject answer = wantedPause == null ? post("status", "token", token, "numbers", numbers)
                : post("status", "token", token, "numbers", numbers, "paused", wantedPause);
        replacedBy = answer.optString("by");
        if (answer.optString("state").equals("accepted")) {
            wantedPause = null;
            isPaused = answer.has("paused") ? (Boolean) answer.optBoolean("paused") : null;
        }
        return answer;
    }

    /** Open a connection for a video. Everything which is written into it arrives, and in the right order. */
    Socket openStream() throws IOException {
        Socket plain = new Socket();
        try {
            plain.connect(new InetSocketAddress(target.host, target.port), CONNECT_TIMEOUT);
            plain.setTcpNoDelay(true);
            plain.setSoTimeout(TIMEOUT);
            Socket socket = context.getSocketFactory().createSocket(plain, target.host, target.port, true);
            socket.getOutputStream().write(("POST /stream HTTP/1.1\r\nHost: " + target.host + "\r\nX-OpenLP-Token: "
                    + token + "\r\nContent-Type: video/x-matroska\r\nConnection: close\r\n\r\n")
                    .getBytes(StandardCharsets.US_ASCII));
            StringBuilder answer = new StringBuilder();
            InputStream input = socket.getInputStream();
            while (answer.indexOf("\r\n\r\n") < 0) {
                int next = input.read();
                if (next < 0 || answer.length() > 4096) {
                    throw new IOException("OpenLP does not take the video");
                }
                answer.append((char) next);
            }
            if (!answer.toString().matches("(?s)HTTP/1\\.[01] 200 .*")) {
                throw new IOException("OpenLP does not take the video: " + answer.substring(0, answer.indexOf("\r")));
            }
            return socket;
        } catch (IOException | RuntimeException error) {
            plain.close();
            throw error;
        }
    }

    JSONObject offer(String sdp) throws IOException {
        return post("offer", "token", token, "sdp", sdp);
    }

    /** Tell it more than once if it does not arrive, or the audience would go on seeing the last picture */
    void stop() throws IOException {
        for (int left = 2; !token.isEmpty(); left--) {
            try {
                post("stop", "token", token);
                return;
            } catch (IOException error) {
                if (left == 0) {
                    throw error;
                }
            }
        }
    }

    private JSONObject post(String action, Object... values) throws IOException {
        HttpsURLConnection connection =
                (HttpsURLConnection) new URL("https", target.host, target.port, "/" + action).openConnection();
        try {
            connection.setSSLSocketFactory(context.getSocketFactory());
            // The certificate itself is known, so its name says nothing more
            connection.setHostnameVerifier((name, session) -> true);
            connection.setConnectTimeout(CONNECT_TIMEOUT);
            connection.setReadTimeout(TIMEOUT);
            connection.setRequestMethod("POST");
            connection.setRequestProperty("Content-Type", "application/json");
            connection.setDoOutput(true);
            JSONObject data = new JSONObject();
            for (int index = 0; index < values.length; index += 2) {
                data.put((String) values[index], values[index + 1]);
            }
            byte[] body = data.toString().getBytes(StandardCharsets.UTF_8);
            connection.setFixedLengthStreamingMode(body.length);
            try (OutputStream output = connection.getOutputStream()) {
                output.write(body);
            }
            int status = connection.getResponseCode();
            InputStream stream = status < 400 ? connection.getInputStream() : connection.getErrorStream();
            JSONObject answer = new JSONObject(stream == null ? "{}" : read(stream));
            answer.put("status", status);
            return answer;
        } catch (JSONException error) {
            throw new IOException(error);
        } finally {
            connection.disconnect();
        }
    }

    private static String read(InputStream stream) throws IOException {
        try (InputStream input = stream) {
            ByteArrayOutputStream result = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            int count;
            while ((count = input.read(buffer)) > 0) {
                result.write(buffer, 0, count);
                if (result.size() > MAX_ANSWER) {
                    throw new IOException("The answer is too long");
                }
            }
            return new String(result.toByteArray(), StandardCharsets.UTF_8);
        }
    }

    /** OpenLP makes its own certificate. The page told which one it is, so nobody else can take its place. */
    @SuppressWarnings("CustomX509TrustManager")
    private static final class PinnedCertificate implements X509TrustManager {
        private final String fingerprint;

        PinnedCertificate(String fingerprint) {
            this.fingerprint = fingerprint;
        }

        @Override
        public void checkClientTrusted(X509Certificate[] chain, String type) throws CertificateException {
            throw new CertificateException("Not a server");
        }

        @Override
        public void checkServerTrusted(X509Certificate[] chain, String type) throws CertificateException {
            StringBuilder found = new StringBuilder();
            try {
                for (byte value : MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded())) {
                    found.append(String.format("%02x", value));
                }
            } catch (CertificateEncodingException error) {
                throw error;
            } catch (GeneralSecurityException error) {
                throw new CertificateException(error);
            }
            if (!fingerprint.contentEquals(found)) {
                throw new CertificateException("This is not the computer of the page");
            }
        }

        @Override
        public X509Certificate[] getAcceptedIssuers() {
            return new X509Certificate[0];
        }
    }
}
