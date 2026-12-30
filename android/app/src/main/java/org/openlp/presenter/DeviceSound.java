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
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioPlaybackCaptureConfiguration;
import android.media.AudioRecord;
import android.media.projection.MediaProjection;
import android.os.Build;
import android.os.SystemClock;
import android.util.Log;

import org.webrtc.audio.JavaAudioDeviceModule;

import java.nio.ByteBuffer;

/**
 * Gives WebRTC what the device plays instead of the microphone, which stays off. Apps can forbid it, and then there is
 * silence.
 */
@TargetApi(Build.VERSION_CODES.Q)
final class DeviceSound implements JavaAudioDeviceModule.AudioBufferCallback {
    private static final String TAG = "OpenLP";

    private final MediaProjection projection;
    private AudioRecord record;
    private boolean isFailed;
    private boolean isReleased;

    DeviceSound(MediaProjection projection) {
        this.projection = projection;
    }

    /** WebRTC wants the next 10 ms. To wait for them is what keeps the time. */
    @Override
    public long onBuffer(ByteBuffer buffer, int format, int channels, int rate, int bytes, long time) {
        AudioRecord current = getRecord(format, channels, rate);
        int count = current == null ? 0 : current.read(buffer, buffer.capacity(), AudioRecord.READ_BLOCKING);
        if (count <= 0) {
            // The buffer is already silent
            SystemClock.sleep(10);
        }
        return System.nanoTime();
    }

    /** What records the sound of the other apps */
    // Without the permission this is not called
    @SuppressLint("MissingPermission")
    static AudioRecord createRecord(MediaProjection projection, int format, int channels, int rate) {
        int mask = channels == 2 ? AudioFormat.CHANNEL_IN_STEREO : AudioFormat.CHANNEL_IN_MONO;
        return new AudioRecord.Builder()
                .setAudioFormat(new AudioFormat.Builder().setEncoding(format).setSampleRate(rate)
                        .setChannelMask(mask).build())
                .setBufferSizeInBytes(4 * AudioRecord.getMinBufferSize(rate, mask, format))
                .setAudioPlaybackCaptureConfig(new AudioPlaybackCaptureConfiguration.Builder(projection)
                        .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                        .addMatchingUsage(AudioAttributes.USAGE_GAME)
                        .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN).build())
                .build();
    }

    private synchronized AudioRecord getRecord(int format, int channels, int rate) {
        if (record == null && !isFailed && !isReleased) {
            try {
                record = createRecord(projection, format, channels, rate);
                record.startRecording();
            } catch (UnsupportedOperationException | IllegalArgumentException | IllegalStateException
                    | SecurityException error) {
                // The screen is sent without sound
                Log.e(TAG, "Unable to get the sound of the device", error);
                isFailed = true;
                closeRecord();
            }
        }
        return record;
    }

    private void closeRecord() {
        if (record != null) {
            record.release();
            record = null;
        }
    }

    /** Only when WebRTC does not ask any more */
    synchronized void release() {
        isReleased = true;
        closeRecord();
    }
}
