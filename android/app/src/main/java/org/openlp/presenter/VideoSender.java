/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

import android.annotation.SuppressLint;
import android.annotation.TargetApi;
import android.content.Context;
import android.content.Intent;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.media.MediaRecorder;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.SystemClock;
import android.util.Log;
import android.view.Surface;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.OutputStream;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.security.GeneralSecurityException;
import java.util.ArrayDeque;
import java.util.Locale;

/**
 * Sends the screen as a video in which no picture gets lost. WebRTC is made for calls, so it throws pictures away as
 * soon as the chip or the network hesitates. Here everything which the chip has encoded waits until it is sent, and
 * OpenLP plays it a little later. When the network is too slow the pictures get smaller in bytes, but not fewer.
 */
final class VideoSender implements Sender {
    private static final String TAG = "OpenLP";
    private static final String VIDEO_TYPE = "video/avc";
    private static final String AUDIO_TYPE = "audio/mp4a-latm";
    /** Width, height and pictures in a second. The first one which the chip can do is used. */
    private static final int[][] SIZES = {{1920, 1080, 60}, {1920, 1080, 30}, {1280, 720, 60}, {1280, 720, 30}};
    private static final int MAX_BITRATE = 24_000_000;
    private static final int MIN_BITRATE = 2_000_000;
    /** What waits to be sent takes memory. This is more than 10 seconds. */
    private static final int MAX_WAITING = 40_000_000;
    private static final int AUDIO_RATE = 48_000;
    /** AAC always has this many samples in a packet */
    private static final int AUDIO_SAMPLES = 1024;

    /** Something which waits to be sent */
    private static final class Packet {
        final int track;
        final long time;
        final boolean isKey;
        final byte[] data;
        final long created = System.nanoTime();

        Packet(int track, long time, boolean isKey, byte[] data) {
            this.track = track;
            this.time = time;
            this.isKey = isKey;
            this.data = data;
        }
    }

    private final Context context;
    private final Sound sound;
    private final Listener listener;
    private final HandlerThread thread = new HandlerThread("video-sender");
    private final HandlerThread codecThread = new HandlerThread("video-encoder");
    private final Handler handler;
    private Signaling signaling;
    private MediaProjection projection;
    private VirtualDisplay display;
    private MediaCodec encoder;
    private Surface surface;
    private int[] size;
    /** Since when OpenLP does not answer, or 0 */
    private long lostSince;
    private int bitrate = MAX_BITRATE;
    private int goodTimes;
    private volatile boolean isMuted;
    private volatile boolean isStopped;
    private volatile Socket socket;

    /** Everything below is only used with this lock */
    private final Object lock = new Object();
    private final ArrayDeque<Packet> packets = new ArrayDeque<>();
    private int waitingBytes;
    private byte[] videoSettings;
    private byte[] audioSettings;
    private boolean hasAudio;
    /** What comes next has to be a picture which does not need the ones before */
    private boolean needsKey = true;
    private long lastVideoTime;
    private int pictures;
    private int lostPictures;
    private long sentBytes;

    private final Runnable poll = this::poll;
    private final Runnable adapt = this::adapt;

    VideoSender(Context context, Sound sound, Listener listener) {
        this.context = context.getApplicationContext();
        this.sound = sound;
        this.listener = listener;
        thread.start();
        codecThread.start();
        handler = new Handler(thread.getLooper());
    }

