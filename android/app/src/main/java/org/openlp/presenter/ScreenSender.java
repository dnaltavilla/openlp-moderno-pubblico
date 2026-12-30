/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Point;
import android.hardware.display.DisplayManager;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.SystemClock;
import android.util.Log;
import android.view.Display;

import org.json.JSONObject;
import org.webrtc.AudioSource;
import org.webrtc.AudioTrack;
import org.webrtc.DefaultVideoDecoderFactory;
import org.webrtc.DefaultVideoEncoderFactory;
import org.webrtc.EglBase;
import org.webrtc.MediaConstraints;
import org.webrtc.MediaStream;
import org.webrtc.DataChannel;
import org.webrtc.IceCandidate;
import org.webrtc.PeerConnection;
import org.webrtc.PeerConnectionFactory;
import org.webrtc.RTCStats;
import org.webrtc.RTCStatsReport;
import org.webrtc.RtpParameters;
import org.webrtc.RtpSender;
import org.webrtc.ScreenCapturerAndroid;
import org.webrtc.SdpObserver;
import org.webrtc.SessionDescription;
import org.webrtc.SurfaceTextureHelper;
import org.webrtc.VideoSource;
import org.webrtc.VideoTrack;
import org.webrtc.audio.JavaAudioDeviceModule;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.security.GeneralSecurityException;
import java.util.Collections;
import java.util.Map;

/** Sends the screen, or only a sound, to OpenLP as quickly as possible. Everything runs in one thread, so that nothing can happen at the same time. */
final class ScreenSender implements Sender {
    private static final String TAG = "OpenLP";
    private static final int MAX_SIZE = 1920;
    private static final int FRAME_RATE = 60;
    private static final int MAX_BITRATE = 30_000_000;
    /** How many times smaller the picture is when the network is too slow for all of them */
    private static final double[] SCALES = {1, 1.5, 2};
    /** Enough for music */
    private static final int AUDIO_BITRATE = 128_000;
    private static final int AUDIO_RATE = 48_000;

    private final Context context;
    private final Listener listener;
    private final DisplayManager displayManager;
    private final HandlerThread thread = new HandlerThread("screen-sender");
    private final Handler handler;
    private Signaling signaling;
    private EglBase egl;
    private PeerConnectionFactory factory;
    private SurfaceTextureHelper textureHelper;
    private ScreenCapturerAndroid capturer;
    private VideoSource source;
    private VideoTrack track;
    private final Kind kind;
    private final Sound sound;
    /** Only when there is no picture */
    private MediaProjection projection;
    private JavaAudioDeviceModule audioModule;
    private volatile DeviceSound deviceSound;
    private AudioSource audioSource;
    private AudioTrack audioTrack;
    private boolean isMuted;
    private PeerConnection peer;
    private Point size = new Point();
    private int offerId;
    private int answeredId;
    /** Since when OpenLP does not answer, or 0 */
    private long lostSince;
    private boolean isConnected;
    private int scale;
    private int slowTimes;
    private int goodTimes;
    private boolean isStopped;

    private final Runnable poll = this::poll;
    private final Runnable repeatFrame = this::repeatFrame;
    private final Runnable reconnect = this::connect;
    private final Runnable updateSize = this::updateSize;
    private final Runnable watchNetwork = this::watchNetwork;
    private final DisplayManager.DisplayListener displayListener = new DisplayManager.DisplayListener() {
        @Override
        public void onDisplayAdded(int id) {
        }

        @Override
        public void onDisplayRemoved(int id) {
        }

        @Override
        public void onDisplayChanged(int id) {
            // Android tells it before the new size can be read
            handler.removeCallbacks(updateSize);
            handler.postDelayed(updateSize, 150);
        }
    };

    ScreenSender(Context context, Kind kind, Sound sound, Listener listener) {
        this.kind = kind;
        this.sound = sound;
        this.context = context.getApplicationContext();
        this.listener = listener;
        displayManager = (DisplayManager) context.getSystemService(Context.DISPLAY_SERVICE);
        thread.start();
        handler = new Handler(thread.getLooper());
    }

