/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;

/** Keeps on sending the screen while other apps are open. Android wants a notification for it, which can stop it too. */
public final class ShareService extends Service {
    private static final String ACTION_STOP = "org.openlp.presenter.STOP";
    private static final String ACTION_PAUSE = "org.openlp.presenter.PAUSE";
    private static final String ACTION_MUTE = "org.openlp.presenter.MUTE";
    private static final String EXTRA_SOUND = "sound";
    private static final String EXTRA_KIND = "kind";
    private static final String EXTRA_QUERY = "query";
    private static final String EXTRA_PERMISSION = "permission";
    private static final String CHANNEL = "share";
    private static final int NOTIFICATION = 1;
    private static final int NOTIFICATION_ENDED = 2;
    private static final String CHANNEL_ENDED = "ended";

    /** The window of the app, when it is open */
    interface Observer {
        void onStateChanged(Sender.State state);
    }

    private static Observer observer;
    private static Sender.State lastState = Sender.State.STOPPED;
    private static String replacedBy = "";
    private static Sender.Sound lastSound = Sender.Sound.NONE;
    private static Sender.Kind lastKind = Sender.Kind.SLIDES;
    private static boolean isMuted;
    /** Null while it is not known, or when this OpenLP can not do it */
    private static Boolean isPaused;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private Sender sender;
    private PowerManager.WakeLock wakeLock;
    private WifiManager.WifiLock wifiLock;

    /** Tell the window about the state, now and when it changes. Only in the main thread. */
    static void setObserver(Observer newObserver) {
        observer = newObserver;
        if (observer != null) {
            observer.onStateChanged(lastState);
        }
    }

    static boolean isRunning() {
        return lastState == Sender.State.CONNECTING || lastState == Sender.State.CONNECTED
                || lastState == Sender.State.LOST;
    }

    static boolean hasSound() {
        return isRunning() && lastSound != Sender.Sound.NONE;
    }

    static Sender.Kind getKind() {
        return lastKind;
    }

    static boolean isMuted() {
        return isMuted;
    }

    /** The sound alone has its own button */
    static boolean canPause() {
        return isRunning() && isPaused != null && lastKind != Sender.Kind.AUDIO;
    }

    static boolean isPaused() {
        return Boolean.TRUE.equals(isPaused);
    }

    /** The audience sees the last picture, or again what is on this screen */
    static void togglePaused(Context context) {
        if (canPause()) {
            context.startService(new Intent(context, ShareService.class).setAction(ACTION_PAUSE));
        }
    }

    static void toggleMuted(Context context) {
        if (hasSound()) {
            context.startService(new Intent(context, ShareService.class).setAction(ACTION_MUTE));
        }
    }

