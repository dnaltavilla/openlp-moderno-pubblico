/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.presenter;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.os.SystemClock;
import android.util.AttributeSet;
import android.view.MotionEvent;
import android.view.View;

/**
 * A short animation of the guide: a finger shows where to tap, and what happens then. The user can tap there too, and
 * the animation stays with the result. The file is the same in both apps.
 */
public final class GuideScene extends View {
    static final int NONE = 0;
    static final int CONNECT = 1;
    static final int REMEMBER = 2;
    static final int REMOTE = 3;
    static final int SHARE = 4;
    static final int LARGER = 5;
    static final int SHEET = 6;
    static final int TURN = 7;
    static final int FOLLOW = 8;

    private static final float WIDTH = 300;
    private static final float HEIGHT = 170;
    /** When the finger taps, and when the animation starts again, in seconds */
    private static final float TAP = 1.6f;
    private static final float END = 4f;
    /** Where the user has to tap in every scene */
    private static final float[][] TARGETS = {null, {60, 62}, {87, 98}, {60, 84}, {60, 128}, {81, 134}, {60, 128},
            {81, 84}, null};

    private static final int BLUE = 0xFF6EA8FF;
    private static final int DARK = 0xFF0B1220;
    private static final int GRAY = 0xFF8593A3;
    private static final int GREEN = 0xFF22C55E;
    private static final int PANEL = 0xFF1A2129;
    private static final int WHITE = 0xFFFFFFFF;

    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF rect = new RectF();
    private int scene;
    private boolean isDone;
    private long start;
    private float touchX;
    private float touchY;
    private Runnable onDone;

    public GuideScene(Context context, AttributeSet attributes) {
        super(context, attributes);
    }

    /**
     * Play an animation from the beginning
     *
     * @param wanted One of the constants
     * @param listener Called once when the user has done it
     */
    void play(int wanted, Runnable listener) {
        scene = wanted;
        onDone = listener;
        isDone = false;
        start = SystemClock.uptimeMillis();
        setClickable(hasTask());
        setVisibility(scene == NONE ? GONE : VISIBLE);
        invalidate();
    }

    boolean hasTask() {
        return TARGETS[scene] != null;
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        float density = getResources().getDisplayMetrics().density;
        int width = Math.min(MeasureSpec.getSize(widthSpec), Math.round(420 * density));
        setMeasuredDimension(width, Math.round(width * HEIGHT / WIDTH));
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        touchX = event.getX() * WIDTH / getWidth();
        touchY = event.getY() * WIDTH / getWidth();
        return super.onTouchEvent(event);
    }

    /** Also used by the screen reader, which taps in the middle of the whole picture */
    @Override
    public boolean performClick() {
        super.performClick();
        float[] target = TARGETS[scene];
        boolean isNear = target != null && Math.hypot(touchX - target[0], touchY - target[1]) < 34;
        boolean isMiddle = Math.hypot(touchX - WIDTH / 2, touchY - HEIGHT / 2) < 2 || touchX == 0 && touchY == 0;
        if (target != null && !isDone && (isNear || isMiddle)) {
            isDone = true;
            start = SystemClock.uptimeMillis();
            if (onDone != null) {
                onDone.run();
            }
            invalidate();
        }
        return true;
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        if (scene == NONE) {
            return;
        }
        float time = (SystemClock.uptimeMillis() - start) / 1000f;
        if (!isDone) {
            time %= END;
        }
        // How far the result is there, from 0 to 1
        float result = ease(isDone ? time : time - TAP);
        canvas.save();
        canvas.scale(getWidth() / WIDTH, getWidth() / WIDTH);
        drawPhone(canvas);
        drawComputer(canvas);
        drawScene(canvas, result);
        float[] target = TARGETS[scene];
        if (target != null && !isDone) {
            drawFinger(canvas, target[0], target[1], time);
        } else if (isDone) {
            drawTick(canvas, result);
        }
        canvas.restore();
        if (!isDone || time < 1) {
            postInvalidateOnAnimation();
        }
    }

    private static float ease(float time) {
        float part = Math.max(0, Math.min(1, time / 0.5f));
        return part * part * (3 - 2 * part);
    }