    @Override
    public void start(ShareTarget target, Intent permission) {
        handler.post(() -> {
            listener.onStateChanged(State.CONNECTING);
            try {
                signaling = new Signaling(target);
                JSONObject answer = signaling.request(Signaling.getDeviceName(), kind);
                if (answer.optString("token").isEmpty()) {
                    // The ticket is too old, or was used
                    finish(State.REFUSED);
                    return;
                }
                startCapture(permission);
                connect();
                poll();
            } catch (IOException | GeneralSecurityException | RuntimeException error) {
                Log.e(TAG, "Unable to send the screen", error);
                finish(State.FAILED);
            }
        });
    }

    @Override
    public void stop() {
        handler.post(() -> finish(State.STOPPED));
    }

    @Override
    public void setMuted(boolean isMuted) {
        handler.post(() -> {
            this.isMuted = isMuted;
            if (audioTrack != null) {
                audioTrack.setEnabled(!isMuted);
            }
        });
    }

    @Override
    public void setPaused(boolean isPaused) {
        handler.post(() -> {
            if (signaling != null && !isStopped) {
                signaling.setPaused(isPaused);
                poll();
            }
        });
    }

    private void startCapture(Intent permission) {
        PeerConnectionFactory.initialize(
                PeerConnectionFactory.InitializationOptions.builder(context).createInitializationOptions());
        egl = EglBase.create();
        MediaProjection.Callback callback = new MediaProjection.Callback() {
            @Override
            public void onStop() {
                // With the button of Android, or because another app shares the screen
                stop();
            }
        };
        // This module is also used without sound, as the usual one would play what arrives
        audioModule = JavaAudioDeviceModule.builder(context)
                .setSampleRate(AUDIO_RATE)
                .setUseStereoInput(sound == Sound.DEVICE)
                .setUseHardwareAcousticEchoCanceler(sound == Sound.MICROPHONE)
                .setUseHardwareNoiseSuppressor(sound == Sound.MICROPHONE)
                .setAudioBufferCallback(this::onAudioBuffer)
                .createAudioDeviceModule();
        // The microphone stays off when the sound comes from the device
        audioModule.setAudioRecordEnabled(sound == Sound.MICROPHONE);
        factory = PeerConnectionFactory.builder()
                .setAudioDeviceModule(audioModule)
                .setVideoEncoderFactory(new DefaultVideoEncoderFactory(egl.getEglBaseContext(), true, true))
                .setVideoDecoderFactory(new DefaultVideoDecoderFactory(egl.getEglBaseContext()))
                .createPeerConnectionFactory();
        if (kind == Kind.AUDIO) {
            if (sound == Sound.DEVICE) {
                projection = context.getSystemService(MediaProjectionManager.class)
                        .getMediaProjection(Activity.RESULT_OK, permission);
                projection.registerCallback(callback, handler);
            }
            createAudioTrack();
            return;
        }
        capturer = new ScreenCapturerAndroid(permission, callback);
        // Not as a screen, because then WebRTC takes it for slides and sends fewer pictures
        source = factory.createVideoSource(false);
        textureHelper = SurfaceTextureHelper.create("screen-capture", egl.getEglBaseContext());
        capturer.initialize(textureHelper, context, source.getCapturerObserver());
        size = getSize();
        capturer.startCapture(size.x, size.y, FRAME_RATE);
        track = factory.createVideoTrack("screen", source);
        if (sound != Sound.NONE) {
            createAudioTrack();
        }
        displayManager.registerDisplayListener(displayListener, handler);
        handler.postDelayed(repeatFrame, 1000);
    }

    private void createAudioTrack() {
        if (sound == Sound.DEVICE && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            deviceSound = new DeviceSound(projection != null ? projection : capturer.getMediaProjection());
        }
        MediaConstraints constraints = new MediaConstraints();
        // What makes a voice clear ruins the music
        String isVoice = String.valueOf(sound == Sound.MICROPHONE);
        for (String name : new String[]{"googEchoCancellation", "googNoiseSuppression", "googAutoGainControl",
                "googHighpassFilter"}) {
            constraints.mandatory.add(new MediaConstraints.KeyValuePair(name, isVoice));
        }
        audioSource = factory.createAudioSource(constraints);
        audioTrack = factory.createAudioTrack("sound", audioSource);
        audioTrack.setEnabled(!isMuted);
    }

