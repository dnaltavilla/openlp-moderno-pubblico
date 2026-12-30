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
import android.app.Dialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.view.KeyEvent;
import android.view.View;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.ScrollView;
import android.widget.TextView;

/** Explains the app in a few steps: when it is opened for the first time, and whenever the user asks for it */
final class Guide {
    private static final String PREFERENCE = "guide_seen";
    private static final int[][] STEPS = {
            {R.drawable.guide_hello, R.string.guide_hello_title, R.string.guide_hello_text,
                    GuideScene.NONE},
            {R.drawable.guide_connect, R.string.guide_connect_title, R.string.guide_connect_text,
                    GuideScene.CONNECT},
            {R.drawable.guide_login, R.string.guide_login_title, R.string.guide_login_text,
                    GuideScene.REMEMBER},
            {R.drawable.guide_remote, R.string.guide_remote_title, R.string.guide_remote_text,
                    GuideScene.REMOTE},
            {R.drawable.guide_share, R.string.guide_share_title, R.string.guide_share_text,
                    GuideScene.SHARE},
            {R.drawable.guide_more, R.string.guide_more_title, R.string.guide_more_text,
                    GuideScene.NONE}
    };

    private final Dialog dialog;
    private int step;

    private Guide(Activity activity, SharedPreferences preferences) {
        dialog = new Dialog(activity, R.style.AppTheme);
        dialog.setContentView(R.layout.guide);
        dialog.findViewById(R.id.guide_next).setOnClickListener(view -> go(step + 1));
        dialog.findViewById(R.id.guide_back).setOnClickListener(view -> go(step - 1));
        dialog.setOnKeyListener((unused, key, event) -> {
            if (key != KeyEvent.KEYCODE_BACK || step == 0) {
                return false;
            }
            if (event.getAction() == KeyEvent.ACTION_UP) {
                go(step - 1);
            }
            return true;
        });
        // Who closes it does not want to see it again
        dialog.setOnDismissListener(unused -> preferences.edit().putBoolean(PREFERENCE, true).apply());
        go(0);
    }

    /**
     * Show it when the app is opened for the first time
     *
     * @param intent Who comes from a link or from another app wants to do something else first
     */
    static void showFirst(Activity activity, SharedPreferences preferences, Intent intent) {
        if (!preferences.getBoolean(PREFERENCE, false) && intent != null && Intent.ACTION_MAIN.equals(intent.getAction())) {
            show(activity, preferences);
        }
    }

    static void show(Activity activity, SharedPreferences preferences) {
        if (!activity.isFinishing() && !activity.isDestroyed()) {
            new Guide(activity, preferences).dialog.show();
        }
    }

    private void go(int wanted) {
        if (wanted < 0 || wanted >= STEPS.length) {
            dialog.dismiss();
            return;
        }
        step = wanted;
        ((ImageView) dialog.findViewById(R.id.guide_icon)).setImageResource(STEPS[step][0]);
        int scene = STEPS[step][3];
        dialog.findViewById(R.id.guide_icon).setVisibility(scene == GuideScene.NONE ? View.VISIBLE : View.GONE);
        GuideScene picture = dialog.findViewById(R.id.guide_scene);
        TextView hint = dialog.findViewById(R.id.guide_hint);
        picture.play(scene, () -> showHint(picture, hint, R.string.guide_done, R.color.guide_done));
        showHint(picture, hint, R.string.guide_try, R.color.warning);
        hint.setVisibility(picture.hasTask() ? View.VISIBLE : View.GONE);
        ((TextView) dialog.findViewById(R.id.guide_title)).setText(STEPS[step][1]);
        ((TextView) dialog.findViewById(R.id.guide_text)).setText(STEPS[step][2]);
        ((TextView) dialog.findViewById(R.id.guide_step)).setText(
                dialog.getContext().getString(R.string.guide_step, step + 1, STEPS.length));
        ((Button) dialog.findViewById(R.id.guide_back)).setText(step == 0 ? R.string.guide_skip : R.string.guide_back);
        ((Button) dialog.findViewById(R.id.guide_next)).setText(step == STEPS.length - 1 ? R.string.guide_start
                : R.string.guide_next);
        ((ScrollView) dialog.findViewById(R.id.guide_scroll)).scrollTo(0, 0);
    }

    private static void showHint(GuideScene picture, TextView hint, int text, int color) {
        hint.setText(text);
        hint.setTextColor(hint.getContext().getColor(color));
        picture.setContentDescription(picture.hasTask() ? hint.getText() : null);
    }
}