    /** @param permission What Android gave, or null when only the microphone is sent */
    static void start(Context context, String query, Sender.Kind kind, Sender.Sound sound, Intent permission) {
        Intent intent = new Intent(context, ShareService.class).putExtra(EXTRA_QUERY, query)
                .putExtra(EXTRA_KIND, kind.name())
                .putExtra(EXTRA_SOUND, sound.name())
                .putExtra(EXTRA_PERMISSION, permission);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.startForegroundService(intent);
        } else {
            context.startService(intent);
        }
    }

    static void stop(Context context) {
        if (isRunning()) {
            context.startService(new Intent(context, ShareService.class).setAction(ACTION_STOP));
        }
    }

    @Override
    @SuppressWarnings("deprecation")
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || ACTION_STOP.equals(intent.getAction())) {
            if (sender != null) {
                sender.stop();
                if (lastState == Sender.State.LOST) {
                    // It could still be waiting for a computer which does not answer
                    onStateChanged(sender, Sender.State.STOPPED);
                }
            } else {
                stopSelf();
            }
            return START_NOT_STICKY;
        }
        if (ACTION_PAUSE.equals(intent.getAction())) {
            if (sender == null) {
                stopSelf();
            } else if (canPause()) {
                boolean isWanted = !isPaused();
                sender.setPaused(isWanted);
                onPausedChanged(sender, isWanted);
            }
            return START_NOT_STICKY;
        }
        if (ACTION_MUTE.equals(intent.getAction())) {
            if (sender == null) {
                stopSelf();
                return START_NOT_STICKY;
            }
            isMuted = !isMuted;
            sender.setMuted(isMuted);
            if (observer != null) {
                observer.onStateChanged(lastState);
            }
            return START_NOT_STICKY;
        }
        Sender.Sound sound = Sender.Sound.valueOf(intent.getStringExtra(EXTRA_SOUND));
        Sender.Kind kind = Sender.Kind.valueOf(intent.getStringExtra(EXTRA_KIND));
        // Without the picture and the sound of the device Android does not have to capture anything
        boolean isCapturing = kind != Sender.Kind.AUDIO || sound == Sender.Sound.DEVICE;
        Notification notification = createNotification(kind);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            int type = isCapturing ? ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION : 0;
            if (sound == Sender.Sound.MICROPHONE && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                // Otherwise it is silent while another app is open
                type |= ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE;
            }
            startForeground(NOTIFICATION, notification, type);
        } else {
            startForeground(NOTIFICATION, notification);
        }
        getSystemService(NotificationManager.class).cancel(NOTIFICATION_ENDED);
        ShareTarget target = ShareTarget.parse(intent.getStringExtra(EXTRA_QUERY));
        Intent permission = intent.getParcelableExtra(EXTRA_PERMISSION);
        if (target == null || permission == null && isCapturing) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (sender != null) {
            sender.stop();
        }
        isMuted = false;
        isPaused = null;
        lastSound = sound;
        lastKind = kind;
        Sender[] created = new Sender[1];
        Sender.Listener listener = new Sender.Listener() {
            @Override
            public void onStateChanged(Sender.State state) {
                handler.post(() -> ShareService.this.onStateChanged(created[0], state));
            }

            @Override
            public void onReplaced(String name) {
                handler.post(() -> ShareService.this.onReplaced(created[0], name));
            }

            @Override
            public void onPausedChanged(Boolean isPaused) {
                handler.post(() -> ShareService.this.onPausedChanged(created[0], isPaused));
            }
        };
        created[0] = kind == Sender.Kind.VIDEO && target.canStream ? new VideoSender(this, sound, listener)
                : new ScreenSender(this, kind, sound, listener);
        sender = created[0];
        stayAwake(isCapturing);
        sender.start(target, permission);
        return START_NOT_STICKY;
    }

    /** Who throws the app away in the list of the open apps wants to end it. Otherwise the audience sees what comes next. */
    @Override
    public void onTaskRemoved(Intent rootIntent) {
        super.onTaskRemoved(rootIntent);
        if (sender != null) {
            sender.stop();
        }
    }

    /**
     * Neither the processor nor the network may sleep while something is sent
     *
     * @param isCapturing The picture or the sound of the device is sent. Android ends that when the device locks itself,
     *         so the screen stays on too, but dark. With the microphone it can be off.
     */
    @SuppressWarnings("deprecation")
    private void stayAwake(boolean isCapturing) {
        letSleep();
        wakeLock = getSystemService(PowerManager.class).newWakeLock(
                isCapturing ? PowerManager.SCREEN_DIM_WAKE_LOCK : PowerManager.PARTIAL_WAKE_LOCK, "openlp:share");
        wakeLock.setReferenceCounted(false);
        // It is released when the sharing ends
        wakeLock.acquire();
        WifiManager wifi = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
        if (wifi != null) {
            wifiLock = wifi.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "openlp:share");
            wifiLock.setReferenceCounted(false);
            wifiLock.acquire();
        }
    }

    private void letSleep() {
        if (wakeLock != null) {
            wakeLock.release();
            wakeLock = null;
        }
        if (wifiLock != null) {
            wifiLock.release();
            wifiLock = null;
        }
    }

    /** Also when somebody has paused it in OpenLP */
    private void onPausedChanged(Sender from, Boolean value) {
        if (from != sender || (value == null ? isPaused == null : value.equals(isPaused))) {
            return;
        }
        isPaused = value;
        if (isRunning()) {
            getSystemService(NotificationManager.class).notify(NOTIFICATION, createNotification(lastKind));
        }
        if (observer != null) {
            observer.onStateChanged(lastState);
        }
    }

    /** The user can be in another app, so there is also a notification */
    private void onReplaced(Sender from, String name) {
        if (from != sender) {
            return;
        }
        replacedBy = name;
        String text = getString(R.string.state_replaced, name);
        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel(
                    CHANNEL_ENDED, getString(R.string.ended_channel), NotificationManager.IMPORTANCE_HIGH));
            builder = new Notification.Builder(this, CHANNEL_ENDED);
        } else {
            builder = new Notification.Builder(this);
        }
        getSystemService(NotificationManager.class).notify(NOTIFICATION_ENDED, builder
                .setSmallIcon(R.drawable.ic_share)
                .setContentTitle(getString(R.string.share_channel))
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setContentIntent(PendingIntent.getActivity(this, 0,
                        new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                        PendingIntent.FLAG_IMMUTABLE))
                .setAutoCancel(true)
                .build());
    }

    /** The name of the device which shares now instead of this one */
    static String getReplacedBy() {
        return replacedBy;
    }

    private void onStateChanged(Sender from, Sender.State state) {
        if (from != sender) {
            // This one was replaced
            return;
        }
        lastState = state;
        if (observer != null) {
            observer.onStateChanged(state);
        }
        if (!isRunning()) {
            sender = null;
            letSleep();
            stopSelf();
        }
    }

    @Override
    public void onDestroy() {
        letSleep();
        if (sender != null) {
            sender.stop();
            sender = null;
            lastState = Sender.State.STOPPED;
        }
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private Notification createNotification(Sender.Kind kind) {
        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            getSystemService(NotificationManager.class).createNotificationChannel(
                    new NotificationChannel(CHANNEL, getString(R.string.share_channel),
                            NotificationManager.IMPORTANCE_LOW));
            builder = new Notification.Builder(this, CHANNEL);
        } else {
            builder = new Notification.Builder(this);
        }
        PendingIntent stop = PendingIntent.getService(this, 0,
                new Intent(this, ShareService.class).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent open = PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                PendingIntent.FLAG_IMMUTABLE);
        if (canPause()) {
            // Here it can be paused while the app which the audience sees stays open
            PendingIntent pause = PendingIntent.getService(this, 1,
                    new Intent(this, ShareService.class).setAction(ACTION_PAUSE), PendingIntent.FLAG_IMMUTABLE);
            builder.addAction(new Notification.Action.Builder(null,
                    getString(isPaused() ? R.string.resume : R.string.pause), pause).build());
        }
        return builder.setSmallIcon(R.drawable.ic_share)
                .setContentTitle(getString(kind == Sender.Kind.AUDIO ? R.string.state_audio
                        : isPaused() ? R.string.state_paused : R.string.state_connected))
                .setContentIntent(open)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .addAction(new Notification.Action.Builder(null, getString(R.string.stop), stop).build())
                .build();
    }
}