    private void box(Canvas canvas, float left, float top, float width, float height, int color, float radius) {
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(color);
        rect.set(left, top, left + width, top + height);
        canvas.drawRoundRect(rect, radius, radius, paint);
    }

    /** Words are only bars, so that they need no translation */
    private void words(Canvas canvas, float left, float top, float width, float height, int color) {
        box(canvas, left, top, width, height, color, height / 2);
    }

    private static int fade(int color, float part) {
        return color & 0x00FFFFFF | Math.round((color >>> 24) * part) << 24;
    }

    private void drawPhone(Canvas canvas) {
        box(canvas, 18, 6, 84, 158, GRAY, 12);
        box(canvas, 22, 14, 76, 142, PANEL, 6);
    }

    private void drawComputer(Canvas canvas) {
        box(canvas, 158, 34, 128, 82, GRAY, 6);
        box(canvas, 162, 38, 120, 74, DARK, 3);
        box(canvas, 219, 116, 6, 12, GRAY, 0);
        box(canvas, 198, 128, 48, 5, GRAY, 2);
    }

    private void drawVerse(Canvas canvas, float part) {
        float[] widths = {72, 92, 60, 82};
        for (int line = 0; line < widths.length; line++) {
            words(canvas, 222 - widths[line] / 2, 50 + line * 14, widths[line], 6, fade(WHITE, part));
        }
    }

    private void drawRows(Canvas canvas, int selected) {
        for (int row = 0; row < 5; row++) {
            if (row == selected) {
                box(canvas, 25, 29 + row * 22, 70, 18, 0xFF2B62AD, 4);
            }
            words(canvas, 31, 35 + row * 22, 36 + row * 17 % 24, 5, row == selected ? WHITE : GRAY);
        }
    }

    private void drawScene(Canvas canvas, float result) {
        switch (scene) {
            case CONNECT:
                for (int row = 0; row < 2; row++) {
                    box(canvas, 27, 46 + row * 36, 66, 30, row == 0 && result > 0 ? 0xFF2B62AD : 0xFF2A333E, 5);
                    box(canvas, 33, 54 + row * 36, 16, 11, WHITE, 2);
                    words(canvas, 55, 58 + row * 36, 30 - row * 8, 5, WHITE);
                }
                for (int dot = 0; dot < 5; dot++) {
                    boolean isOn = result * 5 > dot;
                    box(canvas, 107 + dot * 10, 72, 6, 6, isOn ? GREEN : GRAY, 3);
                }
                words(canvas, 192, 72, 60, 6, fade(GREEN, result));
                break;
            case REMEMBER:
                words(canvas, 31, 30, 40, 5, GRAY);
                box(canvas, 29, 38, 62, 16, 0xFF2A333E, 4);
                box(canvas, 29, 60, 62, 16, 0xFF2A333E, 4);
                for (int dot = 0; dot < 5; dot++) {
                    box(canvas, 34 + dot * 8, 66, 4, 4, WHITE, 2);
                }
                words(canvas, 29, 96, 38, 5, WHITE);
                box(canvas, 74, 91, 26 - 6, 14, result > 0.5 ? GREEN : GRAY, 7);
                box(canvas, 76 + 6 * result, 93, 10, 10, WHITE, 5);
                box(canvas, 29, 122, 62, 20, 0xFF2B62AD, 5);
                words(canvas, 45, 130, 30, 5, WHITE);
                drawVerse(canvas, 1);
                break;
            case REMOTE:
                drawRows(canvas, result > 0 ? 2 : -1);
                drawVerse(canvas, result);
                break;
            case SHARE:
                box(canvas, 32, 24, 56, 38, 0xFFE08A00, 4);
                paint.setColor(0xFFFDE68A);
                canvas.drawCircle(74, 36, 6, paint);
                words(canvas, 32, 72, 56, 5, GRAY);
                words(canvas, 32, 84, 40, 5, GRAY);
                box(canvas, 30, 117, 60, 22, result > 0 ? GREEN : 0xFF2B62AD, 6);
                words(canvas, 44, 125, 32, 6, WHITE);
                box(canvas, 162, 38, 120, 74, fade(0xFFE08A00, result), 3);
                paint.setColor(fade(0xFFFDE68A, result));
                canvas.drawCircle(252, 60, 11, paint);
                break;
            case LARGER:
                drawVerse(canvas, 1);
                drawText(canvas, 4 + 4 * result, 1);
                box(canvas, 27, 124, 32, 20, 0xFF2A333E, 5);
                box(canvas, 65, 124, 32, 20, 0xFF2B62AD, 5);
                letters(canvas, "A\u2212", 43, 138);
                letters(canvas, "A+", 81, 138);
                break;
            case FOLLOW:
                drawVerse(canvas, result);
                drawText(canvas, 5, result);
                break;
            case SHEET:
                box(canvas, 32, 24, 56, 84, fade(WHITE, 0.15f + 0.85f * result), 2);
                drawStaves(canvas, 0, result);
                box(canvas, 30, 117, 60, 22, 0xFF2B62AD, 6);
                letters(canvas, "PDF +", 60, 132);
                drawVerse(canvas, 1);
                break;
            case TURN:
                box(canvas, 28, 24, 64, 118, WHITE, 2);
                canvas.save();
                canvas.clipRect(28, 24, 92, 142);
                drawStaves(canvas, -64 * result, 1);
                drawStaves(canvas, 64 - 64 * result, 1);
                canvas.restore();
                words(canvas, 52, 147, 6, 5, result < 0.5 ? BLUE : GRAY);
                words(canvas, 62, 147, 6, 5, result < 0.5 ? GRAY : BLUE);
                drawVerse(canvas, 1);
                break;
            default:
        }
    }

