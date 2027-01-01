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
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.PopupMenu;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.List;

/**
 * The words of the song which is live, from the page of OpenLP for the singers, the PDF which the singer has for it, and
 * its page on Innari.it. When the song changes the PDF or the page opens, as the singer prefers, and a song which has
 * neither shows the words.
 */
public class MainActivity extends Activity {
    static final String EXTRA_SHEET = "sheet";
    private static final String PAGE = "/singers";
    private static final String ADDRESS = "address";
    private static final String PENDING = "pending";
    private static final int PICK = 1;
    /** The same as versionCode in build.gradle, and in the page */
    private static final int VERSION = 7;
    /** What opens first when a song has both */
    private static final String IS_INNARI_FIRST = "innari_first";
    /** Nothing else than the words of OpenLP opens by itself */
    private static final String IS_ALWAYS_TEXT = "always_text";
    /** Whether OpenLP offers Innari.it, so that its tab is there also before the next connection */
    private static final String HAS_INNARI = "has_innari";
    private static final String APP_PATH = "/openlp-singers.apk";
    private static final int RETRY_TIME = 5000;
    private static final int WAIT_TIME = 10000;
    /** After this time the user is told that the page is not there yet */
    private static final int SLOW_TIME = 2500;

    /** What is shown below the tabs */
    private enum Mode { TEXT, PDF, INNARI }

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Discovery discovery = new Discovery(this, this::showComputers);
    private final Runnable retry = this::openPage;
    private final Runnable slow = this::onPageSlow;
    private Library library;
    private WebView webView;
    private PdfView pdfView;
    private View pdfPanel;
    private View emptyPanel;
    private View connectPanel;
    private View textTab;
    private View pdfTab;
    private String address;
    private boolean hasFailed;
    private boolean isConnecting;
    /** Whether the page of OpenLP is there */
    private boolean isReady;
    /** The song which is live, or null when it is something else */
    private Song song;
    /** What the page has told, so that only a change changes what is shown */
    private String told = "";
    /** A PDF which the user has opened from the list. It stays until the next song. */
    private Library.Sheet chosen;
    /** The sheet which is shown */
    private Library.Sheet shown;
    private Mode mode = Mode.TEXT;
    private Innari innari;
    private View innariPanel;
    private View innariTab;
    /** The page of the song opens as soon as it can be read, unless the singer chooses something else */
    private boolean isInnariComing;
    /** The song for which the user is choosing a PDF */
    private Song pending;
    private String shownComputers = "";