    /** This is called in the thread of WebRTC for the sound */
    private long onAudioBuffer(ByteBuffer buffer, int format, int channels, int rate, int bytes, long time) {
        DeviceSound current = deviceSound;
        if (current != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            return current.onBuffer(buffer, format, channels, rate, bytes, time);
        }
        return time;
    }

    /** The size of the screen as it is held now, but not more than what a projector shows */
    private Point getSize() {
        Point point = new Point();
        displayManager.getDisplay(Display.DEFAULT_DISPLAY).getRealSize(point);
        double scale = Math.min(1.0, (double) MAX_SIZE / Math.max(point.x, point.y));
        // The encoders want even numbers
        return new Point((int) (point.x * scale) / 2 * 2, (int) (point.y * scale) / 2 * 2);
    }

    private void updateSize() {
        if (capturer == null || isStopped) {
            return;
        }
        Point newSize = getSize();
        if (!newSize.equals(size)) {
            size = newSize;
            capturer.changeCaptureFormat(size.x, size.y, FRAME_RATE);
        }
    }

    /** Android only gives a picture when something moves. Without this a still slide would not appear after connecting. */
    private void repeatFrame() {
        if (!isStopped) {
            updateSize();
            textureHelper.forceFrame();
            handler.postDelayed(repeatFrame, 1000);
        }
    }

    /**
     * When the network is too slow, a smaller picture looks better than a video which jerks. The text of a slide which
     * stands still needs the full size, and little of the network. The page for computers does the same.
     */
    private void watchNetwork() {
        PeerConnection current = peer;
        if (isStopped || current == null) {
            return;
        }
        handler.removeCallbacks(watchNetwork);
        handler.postDelayed(watchNetwork, 2000);
        current.getStats(report -> handler.post(() -> {
            if (!isStopped && peer == current) {
                adapt(current, report);
            }
        }));
    }

    private void adapt(PeerConnection current, RTCStatsReport report) {
        double given = 0;
        double sent = 0;
        double speed = 0;
        boolean isLimited = false;
        for (RTCStats stats : report.getStatsMap().values()) {
            Map<String, Object> values = stats.getMembers();
            boolean isVideo = "video".equals(values.get("kind"));
            if (stats.getType().equals("media-source") && isVideo) {
                given = getNumber(values.get("framesPerSecond"));
            } else if (stats.getType().equals("outbound-rtp") && isVideo) {
                sent = getNumber(values.get("framesPerSecond"));
                isLimited = "bandwidth".equals(values.get("qualityLimitationReason"));
            } else if (stats.getType().equals("candidate-pair")) {
                speed = Math.max(speed, getNumber(values.get("availableOutgoingBitrate")));
            }
        }
        boolean isMoving = given >= 15;
        slowTimes = isMoving && isLimited && speed < 5_000_000 && sent < given * 0.75 ? slowTimes + 1 : 0;
        goodTimes = speed > 9_000_000 ? goodTimes + 1 : 0;
        int next = scale;
        if (!isMoving) {
            next = 0;
        } else if (slowTimes >= 2) {
            next = Math.min(scale + 1, SCALES.length - 1);
            slowTimes = 0;
        } else if (goodTimes >= 5) {
            next = Math.max(scale - 1, 0);
            goodTimes = 0;
        }
        if (next == scale) {
            return;
        }
        scale = next;
        for (RtpSender sender : current.getSenders()) {
            if (sender.track() != null && sender.track().kind().equals("video")) {
                RtpParameters parameters = sender.getParameters();
                for (RtpParameters.Encoding encoding : parameters.encodings) {
                    encoding.scaleResolutionDownBy = SCALES[scale];
                }
                sender.setParameters(parameters);
            }
        }
    }

    private static double getNumber(Object value) {
        return value instanceof Number ? ((Number) value).doubleValue() : 0;
    }

