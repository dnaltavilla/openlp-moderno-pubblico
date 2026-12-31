/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.singers;

import android.annotation.SuppressLint;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.ProgressBar;

/**
 * The page of Innari.it, on the song which is live in OpenLP. The singer logs in there as in a browser: the app never
 * sees the password, and the page can not reach anything of the app.
 */
final class Innari {
    interface Listener {
        /** The wanted page can be read */
        void onReady();

        /** The site can not be reached */
        void onFailed();

        /** The singer has chosen the login which does not work in an app */
        void onGoogleLogin();

        /** Android has taken the memory of the page */
        void onGone();
    }

    private static final String HOST = "innari.it";
    private static final String PAGE = "https://innari.it/innari/";
    private static final String GOOGLE_PAGE = "/google-login.asp";
    /** A page which is so far can be read. The rest are often pictures and advertisements. */
    private static final int READABLE = 70;
    private static final int WAIT_TIME = 15000;
    /** A song which the site has kept on the device is only written after the page is there */
    private static final int KEPT_TIME = 5000;
    /** How often it is looked whether the page has the song */
    private static final int LOOK_TIME = 500;
    /** How often it is looked whether a login is over */
    private static final int LOGIN_TIME = 2000;
    /** Who leaves a login half done still gets the next song */
    private static final int LOGIN_TRIES = 30;
    /** Whether the singer is logging in and has already written something, also in a frame of the page */
    private static final String IS_LOGIN = "(function find(d) { var e = d.activeElement; if (!e) { return false; }"
            + " if (e.tagName === 'IFRAME') { try { return find(e.contentDocument); } catch (x) { return false; } }"
            + " return !!(e.form && e.form.offsetParent && e.form.querySelector('input[type=password]')"
            + " && Array.prototype.some.call(e.form.querySelectorAll('input:not([type=hidden])'),"
            + " function(i) { return /^(text|email|password)$/.test(i.type) && i.value; })); })(document)";

    private final WebView view;
    private final ProgressBar progress;
    private final Listener listener;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable late = this::fail;
    private final Runnable look = this::onReadable;
    private final Runnable again = this::checkLogin;
    /** The number of the song which is wanted, nothing for the first page of the site, or null before the first one */
    private String wanted;
    private boolean isLoading;
    private boolean hasFailed;
    /** What waits for the end of a login, or null */
    private Runnable afterLogin;
    private int tries;

