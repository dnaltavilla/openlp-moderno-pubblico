/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

import android.content.Intent;

/** Sends something of this device to OpenLP. There is one for videos, and one for everything which has to be quick. */
interface Sender {
    /** What the user is told */
    enum State {CONNECTING, CONNECTED, LOST, STOPPED, REPLACED, REFUSED, FAILED}

    /** What is sent, and what matters for it: a video may be late but has to be smooth, slides have to be quick */
    enum Kind {VIDEO, SLIDES, AUDIO}

    /** Which sound is sent */
    enum Sound {NONE, DEVICE, MICROPHONE}

    interface Listener {
        /** This is called in the thread of the sender */
        void onStateChanged(State state);

        /** @param name Another device which shares now. OpenLP ends this one, and STOPPED is not told. */
        void onReplaced(String name);

        /** @param isPaused The audience only sees the last picture. Null when this OpenLP can not do it. */
        void onPausedChanged(Boolean isPaused);
    }

    /** @param permission What Android gave when the user allowed it, or null when only the microphone is sent */
    void start(ShareTarget target, Intent permission);

    /** Stop, because the user wants it */
    void stop();

    /** Send silence, or the sound again */
    void setMuted(boolean isMuted);

    /** Let the audience see the last picture without sound, or go on */
    void setPaused(boolean isPaused);
}