    private void connect() {
        if (isStopped) {
            return;
        }
        scale = 0;
        slowTimes = 0;
        goodTimes = 0;
        handler.removeCallbacks(reconnect);
        closePeer();
        // Only addresses of the local network: there is no server outside of it
        PeerConnection.RTCConfiguration configuration =
                new PeerConnection.RTCConfiguration(Collections.emptyList());
        configuration.sdpSemantics = PeerConnection.SdpSemantics.UNIFIED_PLAN;
        Connection connection = new Connection();
        PeerConnection created = factory.createPeerConnection(configuration, connection);
        if (created == null) {
            finish(State.FAILED);
            return;
        }
        peer = connection.peer = created;
        if (track != null) {
            addVideo(created);
        }
        if (audioTrack != null) {
            // The same name keeps the sound and the picture together
            RtpSender audioSender = created.addTrack(audioTrack, Collections.singletonList("screen"));
            RtpParameters audioParameters = audioSender.getParameters();
            for (RtpParameters.Encoding encoding : audioParameters.encodings) {
                encoding.maxBitrateBps = AUDIO_BITRATE;
            }
            audioSender.setParameters(audioParameters);
        }
        created.createOffer(new Description() {
            @Override
            public void onCreateSuccess(SessionDescription description) {
                handler.post(() -> {
                    if (peer == created) {
                        created.setLocalDescription(new Description(), description);
                        // Usually all the addresses are known before
                        handler.postDelayed(connection::sendOffer, 3000);
                    }
                });
            }
        }, new MediaConstraints());
    }

    private void addVideo(PeerConnection created) {
        RtpSender sender = created.addTrack(track, Collections.singletonList("screen"));
        RtpParameters parameters = sender.getParameters();
        // Text has to stay sharp, also when the network is slow. A video has to go on.
        parameters.degradationPreference = kind == Kind.VIDEO
                ? RtpParameters.DegradationPreference.MAINTAIN_FRAMERATE
                : RtpParameters.DegradationPreference.MAINTAIN_RESOLUTION;
        for (RtpParameters.Encoding encoding : parameters.encodings) {
            encoding.maxBitrateBps = MAX_BITRATE;
            encoding.maxFramerate = FRAME_RATE;
        }
        sender.setParameters(parameters);
    }

    private void poll() {
        if (isStopped) {
            return;
        }
        handler.removeCallbacks(poll);
        try {
            JSONObject result = signaling.getStatus();
            if (!result.optString("state").equals("accepted")) {
                if (goOn(true)) {
                    handler.postDelayed(poll, 1000);
                }
                return;
            }
            lostSince = 0;
            listener.onPausedChanged(signaling.isPaused());
            JSONObject answer = result.optJSONObject("answer");
            if (peer != null && answer != null && answer.optInt("id") == offerId && answeredId != offerId) {
                answeredId = offerId;
                peer.setRemoteDescription(new Description(),
                        new SessionDescription(SessionDescription.Type.ANSWER, answer.optString("sdp")));
            }
        } catch (IOException error) {
            Log.w(TAG, "OpenLP does not answer", error);
            if (!goOn(false)) {
                return;
            }
        }
        handler.postDelayed(poll, offerId != 0 && answeredId == offerId ? 3000 : 500);
    }

    /**
     * OpenLP does not answer, or does not know this device. It could have been closed and opened again.
     *
     * @param isAnswered It has answered, but does not know this device
     * @return Whether it is worth to go on
     */
    private boolean goOn(boolean isAnswered) {
        long now = SystemClock.elapsedRealtime();
        if (lostSince == 0) {
            lostSince = now;
            if (!isAnswered) {
                // Usually only one packet was lost
                return true;
            }
        }
        try {
            if (signaling.resume()) {
                Log.i(TAG, "OpenLP was opened again");
                lostSince = 0;
                // It begins to count again
                offerId = 0;
                answeredId = 0;
                connect();
                return true;
            }
            if (!signaling.getReplacedBy().isEmpty()) {
                listener.onReplaced(signaling.getReplacedBy());
                finish(State.REPLACED);
                return false;
            }
            if (isAnswered) {
                finish(State.STOPPED);
                return false;
            }
        } catch (IOException error) {
            Log.i(TAG, "OpenLP is not open yet", error);
        }
        if (now - lostSince > Signaling.LOST_TIME) {
            finish(State.FAILED);
            return false;
        }
        listener.onStateChanged(State.LOST);
        return true;
    }