    @SuppressLint("SetJavaScriptEnabled")
    Innari(WebView view, ProgressBar progress, Listener listener) {
        this.view = view;
        this.progress = progress;
        this.listener = listener;
        view.getSettings().setJavaScriptEnabled(true);
        view.getSettings().setDomStorageEnabled(true);
        view.getSettings().setAllowFileAccess(false);
        view.getSettings().setAllowContentAccess(false);
        view.getSettings().setBuiltInZoomControls(true);
        view.getSettings().setDisplayZoomControls(false);
        view.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView web, int percent) {
                progress.setProgress(percent);
                progress.setVisibility(percent < 100 && isLoading ? View.VISIBLE : View.GONE);
                if (percent >= READABLE) {
                    onReadable();
                }
            }
        });
        view.setWebViewClient(new Client());
    }

    /** Only a number can become a part of an address */
    static String checkId(String text) {
        return text.matches("[1-9][0-9]{0,8}") ? text : "";
    }

    static boolean isOfSite(Uri address) {
        String host = address.getHost();
        return "https".equals(address.getScheme()) && host != null
                && (host.equalsIgnoreCase(HOST) || host.toLowerCase(java.util.Locale.ROOT).endsWith("." + HOST));
    }

    /**
     * Show a song, unless it is there already
     *
     * @param id Its number, or nothing for the first page of the site
     */
    void open(String id) {
        if (id.equals(wanted) && !hasFailed) {
            if (!isLoading) {
                listener.onReady();
            }
            return;
        }
        wanted = id;
        openWanted();
    }

    /** Whether the page belongs to a song which was live, and not to what the singer has looked for */
    boolean hasSong() {
        return wanted == null || !wanted.isEmpty();
    }

    boolean hasFailed() {
        return hasFailed;
    }

    void retry() {
        if (wanted != null) {
            openWanted();
        }
    }

    /**
     * The next song does not take away the password which the singer is writing
     *
     * @param action What is done now, or after the login. It replaces the one which is still waiting.
     */
    void runAfterLogin(Runnable action) {
        boolean isWaiting = afterLogin != null;
        afterLogin = action;
        if (!isWaiting) {
            tries = 0;
            checkLogin();
        }
    }

    private void checkLogin() {
        view.evaluateJavascript(IS_LOGIN, isLogin -> {
            if ("true".equals(isLogin) && tries++ < LOGIN_TRIES) {
                handler.postDelayed(again, LOGIN_TIME);
                return;
            }
            Runnable action = afterLogin;
            afterLogin = null;
            action.run();
        });
    }

    private void openWanted() {
        hasFailed = false;
        isLoading = true;
        view.setVisibility(View.VISIBLE);
        handler.removeCallbacks(late);
        handler.postDelayed(late, WAIT_TIME);
        view.loadUrl(getAddress());
    }

    private String getAddress() {
        return wanted.isEmpty() ? PAGE : PAGE + "?iddoc=" + wanted;
    }

    private void onReadable() {
        handler.removeCallbacks(look);
        // A page which was on its way before, or the one with the error of Android, tells how far it is too
        if (!isLoading || !getAddress().equals(view.getUrl())) {
            return;
        }
        String id = wanted;
        // Without the Internet the site shows its first page instead of a song which it has not kept
        view.evaluateJavascript("document.documentElement.innerHTML.indexOf('iddoc=" + id + "') >= 0", hasSong -> {
            if (!isLoading || !id.equals(wanted)) {
                return;
            }
            if (id.isEmpty() || "true".equals(hasSong)) {
                isLoading = false;
                handler.removeCallbacks(late);
                listener.onReady();
            } else {
                handler.removeCallbacks(look);
                handler.postDelayed(look, LOOK_TIME);
            }
        });
    }

    private void fail() {
        if (!isLoading) {
            return;
        }
        isLoading = false;
        hasFailed = true;
        handler.removeCallbacks(late);
        handler.removeCallbacks(look);
        view.stopLoading();
        progress.setVisibility(View.GONE);
        // Android shows its own page with an error
        view.setVisibility(View.INVISIBLE);
        listener.onFailed();
    }

    /** The login is kept for the next time, if the site wants it */
    void save() {
        CookieManager.getInstance().flush();
    }

    void release() {
        handler.removeCallbacksAndMessages(null);
        view.destroy();
    }

    private final class Client extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView web, WebResourceRequest request) {
            Uri address = request.getUrl();
            if (!request.isForMainFrame()) {
                return false;
            }
            // Google refuses its login in every app which shows a page like this one
            if (address.getPath() != null && address.getPath().endsWith(GOOGLE_PAGE) && isOfSite(address)
                    || "accounts.google.com".equalsIgnoreCase(address.getHost())) {
                listener.onGoogleLogin();
                return true;
            }
            if (isOfSite(address)) {
                return false;
            }
            if (request.hasGesture() && ("https".equals(address.getScheme())
                    || "http".equals(address.getScheme()))) {
                // Other sites are for the browser
                try {
                    web.getContext().startActivity(new Intent(Intent.ACTION_VIEW, address)
                            .addCategory(Intent.CATEGORY_BROWSABLE));
                } catch (ActivityNotFoundException ignored) {
                    // There is no browser
                }
            }
            return true;
        }

        @Override
        public void onReceivedError(WebView web, WebResourceRequest request, WebResourceError error) {
            if (request.isForMainFrame() && getAddress().equals(request.getUrl().toString())) {
                fail();
            }
        }

        @Override
        public void onPageFinished(WebView web, String address) {
            if (isLoading && getAddress().equals(address)) {
                handler.removeCallbacks(late);
                handler.postDelayed(late, KEPT_TIME);
            }
            onReadable();
        }

        @Override
        public boolean onRenderProcessGone(WebView web, RenderProcessGoneDetail detail) {
            listener.onGone();
            return true;
        }
    }
}
