/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.media.projection.MediaProjectionConfig;
import android.media.projection.MediaProjectionManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.provider.Settings;
import android.util.Log;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioGroup;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** Shows the pages of OpenLP for the presenter and for the remote, and sends the screen when the page asks for it */
public final class MainActivity extends Activity implements ShareService.Observer {
    /** The same number as versionCode in build.gradle and APP_VERSION in app-update.js */
    private static final int VERSION = 19;
    private static final int REQUEST_SCREEN = 1;
    private static final int REQUEST_FILES = 2;
    private static final int REQUEST_NOTIFICATIONS = 3;
    private static final int REQUEST_SOUND = 4;
    private static final int REQUEST_BATTERY = 5;
    private static final String PREFERENCE_SOUND = "sound";
    private static final String PREFERENCE_KIND = "kind";
    private static final String PREFERENCE_ADDRESS = "address";
    private static final String PREFERENCE_REMOTE = "remote";
    /** The button in the quick settings. Nothing is sent before the user has confirmed it. */
    static final String ACTION_SHARE_SCREEN = "org.openlp.presenter.SHARE_SCREEN";
    /** Where the page gets the file which another app has shared. It never goes to the network. */
    private static final String FILE_PATH = "/openlp-app-file";

    private SharedPreferences preferences;
    private View connectPanel;
    private View shareBar;
    private EditText addressText;
    private LinearLayout computersList;
    private TextView searchText;
    /** Looks for the computers while the user can choose one */
    private final Discovery discovery = new Discovery(this, this::showComputers);
    private String shownComputers = "";
    private boolean isStarted;
    private TextView messageText;
    private TextView stateText;
    private View pages;
    private View tabs;
    private WebView presentView;
    /** The page from which the user came, and where the history of the other one was then */
    private WebView pageBefore;
    private int stepsBefore;
    private WebView remoteView;
    /** The one of the two which is visible */
    private WebView webView;
    private boolean isRemoteLoaded;
    /** The pages have the switch between them. Only an older OpenLP needs the bar at the bottom. */
    private boolean hasSwitch = true;
    /** "host:port" of the page which is open, or null */
    private String address;
    private String pendingShare;
    private Sender.Kind pendingKind = Sender.Kind.VIDEO;
    private Sender.Sound pendingSound = Sender.Sound.NONE;
    private Button muteButton;
    private Button pauseButton;
    private ValueCallback<Uri[]> pendingFiles;
    /** Where the camera puts a photo for the page, until it is known whether there is one */
    private Uri cameraPhoto;
    /** What another app has shared, until the page takes it. It is read in another thread. */
    private volatile Uri sharedFile;
    /** The page has to share the screen as soon as it can */
    private boolean isShareWanted;
    /** Nobody is asked twice for the battery while the app is open */
    private boolean isBatteryAsked;
    /** The user was in another app, and goes back there */
    private boolean isFromTile;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setContentView(R.layout.main);
        preferences = getPreferences(MODE_PRIVATE);
        connectPanel = findViewById(R.id.connect_panel);
        shareBar = findViewById(R.id.share_bar);
        addressText = findViewById(R.id.address);
        messageText = findViewById(R.id.message);
        computersList = findViewById(R.id.computers);
        searchText = findViewById(R.id.search_state);
        stateText = findViewById(R.id.state);
        Button connectButton = findViewById(R.id.connect);
        connectButton.setOnClickListener(view -> connect());
        findViewById(R.id.stop).setOnClickListener(view -> ShareService.stop(this));
        pauseButton = findViewById(R.id.pause);
        pauseButton.setOnClickListener(view -> ShareService.togglePaused(this));
        muteButton = findViewById(R.id.mute);
        muteButton.setOnClickListener(view -> ShareService.toggleMuted(this));
        addressText.setOnEditorActionListener((view, action, event) -> {
            if (action == EditorInfo.IME_ACTION_GO) {
                connect();
                return true;
            }
            return false;
        });
        pages = findViewById(R.id.pages);
        tabs = findViewById(R.id.tabs);
        presentView = findViewById(R.id.web_present);
        remoteView = findViewById(R.id.web_remote);
        setUpWebView(presentView);
        setUpWebView(remoteView);
        webView = preferences.getBoolean(PREFERENCE_REMOTE, false) ? remoteView : presentView;
        findViewById(R.id.tab_present).setOnClickListener(view -> select(presentView));
        findViewById(R.id.tab_remote).setOnClickListener(view -> select(remoteView));
        findViewById(R.id.tab_computer).setOnClickListener(view -> showConnectPanel(R.string.empty));
        String saved = preferences.getString(PREFERENCE_ADDRESS, null);
        if (saved != null) {
            addressText.setText(saved);
            openPage(saved, null);
        }
        findViewById(R.id.guide).setOnClickListener(view -> Guide.show(this, preferences));
        if (state == null) {
            handleIntent(getIntent());
            Guide.showFirst(this, preferences, getIntent());
        }
    }

    @Override
    protected void onStart() {
        super.onStart();
        ShareService.setObserver(this);
        isStarted = true;
        updateSearch();
    }

    @Override
    protected void onStop() {
        ShareService.setObserver(null);
        isStarted = false;
        updateSearch();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        presentView.destroy();
        remoteView.destroy();
        super.onDestroy();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handleIntent(intent);
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void setUpWebView(WebView webView) {
        // Until there is a page, the words below it tell that it is loading
        webView.setBackgroundColor(Color.TRANSPARENT);
        webView.getSettings().setJavaScriptEnabled(true);
        webView.getSettings().setDomStorageEnabled(true);
        webView.getSettings().setAllowFileAccess(false);
        webView.getSettings().setAllowContentAccess(false);
        // Only OpenLP is opened here. It shows this name when the user gives one to the new device.
        webView.getSettings().setUserAgentString(webView.getSettings().getUserAgentString() + " OpenLPDevice/"
                + Uri.encode(getDeviceName()));
        webView.addJavascriptInterface(new PageInterface(), "OpenLPApp");
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                // Only OpenLP can be here, as its page can start to share the screen
                String path = request.getUrl().getPath();
                // The browser downloads the apps
                if (address != null && address.equals(request.getUrl().getAuthority())
                        && !(path != null && path.endsWith(".apk"))) {
                    WebView other = getPageView(path);
                    if (other != null && other != view) {
                        // It is already open in the other tab
                        select(other);
                        return true;
                    }
                    return false;
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, request.getUrl()));
                } catch (ActivityNotFoundException ignored) {
                    // Nothing can open it
                }
                return true;
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return FILE_PATH.equals(request.getUrl().getPath()) ? openSharedFile() : null;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                if (view == presentView) {
                    tellPage();
                }
                if (address != null && getPageView(Uri.parse(url).getPath()) == view) {
                    view.evaluateJavascript("Boolean(window.openlpApp && window.openlpApp.hasSwitch)", result -> {
                        hasSwitch = "true".equals(result);
                        showPages(connectPanel.getVisibility() != View.VISIBLE);
                    });
                }
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    showConnectPanel(R.string.not_reachable);
                }
            }
        });
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams parameters) {
                if (pendingFiles != null) {
                    pendingFiles.onReceiveValue(null);
                }
                pendingFiles = callback;
                if (isForImages(parameters.getAcceptTypes())) {
                    return choosePhotos(parameters.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                }
                Intent intent = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("*/*")
                        .putExtra(Intent.EXTRA_ALLOW_MULTIPLE,
                                parameters.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE)
                        .putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"application/pdf", "image/*",
                                "application/vnd.ms-powerpoint",
                                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                                "application/vnd.openxmlformats-officedocument.presentationml.slideshow",
                                "application/vnd.ms-powerpoint.presentation.macroEnabled.12",
                                "application/vnd.oasis.opendocument.presentation"});
                try {
                    startActivityForResult(intent, REQUEST_FILES);
                } catch (ActivityNotFoundException error) {
                    pendingFiles = null;
                    return false;
                }
                return true;
            }
        });
    }

    /** The name which the user has given to the device, or else its model */
    private String getDeviceName() {
        String name = null;
        try {
            name = Settings.Global.getString(getContentResolver(), "device_name");
        } catch (SecurityException error) {
            Log.w("OpenLP", "Android does not tell the name of the device", error);
        }
        return name == null || name.trim().isEmpty() ? Build.MANUFACTURER + " " + Build.MODEL : name.trim();
    }

    private void updateSearch() {
        if (isStarted && connectPanel.getVisibility() == View.VISIBLE) {
            discovery.start();
        } else {
            discovery.stop();
        }
    }

    /** Every OpenLP which is open in the network, each with a button */
    private void showComputers(List<Discovery.Computer> computers) {
        StringBuilder all = new StringBuilder().append(address);
        for (Discovery.Computer computer : computers) {
            all.append('\n').append(computer.name).append(computer.program).append(computer.address);
        }
        searchText.setText(computers.isEmpty() ? R.string.search_empty : R.string.search_found);
        // The buttons are not made again under the finger of the user
        if (all.toString().equals(shownComputers)) {
            return;
        }
        shownComputers = all.toString();
        computersList.removeAllViews();
        for (Discovery.Computer computer : computers) {
            View line = View.inflate(this, R.layout.computer, null);
            ((TextView) line.findViewById(R.id.computer_name)).setText(computer.name);
            String details = computer.program + " · " + computer.address;
            ((TextView) line.findViewById(R.id.computer_details)).setText(computer.address.equals(address)
                    ? details + " · " + getString(R.string.computer_current) : details);
            line.setOnClickListener(view -> chooseComputer(computer.address));
            LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT);
            size.bottomMargin = Math.round(8 * getResources().getDisplayMetrics().density);
            computersList.addView(line, size);
        }
    }

    private void chooseComputer(String value) {
        addressText.setText(value);
        if (value.equals(address)) {
            select(webView);
        } else {
            openPage(value, null);
        }
    }

    private void connect() {
        if (addressText.getText().toString().trim().isEmpty()) {
            messageText.setText(R.string.choose_computer);
            return;
        }
        String value = Address.normalize(addressText.getText().toString());
        if (value == null || !Address.isLocal(Address.getHost(value))) {
            messageText.setText(R.string.wrong_address);
            return;
        }
        // The whole link can be pasted, with the code inside
        openPage(value, Address.getPair(addressText.getText().toString()));
    }

    /**
     * Open the page of OpenLP
     *
     * @param value "host:port"
     * @param pair A code which lets the page in once, so that nobody has to log in again here, or null
     */
    private void openPage(String value, String pair) {
        address = value;
        preferences.edit().putString(PREFERENCE_ADDRESS, value).apply();
        messageText.setText("");
        presentView.loadUrl("http://" + value + "/presenter" + (pair == null ? "" : "#pair=" + pair));
        isRemoteLoaded = false;
        pageBefore = null;
        select(pair == null ? webView : presentView);
    }

    private static boolean isForImages(String[] types) {
        for (String type : types) {
            if (!type.startsWith("image/")) {
                return false;
            }
        }
        return types.length > 0;
    }

    /** Let the user choose photos, or take one. The camera is another app, so this one needs no permission for it. */
    private boolean choosePhotos(boolean areSeveral) {
        Intent files = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("image/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, areSeveral);
        Intent chooser = Intent.createChooser(files, null);
        cameraPhoto = null;
        // Older versions would need the permission to write files
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            ContentValues values = new ContentValues();
            values.put(MediaStore.Images.Media.DISPLAY_NAME, "OpenLP-" + System.currentTimeMillis() + ".jpg");
            values.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
            try {
                cameraPhoto = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
            } catch (RuntimeException error) {
                Log.w("OpenLP", "There is no place for a photo", error);
            }
            if (cameraPhoto != null) {
                chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{
                        new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, cameraPhoto)});
            }
        }
        try {
            startActivityForResult(chooser, REQUEST_FILES);
        } catch (ActivityNotFoundException error) {
            pendingFiles = null;
            return false;
        }
        return true;
    }

    /** Get what the user has chosen, or the photo of the camera */
    private Uri[] getChosen(int result, Intent data) {
        Uri photo = cameraPhoto;
        cameraPhoto = null;
        Uri[] files = getFiles(result, data);
        if (photo == null) {
            return files;
        }
        if (result == RESULT_OK && (files == null || files.length == 0) && hasContent(photo)) {
            return new Uri[]{photo};
        }
        if (files != null && Arrays.asList(files).contains(photo)) {
            // Some cameras also tell where the photo is
            return files;
        }
        // The camera was not used, so its empty place is not needed
        getContentResolver().delete(photo, null, null);
        return files;
    }

    private boolean hasContent(Uri file) {
        try (InputStream stream = getContentResolver().openInputStream(file)) {
            return stream != null && stream.read() >= 0;
        } catch (IOException | SecurityException error) {
            return false;
        }
    }

    private void showPages(boolean isVisible) {
        connectPanel.setVisibility(isVisible ? View.GONE : View.VISIBLE);
        pages.setVisibility(isVisible ? View.VISIBLE : View.GONE);
        tabs.setVisibility(isVisible && !hasSwitch ? View.VISIBLE : View.GONE);
        updateSearch();
    }

    /** Go to one of the two pages. The other one stays as it is. */
    private void select(WebView view) {
        if (address == null) {
            return;
        }
        if (webView != view && pages.getVisibility() == View.VISIBLE) {
            // The button for going back leads to the page from which the user came
            pageBefore = webView;
            stepsBefore = view.copyBackForwardList().getCurrentIndex();
        }
        webView = view;
        boolean isRemote = view == remoteView;
        preferences.edit().putBoolean(PREFERENCE_REMOTE, isRemote).apply();
        if (isRemote && !isRemoteLoaded) {
            isRemoteLoaded = true;
            remoteView.loadUrl("http://" + address + "/");
        }
        showPages(true);
        presentView.setVisibility(isRemote ? View.GONE : View.VISIBLE);
        remoteView.setVisibility(isRemote ? View.VISIBLE : View.GONE);
        findViewById(R.id.tab_present).setSelected(!isRemote);
        findViewById(R.id.tab_remote).setSelected(isRemote);
        view.requestFocus();
        // The user could have logged in on the other page in the meantime
        view.evaluateJavascript("window.openlpApp && window.openlpApp.shown && window.openlpApp.shown()", null);
    }

    /** Which one shows this page of OpenLP, or null if any of them can */
    private WebView getPageView(String path) {
        if (path == null || path.isEmpty() || path.equals("/")) {
            return remoteView;
        }
        return path.equals("/presenter") ? presentView : null;
    }

    /** @param message Why it is shown. The pages stay open when the user only wants to look. */
    private void showConnectPanel(int message) {
        if (message != R.string.empty) {
            address = null;
        }
        showPages(false);
        messageText.setText(message);
    }

    private void handleIntent(Intent intent) {
        if (intent == null) {
            return;
        }
        isFromTile = false;
        if (Intent.ACTION_SEND.equals(intent.getAction())) {
            handleFile(intent);
        } else if (ACTION_SHARE_SCREEN.equals(intent.getAction())) {
            isShareWanted = isFromTile = true;
            waitForPage();
        } else {
            handleLink(intent);
        }
    }

    /** Another app shares a file, for example PowerPoint */
    @SuppressWarnings("deprecation")
    private void handleFile(Intent intent) {
        Uri file = intent.getParcelableExtra(Intent.EXTRA_STREAM);
        // With another kind of address an app could make this one send its own files
        if (file == null || !ContentResolver.SCHEME_CONTENT.equals(file.getScheme())) {
            Toast.makeText(this, R.string.wrong_file, Toast.LENGTH_LONG).show();
            return;
        }
        sharedFile = file;
        waitForPage();
    }

    private void waitForPage() {
        if (address == null) {
            messageText.setText(R.string.connect_first);
        } else {
            select(presentView);
            tellPage();
        }
    }

    /** Tell the page what the user wants. It does it as soon as the user is logged in. */
    private void tellPage() {
        if (address == null || !isShareWanted && sharedFile == null) {
            return;
        }
        String script = sharedFile != null
                ? "window.openlpApp ? window.openlpApp.takeFile('" + FILE_PATH + "', "
                + JSONObject.quote(getFileName(sharedFile)) + ") : false"
                : "window.openlpApp ? window.openlpApp.shareScreen() : false";
        presentView.evaluateJavascript(script, result -> {
            // While the page is loading there is nobody to tell, and it is told again when it is ready
            if ("true".equals(result)) {
                isShareWanted = false;
            }
        });
    }

    private String getFileName(Uri file) {
        try (Cursor cursor = getContentResolver().query(file, new String[]{OpenableColumns.DISPLAY_NAME}, null, null,
                null)) {
            if (cursor != null && cursor.moveToFirst() && cursor.getString(0) != null) {
                return cursor.getString(0);
            }
        } catch (RuntimeException error) {
            Log.w("OpenLP", "The other app does not tell the name", error);
        }
        return file.getLastPathSegment() == null ? "file" : file.getLastPathSegment();
    }

    /** Give the shared file to the page, once. This is called in another thread. */
    private WebResourceResponse openSharedFile() {
        Uri file = sharedFile;
        sharedFile = null;
        try {
            InputStream stream = file == null ? null : getContentResolver().openInputStream(file);
            if (stream != null) {
                return new WebResourceResponse("application/octet-stream", null, stream);
            }
        } catch (IOException | RuntimeException error) {
            Log.w("OpenLP", "Unable to read the shared file", error);
        }
        return new WebResourceResponse("text/plain", "utf-8", file == null ? 410 : 404, "Not Found", Collections.emptyMap(),
                new ByteArrayInputStream(new byte[0]));
    }

    /** The button of the page in a browser. Any page could have such a link, so the user has to confirm it. */
    private void handleLink(Intent intent) {
        Uri link = intent == null ? null : intent.getData();
        if (link == null) {
            return;
        }
        if (!"share".equals(link.getHost()) || !"openlp".equals(link.getScheme())) {
            openLink(link);
            return;
        }
        ShareTarget target = ShareTarget.parse(link.getEncodedQuery());
        if (target == null) {
            messageText.setText(R.string.wrong_link);
            return;
        }
        askForSound(target, isOnlySound(link.getEncodedQuery()), () -> {
            if (target.page != null && (target.pair != null || !target.page.equals(address))) {
                addressText.setText(target.page);
                openPage(target.page, target.pair);
            }
            askForScreen(link.getEncodedQuery());
        });
    }

    /** The link which was copied in OpenLP, or the same one from the page in the browser: openlp://open?page=...&pair=... */
    private void openLink(Uri link) {
        boolean isOwn = "openlp".equals(link.getScheme());
        String page = isOwn ? link.getQueryParameter("page") : link.getEncodedAuthority();
        String value = Address.normalize(page);
        if (value == null || !Address.isLocal(Address.getHost(value))) {
            messageText.setText(R.string.wrong_address);
            showConnectPanel(R.string.wrong_address);
            return;
        }
        String pair = Address.getPair("#pair=" + (isOwn ? link.getQueryParameter("pair")
                : String.valueOf(link.getEncodedFragment()).replaceFirst("^pair=", "")));
        addressText.setText(value);
        // The browser goes on in the app with the page which it shows
        WebView wanted = isOwn && "remote".equals(link.getQueryParameter("view")) ? remoteView : presentView;
        if (pair != null || !value.equals(address)) {
            webView = wanted;
            openPage(value, pair);
        } else {
            select(wanted);
        }
    }

    /** The page has a button of its own for the sound */
    private static boolean isOnlySound(String query) {
        return "audio".equals(Uri.parse("openlp://share?" + query).getQueryParameter("kind"));
    }

    /**
     * Let the user choose what to send, with which sound, and confirm
     *
     * @param isOnlySound The user has already said that only the sound is wanted
     */
    private void askForSound(ShareTarget target, boolean isOnlySound, Runnable accepted) {
        View view = View.inflate(this, R.layout.share, null);
        ((TextView) view.findViewById(R.id.share_text)).setText(
                getString(isOnlySound ? R.string.confirm_audio_text : R.string.confirm_text, target.host));
        view.findViewById(R.id.kind_group).setVisibility(isOnlySound ? View.GONE : View.VISIBLE);
        view.findViewById(R.id.kind_help).setVisibility(isOnlySound ? View.GONE : View.VISIBLE);
        RadioGroup group = view.findViewById(R.id.sound_group);
        TextView help = view.findViewById(R.id.sound_help);
        // Older devices can only send the microphone
        boolean hasDeviceSound = Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q;
        view.findViewById(R.id.sound_device).setVisibility(hasDeviceSound ? View.VISIBLE : View.GONE);
        RadioGroup kinds = view.findViewById(R.id.kind_group);
        Runnable showHelp = () -> {
            int id = group.getCheckedRadioButtonId();
            help.setText(id != R.id.sound_device ? id == R.id.sound_microphone ? R.string.sound_microphone_help
                    : R.string.empty : kinds.getCheckedRadioButtonId() == R.id.kind_audio
                    ? R.string.sound_device_only_help : R.string.sound_device_help);
        };
        group.setOnCheckedChangeListener((unused, id) -> showHelp.run());
        TextView kindHelp = view.findViewById(R.id.kind_help);
        kinds.setOnCheckedChangeListener((unused, id) -> {
            boolean isAudio = id == R.id.kind_audio;
            kindHelp.setText(isAudio ? R.string.kind_audio_help : id == R.id.kind_video ? R.string.kind_video_help
                    : R.string.kind_slides_help);
            view.findViewById(R.id.sound_none).setVisibility(isAudio ? View.GONE : View.VISIBLE);
            if (isAudio && group.getCheckedRadioButtonId() == R.id.sound_none) {
                group.check(hasDeviceSound ? R.id.sound_device : R.id.sound_microphone);
            }
            showHelp.run();
        });
        String saved = preferences.getString(PREFERENCE_SOUND, "");
        group.check(saved.equals(Sender.Sound.DEVICE.name()) && hasDeviceSound ? R.id.sound_device
                : saved.equals(Sender.Sound.MICROPHONE.name()) ? R.id.sound_microphone : R.id.sound_none);
        String savedKind = preferences.getString(PREFERENCE_KIND, "");
        kinds.check(isOnlySound || savedKind.equals(Sender.Kind.AUDIO.name()) ? R.id.kind_audio
                : savedKind.equals(Sender.Kind.SLIDES.name()) ? R.id.kind_slides : R.id.kind_video);
        new AlertDialog.Builder(this)
                .setTitle(isOnlySound ? R.string.confirm_audio_title : R.string.confirm_title)
                .setView(view)
                .setNegativeButton(android.R.string.cancel, (dialog, which) -> isFromTile = false)
                .setOnCancelListener(dialog -> isFromTile = false)
                .setPositiveButton(R.string.share, (dialog, which) -> {
                    int id = group.getCheckedRadioButtonId();
                    pendingSound = id == R.id.sound_device ? Sender.Sound.DEVICE
                            : id == R.id.sound_microphone ? Sender.Sound.MICROPHONE : Sender.Sound.NONE;
                    int kind = kinds.getCheckedRadioButtonId();
                    pendingKind = kind == R.id.kind_audio ? Sender.Kind.AUDIO
                            : kind == R.id.kind_slides ? Sender.Kind.SLIDES : Sender.Kind.VIDEO;
                    preferences.edit().putString(PREFERENCE_SOUND, pendingSound.name()).apply();
                    if (!isOnlySound) {
                        preferences.edit().putString(PREFERENCE_KIND, pendingKind.name()).apply();
                    }
                    accepted.run();
                })
                .show();
    }

    private void askForScreen(String query) {
        pendingShare = query;
        askForBattery();
    }

    /** To save the battery Android can stop an app which the user does not see, and the sound with it */
    private void askForBattery() {
        if (isBatteryAsked || getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(getPackageName())) {
            askForNotifications();
            return;
        }
        isBatteryAsked = true;
        new AlertDialog.Builder(this)
                .setTitle(R.string.battery_title)
                .setMessage(R.string.battery_text)
                .setCancelable(false)
                .setNegativeButton(R.string.battery_later, (dialog, which) -> askForNotifications())
                .setPositiveButton(R.string.battery_allow, (dialog, which) -> {
                    try {
                        startActivityForResult(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                                Uri.fromParts("package", getPackageName(), null)), REQUEST_BATTERY);
                    } catch (ActivityNotFoundException error) {
                        askForNotifications();
                    }
                })
                .show();
    }

    private void askForNotifications() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            // The notification has the button to stop. It works without it too.
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQUEST_NOTIFICATIONS);
            return;
        }
        askForSoundPermission();
    }

    private void askForSoundPermission() {
        if (pendingSound != Sender.Sound.NONE
                && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQUEST_SOUND);
            return;
        }
        openScreenQuestion();
    }

    @Override
    public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (pendingShare == null) {
            return;
        }
        if (request == REQUEST_NOTIFICATIONS) {
            askForSoundPermission();
        } else if (request == REQUEST_SOUND) {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                pendingSound = Sender.Sound.NONE;
                boolean isAudio = pendingKind == Sender.Kind.AUDIO;
                Toast.makeText(this, isAudio ? R.string.audio_refused : R.string.sound_refused, Toast.LENGTH_LONG)
                        .show();
                if (isAudio) {
                    // Nothing would be left
                    pendingShare = null;
                    isFromTile = false;
                    return;
                }
            }
            openScreenQuestion();
        }
    }

    private void openScreenQuestion() {
        if (pendingKind == Sender.Kind.AUDIO && pendingSound == Sender.Sound.MICROPHONE) {
            startShare(null);
            return;
        }
        MediaProjectionManager manager = getSystemService(MediaProjectionManager.class);
        // Android gives the sound of the device only together with the screen. There is nothing to choose for the sound
        // alone, so it only has to be allowed.
        startActivityForResult(pendingKind == Sender.Kind.AUDIO
                && Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE
                ? manager.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
                : manager.createScreenCaptureIntent(), REQUEST_SCREEN);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == REQUEST_BATTERY) {
            // It goes on in any case
            if (pendingShare != null) {
                askForNotifications();
            }
        } else if (request == REQUEST_SCREEN) {
            if (result == RESULT_OK && data != null && pendingShare != null) {
                startShare(data);
            }
            pendingShare = null;
            isFromTile = false;
        } else if (request == REQUEST_FILES && pendingFiles != null) {
            pendingFiles.onReceiveValue(getChosen(result, data));
            pendingFiles = null;
        }
    }

    /** @param permission What Android gave, or null when it was not needed */
    private void startShare(Intent permission) {
        ShareService.start(this, pendingShare, pendingKind, pendingSound, permission);
        if (isFromTile) {
            // Back to the app which the user wants to show
            moveTaskToBack(true);
        }
        pendingShare = null;
        isFromTile = false;
    }

    private static Uri[] getFiles(int result, Intent data) {
        if (result != RESULT_OK || data == null) {
            return null;
        }
        if (data.getClipData() != null) {
            Uri[] files = new Uri[data.getClipData().getItemCount()];
            for (int index = 0; index < files.length; index++) {
                files[index] = data.getClipData().getItemAt(index).getUri();
            }
            return files;
        }
        return data.getData() == null ? null : new Uri[]{data.getData()};
    }

    @Override
    public void onStateChanged(Sender.State state) {
        int text;
        switch (state) {
            case CONNECTING:
                text = R.string.state_connecting;
                break;
            case CONNECTED:
                text = ShareService.getKind() == Sender.Kind.AUDIO ? R.string.state_audio
                        : ShareService.isPaused() ? R.string.state_paused : R.string.state_connected;
                break;
            case LOST:
                text = R.string.state_lost;
                break;
            case REFUSED:
                text = ShareService.getKind() == Sender.Kind.AUDIO ? R.string.state_refused_audio
                        : R.string.state_refused;
                break;
            case REPLACED:
                text = R.string.state_replaced;
                break;
            case FAILED:
                text = R.string.state_failed;
                break;
            default:
                text = 0;
        }
        shareBar.setVisibility(text == 0 ? View.GONE : View.VISIBLE);
        findViewById(R.id.stop).setVisibility(ShareService.isRunning() ? View.VISIBLE : View.GONE);
        pauseButton.setVisibility(ShareService.canPause() ? View.VISIBLE : View.GONE);
        pauseButton.setText(ShareService.isPaused() ? R.string.resume : R.string.pause);
        muteButton.setVisibility(ShareService.hasSound() ? View.VISIBLE : View.GONE);
        muteButton.setText(ShareService.isMuted() ? R.string.sound_on : R.string.sound_off);
        if (state == Sender.State.REPLACED) {
            stateText.setText(getString(text, ShareService.getReplacedBy()));
        } else if (text != 0) {
            stateText.setText(text);
        }
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (connectPanel.getVisibility() == View.VISIBLE) {
            if (address != null) {
                select(webView);
            } else {
                super.onBackPressed();
            }
        } else if (pageBefore != null && webView.copyBackForwardList().getCurrentIndex() <= Math.max(0, stepsBefore)) {
            WebView before = pageBefore;
            select(before);
            pageBefore = null;
        } else if (webView.canGoBack()) {
            webView.goBack();
        } else {
            // The pages stay as they are. Another computer can be chosen with the button.
            moveTaskToBack(true);
        }
    }

    /** What the page of OpenLP can do. It is only given to the page of the address which the user chose. */
    private final class PageInterface {
        @JavascriptInterface
        public void share(String query) {
            runOnUiThread(() -> {
                ShareTarget target = ShareTarget.parse(query);
                if (target != null && address != null && Address.getHost(address).equals(target.host)) {
                    askForSound(target, isOnlySound(query), () -> askForScreen(query));
                }
            });
        }

        /** Another computer with OpenLP. The pages of this one stay open until the user has chosen. */
        @JavascriptInterface
        public void chooseComputer() {
            runOnUiThread(() -> showConnectPanel(R.string.empty));
        }

        /** Explain the app again */
        @JavascriptInterface
        public void showGuide() {
            runOnUiThread(() -> Guide.show(MainActivity.this, preferences));
        }

        /** The page tells when there is a newer app. The first one did not have this. */
        @JavascriptInterface
        public int getVersion() {
            return VERSION;
        }
    }
}