    private void onConnectionChanged(PeerConnection.PeerConnectionState state) {
        if (state == PeerConnection.PeerConnectionState.CONNECTED) {
            isConnected = true;
            if (textureHelper != null) {
                textureHelper.forceFrame();
                watchNetwork();
            }
            listener.onStateChanged(State.CONNECTED);
        } else if (state == PeerConnection.PeerConnectionState.DISCONNECTED && isConnected) {
            listener.onStateChanged(State.LOST);
        } else if (state == PeerConnection.PeerConnectionState.FAILED) {
            listener.onStateChanged(State.LOST);
            handler.postDelayed(reconnect, 2000);
        }
    }

    private void closePeer() {
        if (peer != null) {
            PeerConnection old = peer;
            peer = null;
            old.dispose();
        }
    }

    private void finish(State state) {
        if (isStopped) {
            return;
        }
        isStopped = true;
        handler.removeCallbacksAndMessages(null);
        displayManager.unregisterDisplayListener(displayListener);
        closePeer();
        if (audioTrack != null) {
            audioTrack.dispose();
        }
        if (audioSource != null) {
            audioSource.dispose();
        }
        if (track != null) {
            track.dispose();
        }
        if (capturer != null) {
            capturer.stopCapture();
            capturer.dispose();
        }
        if (projection != null) {
            projection.stop();
        }
        if (source != null) {
            source.dispose();
        }
        if (factory != null) {
            factory.dispose();
        }
        if (audioModule != null) {
            audioModule.release();
        }
        if (deviceSound != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            deviceSound.release();
        }
        if (textureHelper != null) {
            textureHelper.dispose();
        }
        if (egl != null) {
            egl.release();
        }
        listener.onStateChanged(state);
        if (signaling != null) {
            try {
                signaling.stop();
            } catch (IOException error) {
                Log.i(TAG, "OpenLP was not told about the end", error);
            }
        }
        thread.quitSafely();
    }

    /** What happens with one connection. When it was replaced by another one it is ignored. */
    private final class Connection implements PeerConnection.Observer {
        private PeerConnection peer;
        private boolean isOffered;

        private void sendOffer() {
            if (isOffered || isStopped || peer == null || peer != ScreenSender.this.peer
                    || peer.getLocalDescription() == null) {
                return;
            }
            isOffered = true;
            try {
                JSONObject result = signaling.offer(peer.getLocalDescription().description);
                if (result.optInt("status") != 200) {
                    // The next question finds out why
                    poll();
                    return;
                }
                offerId = result.optInt("id");
                poll();
            } catch (IOException error) {
                Log.w(TAG, "Unable to connect", error);
                handler.postDelayed(reconnect, 2000);
            }
        }

        @Override
        public void onIceGatheringChange(PeerConnection.IceGatheringState state) {
            if (state == PeerConnection.IceGatheringState.COMPLETE) {
                handler.post(this::sendOffer);
            }
        }

        @Override
        public void onConnectionChange(PeerConnection.PeerConnectionState state) {
            handler.post(() -> {
                if (!isStopped && peer != null && peer == ScreenSender.this.peer) {
                    onConnectionChanged(state);
                }
            });
        }

        @Override
        public void onSignalingChange(PeerConnection.SignalingState state) {
        }

        @Override
        public void onIceConnectionChange(PeerConnection.IceConnectionState state) {
        }

        @Override
        public void onIceConnectionReceivingChange(boolean isReceiving) {
        }

        @Override
        public void onIceCandidate(IceCandidate candidate) {
        }

        @Override
        public void onIceCandidatesRemoved(IceCandidate[] candidates) {
        }

        @Override
        public void onAddStream(MediaStream stream) {
        }

        @Override
        public void onRemoveStream(MediaStream stream) {
        }

        @Override
        public void onDataChannel(DataChannel channel) {
        }

        @Override
        public void onRenegotiationNeeded() {
        }
    }

    /** Only the errors are of interest */
    private static class Description implements SdpObserver {
        @Override
        public void onCreateSuccess(SessionDescription description) {
        }

        @Override
        public void onSetSuccess() {
        }

        @Override
        public void onCreateFailure(String error) {
            Log.e(TAG, "Unable to describe the connection: " + error);
        }

        @Override
        public void onSetFailure(String error) {
            Log.e(TAG, "Unable to use the connection: " + error);
        }
    }
}