    @Override
    protected void attachBaseContext(Context base) {
        super.attachBaseContext(Look.apply(base));
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setContentView(R.layout.main);
        library = Library.get(this);
        webView = findViewById(R.id.web);
        pdfView = findViewById(R.id.pdf);
        pdfPanel = findViewById(R.id.pdf_panel);
        emptyPanel = findViewById(R.id.empty_panel);
        connectPanel = findViewById(R.id.connect_panel);
        textTab = findViewById(R.id.tab_text);
        pdfTab = findViewById(R.id.tab_pdf);
        innariTab = findViewById(R.id.tab_innari);
        innariPanel = findViewById(R.id.innari_panel);
        textTab.setOnClickListener(view -> select(Mode.TEXT));
        pdfTab.setOnClickListener(view -> select(Mode.PDF));
        innariTab.setOnClickListener(view -> select(Mode.INNARI));
        innariTab.setVisibility(getPreferences(MODE_PRIVATE).getBoolean(HAS_INNARI, false) ? View.VISIBLE : View.GONE);
        findViewById(R.id.menu).setOnClickListener(this::showMenu);
        findViewById(R.id.add_pdf).setOnClickListener(view -> pickPdf());
        findViewById(R.id.open_library).setOnClickListener(view -> openLibrary());
        findViewById(R.id.connect).setOnClickListener(view -> {
            String written = Address.normalize(((EditText) findViewById(R.id.address)).getText().toString());
            if (written == null || !Address.isLocal(Address.getHost(written))) {
                setMessage(R.string.wrong_address);
            } else {
                connect(written);
            }
        });
        pdfView.setListener(() -> toast(R.string.wrong_file));
        setUpWebView();
        setUpInnari();
        if (state != null) {
            pending = readSong(state.getString(PENDING));
        }
        address = getPreferences(MODE_PRIVATE).getString(ADDRESS, null);
        if (address == null) {
            showConnectPanel(true);
        } else {
            openPage();
        }
        if (state == null && !getIntent().hasExtra(EXTRA_SHEET)) {
            Guide.showFirst(this, getPreferences(MODE_PRIVATE), getIntent());
        }
        handleIntent(getIntent());
        update();
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if (pending != null) {
            try {
                state.putString(PENDING, pending.write().toString());
            } catch (JSONException ignored) {
                // The user chooses again
            }
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handleIntent(intent);
        update();
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (isConnecting) {
            discovery.start();
        }
        // The user could have changed the list
        if (chosen != null) {
            chosen = library.getSheet(chosen.id);
        }
        update();
    }

    @Override
    protected void onStop() {
        discovery.stop();
        innari.save();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        pdfView.release();
        webView.destroy();
        innari.release();
        super.onDestroy();
    }

    private void handleIntent(Intent intent) {
        String id = intent.getStringExtra(EXTRA_SHEET);
        if (id != null) {
            intent.removeExtra(EXTRA_SHEET);
            chosen = library.getSheet(id);
            if (chosen != null) {
                isInnariComing = false;
                mode = Mode.PDF;
            }
            showConnectPanel(false);
        }
    }

    // ---- The song ----

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    private void setUpWebView() {
        webView.setBackgroundColor(Color.TRANSPARENT);
        webView.getSettings().setJavaScriptEnabled(true);
        webView.getSettings().setDomStorageEnabled(true);
        webView.getSettings().setAllowFileAccess(false);
        webView.getSettings().setAllowContentAccess(false);
        webView.addJavascriptInterface(new PageInterface(), "OpenLPSingers");
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                if (address != null && address.equals(request.getUrl().getAuthority())
                        && APP_PATH.equals(request.getUrl().getPath())) {
                    // The browser downloads the newer app
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, request.getUrl()));
                    } catch (ActivityNotFoundException error) {
                        toast(R.string.no_files_app);
                    }
                    return true;
                }
                // Only the page for the singers can be here
                return !(address != null && address.equals(request.getUrl().getAuthority())
                        && PAGE.equals(request.getUrl().getPath()));
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    onPageFailed();
                }
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                // Android also calls it for an empty page, for example when a try has been stopped by the next one
                String wanted = address;
                view.evaluateJavascript("document.getElementById('song') ? location.host : ''", host -> {
                    if (!hasFailed && wanted != null && wanted.equals(address) && host.equals('"' + wanted + '"')) {
                        onPageReady();
                    }
                });
            }

            @Override
            public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                // Android has taken the memory of the page. This activity begins again, and the PDF files are safe.
                recreate();
                return true;
            }
        });
    }

    private void setUpInnari() {
        innari = new Innari(findViewById(R.id.innari_web), findViewById(R.id.innari_progress), new Innari.Listener() {
            @Override
            public void onReady() {
                if (isInnariComing) {
                    isInnariComing = false;
                    mode = Mode.INNARI;
                }
                update();
            }

            @Override
            public void onFailed() {
                // Whatever is shown instead stays
                isInnariComing = false;
                update();
            }

            @Override
            public void onGoogleLogin() {
                new AlertDialog.Builder(MainActivity.this).setMessage(R.string.innari_google)
                        .setPositiveButton(R.string.close, null).show();
            }

            @Override
            public void onGone() {
                recreate();
            }
        });
        findViewById(R.id.innari_note).setOnClickListener(view -> {
            if (innari.hasFailed()) {
                innari.retry();
                update();
            }
        });
    }

    private void onPageReady() {
        isReady = true;
        handler.removeCallbacks(retry);
        handler.removeCallbacks(slow);
        webView.setVisibility(View.VISIBLE);
        webView.evaluateJavascript("window.openlpTexts && openlpTexts.setChoice('look', '"
                + (Look.isLight(this) ? "light" : "dark") + "')", null);
        if (isConnecting) {
            showConnectPanel(false);
        }
        library.loadTitles(address);
        update();
    }

    private final class PageInterface {
        /** The page tells when there is a newer app. The first one did not have this. */
        @JavascriptInterface
        public int getVersion() {
            return VERSION;
        }

        /** The page has a button for it, too */
        @JavascriptInterface
        public void setLight(boolean isLight) {
            handler.post(() -> showLook(isLight));
        }

        /** The page tells it often, also when it is the same song */
        @JavascriptInterface
        public void onSong(String text) {
            handler.post(() -> showSong(text));
        }
    }

    private void showLook(boolean isLight) {
        if (isLight != Look.isLight(this) && !isDestroyed()) {
            Look.setLight(this, isLight);
            recreate();
        }
    }

    private void showSong(String text) {
        if (text == null || text.equals(told) || isDestroyed()) {
            return;
        }
        told = text;
        song = null;
        try {
            JSONObject data = new JSONObject(text);
            if (data.optBoolean("isSong")) {
                song = readSong(text);
            }
            showInnariTab(data.has("innari"));
        } catch (JSONException ignored) {
            // Then it is not a song
        }
        chosen = null;
        if (mode == Mode.INNARI) {
            innari.runAfterLogin(() -> {
                // In the meantime the singer could have chosen something else
                if (mode == Mode.INNARI && !isDestroyed()) {
                    openSong();
                    update();
                }
            });
        } else {
            openSong();
        }
        update();
    }

    /** The tab is only there for who uses the site with OpenLP */
    private void showInnariTab(boolean isVisible) {
        innariTab.setVisibility(isVisible ? View.VISIBLE : View.GONE);
        getPreferences(MODE_PRIVATE).edit().putBoolean(HAS_INNARI, isVisible).apply();
    }

    /** Open what the singer prefers, or the other one if the song does not have it */
    private void openSong() {
        if (getPreferences(MODE_PRIVATE).getBoolean(IS_ALWAYS_TEXT, false)) {
            mode = Mode.TEXT;
            isInnariComing = false;
            showConnectPanel(!isReady);
            return;
        }
        boolean hasPdf = song != null && library.find(song) != null;
        boolean hasInnari = song != null && !song.innariId.isEmpty();
        // The page needs some time and the Internet. Until it can be read there is something else to sing from.
        mode = hasPdf ? Mode.PDF : Mode.TEXT;
        isInnariComing = hasInnari && (!hasPdf || isInnariFirst());
        if (isInnariComing) {
            innari.open(song.innariId);
        }
    }

    private boolean isInnariFirst() {
        return getPreferences(MODE_PRIVATE).getBoolean(IS_INNARI_FIRST, false);
    }

    private void chooseFirst() {
        boolean hasInnari = innariTab.getVisibility() == View.VISIBLE;
        CharSequence[] names = hasInnari ? new CharSequence[] {getString(R.string.always_text),
                getString(R.string.tab_pdf), getString(R.string.tab_innari)}
                : new CharSequence[] {getString(R.string.always_text), getString(R.string.tab_pdf)};
        boolean isAlwaysText = getPreferences(MODE_PRIVATE).getBoolean(IS_ALWAYS_TEXT, false);
        TextView help = new TextView(this);
        int space = Math.round(24 * getResources().getDisplayMetrics().density);
        help.setPadding(space, 0, space, 0);
        help.setTextSize(16);
        help.setText(R.string.open_first_help);
        new AlertDialog.Builder(this).setTitle(R.string.open_first).setView(help)
                .setSingleChoiceItems(names, isAlwaysText ? 0 : hasInnari && isInnariFirst() ? 2 : 1, (dialog, which) -> {
                    SharedPreferences.Editor editor = getPreferences(MODE_PRIVATE).edit();
                    editor.putBoolean(IS_ALWAYS_TEXT, which == 0);
                    if (which > 0 && hasInnari) {
                        editor.putBoolean(IS_INNARI_FIRST, which == 2);
                    }
                    editor.apply();
                    dialog.dismiss();
                    chosen = null;
                    openSong();
                    update();
                }).setNegativeButton(R.string.cancel, null).show();
    }

    private static Song readSong(String text) {
        try {
            Song found = text == null ? null : Song.read(new JSONObject(text));
            return found == null || found.names.isEmpty() ? null : found;
        } catch (JSONException error) {
            return null;
        }
    }

    private void select(Mode wanted) {
        mode = wanted;
        isInnariComing = false;
        if (mode == Mode.INNARI) {
            if (song != null && !song.innariId.isEmpty()) {
                innari.open(song.innariId);
            } else if (innari.hasSong() || innari.hasFailed()) {
                // The last song is over. What the singer has looked for stays.
                innari.open("");
            }
        }
        // Without the page there are no words to show
        showConnectPanel(mode == Mode.TEXT && !isReady);
        if (isConnecting && address != null) {
            setMessage(hasFailed ? R.string.not_reachable : R.string.connecting);
        }
        update();
    }

    /** Show what belongs to the state */
    private void update() {
        shown = chosen != null ? chosen : song != null ? library.find(song) : null;
        boolean isPdf = mode == Mode.PDF && shown != null;
        pdfView.show(isPdf ? library.getFile(shown) : null);
        pdfPanel.setVisibility(isPdf ? View.VISIBLE : View.GONE);
        // It keeps its size, so that the page can be prepared
        innariPanel.setVisibility(mode == Mode.INNARI ? View.VISIBLE : View.INVISIBLE);
        TextView note = findViewById(R.id.innari_note);
        boolean isMissing = song != null && song.innariId.isEmpty();
        note.setVisibility(innari.hasFailed() || isMissing ? View.VISIBLE : View.GONE);
        if (innari.hasFailed()) {
            note.setText(R.string.innari_offline);
        } else if (isMissing) {
            note.setText(getString(R.string.innari_missing, song.getLabel()));
        }
        emptyPanel.setVisibility(mode == Mode.PDF && shown == null ? View.VISIBLE : View.GONE);
        selectTabs();
        if (isPdf) {
            ((TextView) findViewById(R.id.pdf_title)).setText(shown.song.getLabel());
            // Without the focus Android does not pass on the first key of a pedal
            pdfView.requestFocus();
        }
        ((TextView) findViewById(R.id.empty_text)).setText(song == null ? getString(R.string.no_song)
                : getString(R.string.no_pdf, song.getLabel()));
        findViewById(R.id.add_pdf).setVisibility(song == null ? View.GONE : View.VISIBLE);
    }

    private void selectTabs() {
        textTab.setSelected(mode == Mode.TEXT && !isConnecting);
        pdfTab.setSelected(mode == Mode.PDF && !isConnecting);
        innariTab.setSelected(mode == Mode.INNARI && !isConnecting);
    }

    /** A pedal or a keyboard turns the pages */
    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        int key = event.getKeyCode();
        if (pdfPanel.getVisibility() == View.VISIBLE && !isConnecting
                && (key == KeyEvent.KEYCODE_PAGE_DOWN || key == KeyEvent.KEYCODE_PAGE_UP)) {
            if (event.getAction() == KeyEvent.ACTION_DOWN) {
                pdfView.turn(key == KeyEvent.KEYCODE_PAGE_DOWN);
            }
            return true;
        }
        return super.dispatchKeyEvent(event);
    }

    // ---- The PDF files ----

    private void showMenu(View anchor) {
        PopupMenu menu = new PopupMenu(this, anchor);
        menu.getMenu().add(0, 1, 0, R.string.library);
        if (song != null) {
            menu.getMenu().add(0, 2, 1, library.has(song, null) ? R.string.change_pdf : R.string.add_pdf);
        }
        menu.getMenu().add(0, 5, 2, R.string.open_first);
        menu.getMenu().add(0, 6, 2, Look.isLight(this) ? R.string.dark_mode : R.string.light_mode);
        menu.getMenu().add(0, 3, 3, R.string.connect_title);
        menu.getMenu().add(0, 4, 4, R.string.guide);
        menu.setOnMenuItemClickListener(item -> {
            if (item.getItemId() == 1) {
                openLibrary();
            } else if (item.getItemId() == 2) {
                pickPdf();
            } else if (item.getItemId() == 4) {
                Guide.show(this, getPreferences(MODE_PRIVATE));
            } else if (item.getItemId() == 5) {
                chooseFirst();
            } else if (item.getItemId() == 6) {
                showLook(!Look.isLight(this));
            } else {
                showConnectPanel(true);
            }
            return true;
        });
        menu.show();
    }

    private void openLibrary() {
        startActivity(new Intent(this, LibraryActivity.class));
    }

    private void pickPdf() {
        pending = song;
        if (pending == null) {
            return;
        }
        try {
            startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("application/pdf"), PICK);
        } catch (ActivityNotFoundException error) {
            toast(R.string.no_files_app);
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        Song wanted = pending;
        pending = null;
        if (request != PICK || result != RESULT_OK || data == null || data.getData() == null || wanted == null) {
            return;
        }
        library.add(data.getData(), wanted, (sheet, error) -> {
            if (isDestroyed()) {
                return;
            }
            if (error != null) {
                toast(error instanceof Library.WrongFileException ? R.string.wrong_file : R.string.not_saved);
                return;
            }
            // The song could have changed in the meantime
            if (song != null && library.find(song) == sheet) {
                chosen = null;
                isInnariComing = false;
                mode = Mode.PDF;
            }
            update();
        });
    }

    private void toast(int text) {
        Toast.makeText(this, text, Toast.LENGTH_LONG).show();
    }

    // ---- The computer ----

    private void openPage() {
        handler.removeCallbacks(retry);
        if (address != null) {
            hasFailed = false;
            isReady = false;
            // Without any answer the next try begins, too
            handler.postDelayed(retry, WAIT_TIME);
            handler.removeCallbacks(slow);
            handler.postDelayed(slow, SLOW_TIME);
            webView.loadUrl("http://" + address + PAGE);
        }
    }

    private void onPageSlow() {
        if (mode == Mode.TEXT && !isConnecting) {
            showConnectPanel(true);
            setMessage(R.string.connecting);
        }
    }

    private void onPageFailed() {
        hasFailed = true;
        handler.removeCallbacks(slow);
        // Android shows its own page with an error
        webView.setVisibility(View.INVISIBLE);
        if (mode == Mode.TEXT && !isConnecting) {
            showConnectPanel(true);
        }
        setMessage(R.string.not_reachable);
        handler.removeCallbacks(retry);
        handler.postDelayed(retry, RETRY_TIME);
    }

    private void connect(String newAddress) {
        address = newAddress;
        SharedPreferences.Editor editor = getPreferences(MODE_PRIVATE).edit();
        editor.putString(ADDRESS, address).apply();
        told = "";
        song = null;
        chosen = null;
        isInnariComing = false;
        mode = Mode.TEXT;
        setMessage(R.string.connecting);
        openPage();
    }

    private void showConnectPanel(boolean isVisible) {
        isConnecting = isVisible;
        connectPanel.setVisibility(isVisible ? View.VISIBLE : View.GONE);
        if (isVisible) {
            setMessage(R.string.empty);
            discovery.start();
        } else {
            discovery.stop();
        }
        selectTabs();
    }

    private void setMessage(int text) {
        ((TextView) findViewById(R.id.message)).setText(text);
    }

    private void showComputers(List<Discovery.Computer> computers) {
        StringBuilder all = new StringBuilder(String.valueOf(address));
        for (Discovery.Computer computer : computers) {
            all.append('\n').append(computer.name).append(computer.program).append(computer.address);
        }
        ((TextView) findViewById(R.id.search_state)).setText(computers.isEmpty() ? R.string.search_empty
                : R.string.search_found);
        if (all.toString().equals(shownComputers)) {
            return;
        }
        shownComputers = all.toString();
        LinearLayout list = findViewById(R.id.computers);
        list.removeAllViews();
        for (Discovery.Computer computer : computers) {
            View line = View.inflate(this, R.layout.computer, null);
            ((TextView) line.findViewById(R.id.computer_name)).setText(computer.name);
            String details = computer.program + " · " + computer.address;
            ((TextView) line.findViewById(R.id.computer_details)).setText(details);
            line.setOnClickListener(view -> connect(computer.address));
            LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT);
            layout.bottomMargin = Math.round(8 * getResources().getDisplayMetrics().density);
            list.addView(line, layout);
        }
    }

    @SuppressLint("GestureBackNavigation")
    @Override
    public void onBackPressed() {
        if (isConnecting && isReady) {
            showConnectPanel(false);
        } else if (mode != Mode.TEXT) {
            select(Mode.TEXT);
        } else if (address != null) {
            // It could be a mistake while singing
            new AlertDialog.Builder(this).setMessage(R.string.leave).setPositiveButton(R.string.close,
                    (dialog, button) -> finish()).setNegativeButton(R.string.cancel, null).show();
        } else {
            super.onBackPressed();
        }
    }
}
