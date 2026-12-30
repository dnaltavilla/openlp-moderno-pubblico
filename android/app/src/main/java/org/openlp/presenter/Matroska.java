/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;

/** Writes H264 and AAC as a Matroska file without an end, so that it can be played while it arrives */
final class Matroska {
    static final int VIDEO = 1;
    static final int AUDIO = 2;

    private Matroska() {
    }

    /**
     * The begin of the file
     *
     * @param video What getVideoSettings gives
     * @param audio The settings from the encoder, or null without sound
     */
    static byte[] getHeader(int width, int height, byte[] video, byte[] audio, int rate, int channels) {
        byte[] tracks = element(0xAE, element(0xD7, number(VIDEO)), element(0x73C5, number(VIDEO)),
                element(0x83, number(1)), element(0x9C, number(0)), element(0x86, text("V_MPEG4/ISO/AVC")),
                element(0x63A2, video), element(0xE0, element(0xB0, number(width)), element(0xBA, number(height))));
        if (audio != null) {
            tracks = join(tracks, element(0xAE, element(0xD7, number(AUDIO)), element(0x73C5, number(AUDIO)),
                    element(0x83, number(2)), element(0x9C, number(0)), element(0x86, text("A_AAC")),
                    element(0x63A2, audio), element(0xE1,
                            element(0xB5, ByteBuffer.allocate(8).putDouble(rate).array()),
                            element(0x9F, number(channels)))));
        }
        return join(
                element(0x1A45DFA3, element(0x4286, number(1)), element(0x42F7, number(1)), element(0x42F2, number(4)),
                        element(0x42F3, number(8)), element(0x4282, text("matroska")), element(0x4287, number(4)),
                        element(0x4285, number(2))),
                // The segment has no size, as nobody knows how long it will be
                new byte[]{0x18, 0x53, (byte) 0x80, 0x67, 0x01, -1, -1, -1, -1, -1, -1, -1},
                // One millisecond is the unit of the time
                element(0x1549A966, element(0x2AD7B1, number(1_000_000)), element(0x4D80, text("OpenLP")),
                        element(0x5741, text("OpenLP"))),
                element(0x1654AE6B, tracks));
    }

    /** One picture, or some milliseconds of sound */
    static byte[] getBlock(int track, long milliseconds, boolean isKey, byte[] data) {
        byte[] head = {(byte) (0x80 | track), 0, 0, (byte) (isKey ? 0x80 : 0)};
        return element(0x1F43B675, element(0xE7, number(milliseconds)), element(0xA3, head, data));
    }

    /** Join the two settings of H264, each of which begins with 0 0 0 1 */
    static byte[] getVideoSettings(byte[] sequence, byte[] picture) {
        byte[] first = withoutStart(sequence);
        byte[] second = withoutStart(picture);
        return join(new byte[]{1, first[1], first[2], first[3], -1, (byte) 0xE1, (byte) (first.length >> 8),
                (byte) first.length}, first, new byte[]{1, (byte) (second.length >> 8), (byte) second.length}, second);
    }

    /** Matroska wants the length in front of every part, and the encoder writes 0 0 1 or 0 0 0 1 there */
    static byte[] getVideoData(byte[] data) {
        ByteArrayOutputStream result = new ByteArrayOutputStream(data.length + 16);
        int start = findStart(data, 0);
        while (start < data.length) {
            int begin = start + 3;
            start = findStart(data, begin);
            int end = start;
            // A part never ends with a zero, so these belong to the next start
            while (end > begin && data[end - 1] == 0) {
                end--;
            }
            int length = end - begin;
            if (length > 0) {
                byte[] size = ByteBuffer.allocate(4).putInt(length).array();
                result.write(size, 0, 4);
                result.write(data, begin, length);
            }
        }
        return result.toByteArray();
    }

    /** @return Where the next 0 0 1 is, or the length of the data */
    private static int findStart(byte[] data, int from) {
        for (int index = from; index + 2 < data.length; index++) {
            if (data[index + 2] > 1) {
                // None of these three can be the begin
                index += 2;
            } else if (data[index] == 0 && data[index + 1] == 0 && data[index + 2] == 1) {
                return index;
            }
        }
        return data.length;
    }

    private static byte[] withoutStart(byte[] data) {
        int begin = findStart(data, 0) + 3;
        byte[] result = new byte[data.length - begin];
        System.arraycopy(data, begin, result, 0, result.length);
        return result;
    }

    private static byte[] element(int id, byte[]... parts) {
        byte[] content = join(parts);
        byte[] name = number(id & 0xFFFFFFFFL);
        byte[] size = ByteBuffer.allocate(8).putLong(content.length | 1L << 56).array();
        return join(name, size, content);
    }

    /** With as few bytes as possible, but at least one */
    private static byte[] number(long value) {
        int length = Math.max(1, (71 - Long.numberOfLeadingZeros(value)) / 8);
        byte[] result = new byte[length];
        for (int index = 0; index < length; index++) {
            result[index] = (byte) (value >> 8 * (length - 1 - index));
        }
        return result;
    }

    private static byte[] text(String value) {
        return value.getBytes(StandardCharsets.US_ASCII);
    }

    private static byte[] join(byte[]... parts) {
        int length = 0;
        for (byte[] part : parts) {
            length += part.length;
        }
        ByteBuffer result = ByteBuffer.allocate(length);
        for (byte[] part : parts) {
            result.put(part);
        }
        return result.array();
    }
}