    private void drawText(Canvas canvas, float size, float part) {
        float[] widths = {44, 58, 36, 52};
        for (int line = 0; line < widths.length; line++) {
            words(canvas, 28, 28 + line * (12 + size), Math.min(66, widths[line] * (0.6f + size / 13)), size,
                    fade(WHITE, part));
        }
    }

    private void drawStaves(Canvas canvas, float move, float part) {
        paint.setStrokeWidth(0.8f);
        for (int staff = 0; staff < 3; staff++) {
            float top = 34 + staff * 25;
            paint.setColor(fade(0xFF4B5563, part));
            for (int line = 0; line < 4; line++) {
                canvas.drawLine(37 + move, top + line * 4, 84 + move, top + line * 4, paint);
            }
            paint.setColor(fade(DARK, part));
            for (int note = 0; note < 4; note++) {
                float noteTop = top + (note * 7 + staff * 5 + (move < 0 ? 3 : 0)) % 12;
                canvas.drawCircle(43 + move + note * 11, noteTop, 2.4f, paint);
            }
        }
    }

    private void letters(Canvas canvas, String text, float x, float y) {
        paint.setColor(WHITE);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTextSize(11);
        canvas.drawText(text, x, y, paint);
    }

    private void drawFinger(Canvas canvas, float x, float y, float time) {
        // The ring shows where to tap all the time
        float pulse = time * 1.25f % 1;
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(2.5f);
        paint.setColor(fade(0xFFFFD27A, 1 - pulse));
        canvas.drawCircle(x, y, 9 + 13 * pulse, paint);
        paint.setStyle(Paint.Style.FILL);
        float away = 1 - ease(time - TAP + 0.8f) + ease(time - TAP - 0.4f);
        float fingerX = x + 34 * away;
        float fingerY = y + 26 * away;
        boolean isPressed = Math.abs(time - TAP) < 0.15f;
        paint.setColor(fade(0xFFFFD27A, isPressed ? 1 : 0.8f));
        canvas.drawCircle(fingerX, fingerY, isPressed ? 7 : 9, paint);
        paint.setColor(WHITE);
        canvas.drawCircle(fingerX, fingerY, 4, paint);
    }

    private void drawTick(Canvas canvas, float result) {
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(fade(GREEN, result));
        canvas.drawCircle(130, 26, 14 * result, paint);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(3);
        paint.setColor(fade(WHITE, result));
        canvas.drawLine(123, 26, 128, 31, paint);
        canvas.drawLine(128, 31, 137, 21, paint);
        paint.setStyle(Paint.Style.FILL);
    }
}