    @Override
    public void start(ShareTarget target, Intent permission) {
        handler.post(() -> {
            listener.onStateChanged(State.CONNECTING);
            try {
                signaling = new Signaling(target);
                if (signaling.request(Signaling.getDeviceName(), Kind.VIDEO).optString("token").isEmpty()) {
                    // The ticket is too old, or was used
                    finish(State.REFUSED);
                    return;
                }
                startCapture(permission);
                new Thread(this::send, "video-network").start();
                handler.postDelayed(poll, 1000);
                handler.postDelayed(adapt, 500);
            } catch (IOException | GeneralSecurityException | RuntimeException error) {
                Log.e(TAG, "Unable to send the video", error);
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
        this.isMuted = isMuted;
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

    private void startCapture(Intent permission) throws IOException {
        projection = context.getSystemService(MediaProjectionManager.class)
                .getMediaProjection(android.app.Activity.RESULT_OK, permission);
        projection.registerCallback(new MediaProjection.Callback() {
            @Override
            public void onStop() {
                // With the button of Android, or because another app shares the screen
                stop();
            }
        }, handler);
        createEncoder();
        surface = encoder.createInputSurface();
        encoder.start();
        // As wide as the screen of the audience. Android puts the picture in the middle, however the device is held.
        display = projection.createVirtualDisplay("OpenLP", size[0], size[1],
                context.getResources().getDisplayMetrics().densityDpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, surface, null, null);
        AudioRecord record = createRecord();
        synchronized (lock) {
            hasAudio = record != null;
        }
        if (record != null) {
            new Thread(() -> sendSound(record), "video-sound").start();
        }
    }

    /** Find what the chip can do. The first formats are the best ones. */
    private void createEncoder() throws IOException {
        RuntimeException last = null;
        for (int[] next : SIZES) {
            for (boolean isHigh : new boolean[]{true, false}) {
                encoder = MediaCodec.createEncoderByType(VIDEO_TYPE);
                try {
                    MediaCodecInfo.CodecCapabilities capabilities =
                            encoder.getCodecInfo().getCapabilitiesForType(VIDEO_TYPE);
                    if (!capabilities.getVideoCapabilities().areSizeAndRateSupported(next[0], next[1], next[2])
                            && next != SIZES[SIZES.length - 1]) {
                        encoder.release();
                        break;
                    }
                    size = next;
                    encoder.setCallback(new VideoCallback(), new Handler(codecThread.getLooper()));
                    encoder.configure(getVideoFormat(capabilities, isHigh), null, null,
                            MediaCodec.CONFIGURE_FLAG_ENCODE);
                    Log.i(TAG, String.format(Locale.ROOT, "Video with %s: %d x %d, %d pictures in a second",
                            encoder.getName(), next[0], next[1], next[2]));
                    return;
                } catch (IllegalArgumentException | IllegalStateException error) {
                    // It says more than it can
                    Log.w(TAG, "This format does not work", error);
                    last = error;
                    encoder.release();
                }
            }
        }
        encoder = null;
        throw last == null ? new IllegalStateException("No encoder") : last;
    }

    private MediaFormat getVideoFormat(MediaCodecInfo.CodecCapabilities capabilities, boolean isHigh) {
        MediaFormat format = MediaFormat.createVideoFormat(VIDEO_TYPE, size[0], size[1]);
        format.setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
        format.setInteger(MediaFormat.KEY_BIT_RATE, bitrate);
        format.setInteger(MediaFormat.KEY_FRAME_RATE, size[2]);
        format.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 2);
        // Without this a slide which stands still would give no picture, and OpenLP would wait for the next one
        format.setLong(MediaFormat.KEY_REPEAT_PREVIOUS_FRAME_AFTER, 100_000);
        // Screens with 120 pictures in a second are more than a projector shows
        format.setFloat("max-fps-to-encoder", size[2]);
        format.setInteger(MediaFormat.KEY_PRIORITY, 0);
        if (capabilities.getEncoderCapabilities().isBitrateModeSupported(
                MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_VBR)) {
            format.setInteger(MediaFormat.KEY_BITRATE_MODE,
                    MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_VBR);
        }
        if (isHigh) {
            for (MediaCodecInfo.CodecProfileLevel level : capabilities.profileLevels) {
                if (level.profile == MediaCodecInfo.CodecProfileLevel.AVCProfileHigh) {
                    format.setInteger(MediaFormat.KEY_PROFILE, level.profile);
                    format.setInteger(MediaFormat.KEY_LEVEL, MediaCodecInfo.CodecProfileLevel.AVCLevel42);
                    // Pictures which need later ones would only make it slower
                    format.setInteger("max-bframes", 0);
                    break;
                }
            }
        }
        return format;
    }

    /** What the encoder gives. This is called in its own thread. */
    private final class VideoCallback extends MediaCodec.Callback {
        @Override
        public void onInputBufferAvailable(MediaCodec codec, int index) {
            // The pictures come from the surface
        }

        @Override
        public void onOutputBufferAvailable(MediaCodec codec, int index, MediaCodec.BufferInfo info) {
            try {
                ByteBuffer buffer = codec.getOutputBuffer(index);
                if (buffer != null && info.size > 0 && (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0) {
                    byte[] data = new byte[info.size];
                    buffer.position(info.offset);
                    buffer.get(data);
                    add(new Packet(Matroska.VIDEO, info.presentationTimeUs,
                            (info.flags & MediaCodec.BUFFER_FLAG_KEY_FRAME) != 0, Matroska.getVideoData(data)));
                }
                codec.releaseOutputBuffer(index, false);
            } catch (IllegalStateException error) {
                if (!isStopped) {
                    Log.w(TAG, "A picture is missing", error);
                }
            }
        }

        @Override
        public void onError(MediaCodec codec, MediaCodec.CodecException error) {
            Log.e(TAG, "The encoder does not work any more", error);
            handler.post(() -> finish(State.FAILED));
        }

        @Override
        public void onOutputFormatChanged(MediaCodec codec, MediaFormat format) {
            synchronized (lock) {
                videoSettings = Matroska.getVideoSettings(getBytes(format, "csd-0"), getBytes(format, "csd-1"));
                lock.notifyAll();
            }
        }
    }

    private static byte[] getBytes(MediaFormat format, String name) {
        ByteBuffer buffer = format.getByteBuffer(name).duplicate();
        byte[] result = new byte[buffer.remaining()];
        buffer.get(result);
        return result;
    }

    private void add(Packet packet) {
        boolean isKeyWanted = false;
        synchronized (lock) {
            if (packet.track == Matroska.VIDEO) {
                pictures++;
                if (waitingBytes > MAX_WAITING) {
                    // For a long time almost nothing could be sent. This is the only reason to lose something.
                    needsKey = true;
                }
                if (needsKey && !packet.isKey) {
                    lostPictures += waitingBytes > 0 ? 1 : 0;
                    isKeyWanted = waitingBytes < MAX_WAITING / 2;
                } else if (waitingBytes <= MAX_WAITING) {
                    needsKey = false;
                } else {
                    lostPictures++;
                }
            }
            if (!needsKey) {
                packets.add(packet);
                waitingBytes += packet.data.length;
                lock.notifyAll();
            }
        }
        if (isKeyWanted) {
            handler.post(() -> setParameter(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0));
        }
    }

    private void setParameter(String name, int value) {
        if (encoder != null) {
            Bundle bundle = new Bundle();
            bundle.putInt(name, value);
            try {
                encoder.setParameters(bundle);
            } catch (IllegalStateException error) {
                Log.w(TAG, "The encoder does not take " + name, error);
            }
        }
    }

    /** The network has its own thread, which waits as long as it takes */
    private void send() {
        while (!isStopped) {
            try (Socket current = signaling.openStream()) {
                socket = current;
                OutputStream output = current.getOutputStream();
                handler.post(() -> {
                    if (!isStopped) {
                        listener.onStateChanged(State.CONNECTED);
                    }
                });
                sendTo(output);
            } catch (IOException error) {
                if (isStopped) {
                    return;
                }
                Log.w(TAG, "The connection has ended", error);
                handler.post(() -> {
                    if (!isStopped) {
                        listener.onStateChanged(State.LOST);
                    }
                });
                try {
                    Thread.sleep(500);
                } catch (InterruptedException stop) {
                    return;
                }
            }
        }
    }

    private void sendTo(OutputStream output) throws IOException {
        long begin = -1;
        synchronized (lock) {
            // A new connection begins with a new picture
            packets.clear();
            waitingBytes = 0;
            needsKey = true;
        }
        handler.post(() -> setParameter(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0));
        while (!isStopped) {
            Packet packet;
            byte[] header = null;
            synchronized (lock) {
                while (!isStopped && (packets.isEmpty() || videoSettings == null
                        || hasAudio && audioSettings == null)) {
                    try {
                        lock.wait(1000);
                    } catch (InterruptedException stop) {
                        return;
                    }
                }
                if (isStopped) {
                    return;
                }
                packet = packets.remove();
                if (begin < 0) {
                    begin = packet.time;
                    header = Matroska.getHeader(size[0], size[1], videoSettings, hasAudio ? audioSettings : null,
                            AUDIO_RATE, getChannels());
                }
            }
            if (header != null) {
                output.write(header);
            }
            if (packet.time >= begin) {
                byte[] block = Matroska.getBlock(packet.track, (packet.time - begin + 500) / 1000, packet.isKey,
                        packet.data);
                output.write(block);
            }
            synchronized (lock) {
                // It counts as waiting until it was sent
                waitingBytes = Math.max(0, waitingBytes - packet.data.length);
                sentBytes += packet.data.length;
            }
        }
    }

    private int getChannels() {
        return sound == Sound.DEVICE ? 2 : 1;
    }

    // Without the permission no sound was chosen
    @SuppressLint("MissingPermission")
    private AudioRecord createRecord() {
        if (sound == Sound.NONE || sound == Sound.DEVICE && Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            return null;
        }
        try {
            AudioRecord record;
            if (sound == Sound.DEVICE) {
                record = createDeviceRecord();
            } else {
                int length = AudioRecord.getMinBufferSize(AUDIO_RATE, AudioFormat.CHANNEL_IN_MONO,
                        AudioFormat.ENCODING_PCM_16BIT);
                record = new AudioRecord(MediaRecorder.AudioSource.MIC, AUDIO_RATE, AudioFormat.CHANNEL_IN_MONO,
                        AudioFormat.ENCODING_PCM_16BIT, 4 * length);
            }
            record.startRecording();
            return record;
        } catch (UnsupportedOperationException | IllegalArgumentException | IllegalStateException
                | SecurityException error) {
            // The video is sent without sound
            Log.e(TAG, "Unable to get the sound", error);
            return null;
        }
    }

    @TargetApi(Build.VERSION_CODES.Q)
    private AudioRecord createDeviceRecord() {
        return DeviceSound.createRecord(projection, AudioFormat.ENCODING_PCM_16BIT, 2, AUDIO_RATE);
    }

    /** Encode the sound. The clock is the one of the pictures, so that they stay together for hours. */
    private void sendSound(AudioRecord record) {
        MediaCodec codec = null;
        int channels = getChannels();
        try {
            codec = MediaCodec.createEncoderByType(AUDIO_TYPE);
            MediaFormat format = MediaFormat.createAudioFormat(AUDIO_TYPE, AUDIO_RATE, channels);
            format.setInteger(MediaFormat.KEY_AAC_PROFILE, MediaCodecInfo.CodecProfileLevel.AACObjectLC);
            format.setInteger(MediaFormat.KEY_BIT_RATE, channels * 96_000);
            codec.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
            codec.start();
            byte[] samples = new byte[AUDIO_SAMPLES * channels * 2];
            byte[] silence = new byte[samples.length];
            long duration = AUDIO_SAMPLES * 1_000_000L / AUDIO_RATE;
            long time = System.nanoTime() / 1000;
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            while (!isStopped) {
                int count = 0;
                while (count < samples.length) {
                    int read = record.read(samples, count, samples.length - count);
                    if (read <= 0) {
                        throw new IllegalStateException("No sound: " + read);
                    }
                    count += read;
                }
                time += duration;
                long late = System.nanoTime() / 1000 - time;
                // The two clocks are never exactly the same. After a long gap the sound has to jump.
                time += Math.abs(late) > 200_000 ? Math.max(late, 1 - duration) : late / 50;
                int index = codec.dequeueInputBuffer(200_000);
                if (index >= 0) {
                    codec.getInputBuffer(index).put(isMuted ? silence : samples);
                    codec.queueInputBuffer(index, 0, samples.length, time - duration, 0);
                }
                int output;
                while ((output = codec.dequeueOutputBuffer(info, 0)) != MediaCodec.INFO_TRY_AGAIN_LATER) {
                    if (output == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                        synchronized (lock) {
                            audioSettings = getBytes(codec.getOutputFormat(), "csd-0");
                            lock.notifyAll();
                        }
                    } else if (output >= 0) {
                        if (info.size > 0 && (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0) {
                            byte[] data = new byte[info.size];
                            ByteBuffer buffer = codec.getOutputBuffer(output);
                            buffer.position(info.offset);
                            buffer.get(data);
                            add(new Packet(Matroska.AUDIO, info.presentationTimeUs, true, data));
                        }
                        codec.releaseOutputBuffer(output, false);
                    }
                }
            }
        } catch (IOException | RuntimeException error) {
            if (!isStopped) {
                Log.e(TAG, "The sound does not work", error);
                synchronized (lock) {
                    if (audioSettings == null) {
                        // The pictures do not have to wait for it
                        hasAudio = false;
                        lock.notifyAll();
                    }
                }
            }
        } finally {
            record.release();
            if (codec != null) {
                codec.release();
            }
        }
    }

    /** Fewer bytes for each picture when they have to wait, and again more when the network is fast enough */
    private void adapt() {
        if (isStopped) {
            return;
        }
        handler.postDelayed(adapt, 500);
        long waiting;
        synchronized (lock) {
            Packet first = packets.peek();
            waiting = first == null ? 0 : (System.nanoTime() - first.created) / 1_000_000;
        }
        int next = bitrate;
        goodTimes = waiting < 80 ? goodTimes + 1 : 0;
        if (waiting > 300) {
            next = Math.max(MIN_BITRATE, bitrate * 7 / 10);
        } else if (goodTimes >= 6) {
            next = Math.min(MAX_BITRATE, bitrate * 5 / 4);
            goodTimes = 0;
        }
        if (next != bitrate) {
            bitrate = next;
            setParameter(MediaCodec.PARAMETER_KEY_VIDEO_BITRATE, bitrate);
        }
    }

    /** Ask whether OpenLP still wants it, and tell how it goes here */
    private void poll() {
        if (isStopped) {
            return;
        }
        handler.removeCallbacks(poll);
        try {
            JSONObject numbers = new JSONObject();
            synchronized (lock) {
                numbers.put("pictures", pictures);
                numbers.put("lost", lostPictures);
                numbers.put("bytes", sentBytes);
                numbers.put("waiting", waitingBytes);
            }
            numbers.put("bitrate", bitrate);
            if (!signaling.getStatus(numbers).optString("state").equals("accepted")) {
                if (!goOn(true)) {
                    return;
                }
            } else {
                listener.onPausedChanged(signaling.isPaused());
                lostSince = 0;
            }
        } catch (IOException | JSONException error) {
            Log.w(TAG, "OpenLP does not answer", error);
            if (!goOn(false)) {
                return;
            }
        }
        handler.postDelayed(poll, lostSince == 0 ? 2000 : 1000);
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

    private void finish(State state) {
        if (isStopped) {
            return;
        }
        isStopped = true;
        handler.removeCallbacksAndMessages(null);
        synchronized (lock) {
            lock.notifyAll();
        }
        // The rest can take some seconds on a slow device, and the audience should not wait for it
        new Thread(this::tellEnd, "end").start();
        Log.i(TAG, "The video ends: " + state);
        if (display != null) {
            display.release();
        }
        if (encoder != null) {
            try {
                encoder.stop();
            } catch (IllegalStateException error) {
                Log.i(TAG, "The encoder had already stopped", error);
            }
            encoder.release();
        }
        if (surface != null) {
            surface.release();
        }
        if (projection != null) {
            projection.stop();
        }
        listener.onStateChanged(state);
        Log.i(TAG, "Everything is released");
        codecThread.quitSafely();
        thread.quitSafely();
    }

    private void tellEnd() {
        if (signaling != null) {
            try {
                signaling.stop();
                Log.i(TAG, "OpenLP knows about the end");
            } catch (IOException error) {
                Log.i(TAG, "OpenLP was not told about the end", error);
            }
        }
        Socket current = socket;
        if (current != null) {
            try {
                // This ends a thread which waits for a network which does not work any more
                current.close();
            } catch (IOException error) {
                Log.i(TAG, "Already closed", error);
            }
        }
    }
}
