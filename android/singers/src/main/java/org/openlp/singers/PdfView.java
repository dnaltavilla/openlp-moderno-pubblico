/*
 * OpenLP - Open Source Lyrics Projection
 * Copyright (c) 2008 OpenLP Developers
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
 * License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
 * version. It is distributed WITHOUT ANY WARRANTY. See <https://www.gnu.org/licenses/>.
 */
package org.openlp.singers;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.pdf.PdfRenderer;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.util.AttributeSet;
import android.util.Log;
import android.util.LruCache;
import android.view.GestureDetector;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;
import android.widget.OverScroller;

import java.io.File;
import java.io.IOException;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Shows a PDF: the pages are one below the other, as wide as the screen, and two fingers make them bigger.
 *
 * Each page is painted once in a normal size. When it is bigger, the visible part is painted again on top of it as soon
 * as the fingers rest, so that also small notes are sharp.
 */
public class PdfView extends View {
    interface Listener {
        void onFailed();
    }

    private static final float MAX_ZOOM = 6;
    private static final float TAP_ZOOM = 2.5f;
    private static final int MAX_PIXELS = 4_000_000;
    private static final int REST = 120;

    /** A PDF can only be used by one thread */
    private final ExecutorService painter = Executors.newSingleThreadExecutor();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
    private final RectF place = new RectF();
    private final Set<Integer> waiting = new HashSet<>();
    private final LruCache<Integer, Bitmap> pages = new LruCache<Integer, Bitmap>(
            (int) (Runtime.getRuntime().maxMemory() / 1024 / 5)) {
        @Override
        protected int sizeOf(Integer key, Bitmap value) {
            return value.getByteCount() / 1024;
        }
    };
    private final OverScroller scroller;
    private final GestureDetector gestures;
    private final ScaleGestureDetector pinch;
    private final int gap;
    private final Runnable sharpen = this::paintSharp;
    private Listener listener;

    // Only used by the painter
    private ParcelFileDescriptor descriptor;
    private PdfRenderer renderer;

    /** Changes with each file and each width, so that nothing old is shown */
    private volatile int generation;
    private File file;
    /** Height divided by width of each page */
    private float[] shapes = new float[0];
    private float zoom = 1;
    private float left;
    private float top;
    private Bitmap sharp;
    private float sharpZoom;
    private float sharpLeft;
    private float sharpTop;

    public PdfView(Context context, AttributeSet attributes) {
        super(context, attributes);
        setFocusable(true);
        setFocusableInTouchMode(true);
        gap = Math.round(8 * getResources().getDisplayMetrics().density);
        scroller = new OverScroller(context);
        gestures = new GestureDetector(context, new GestureDetector.SimpleOnGestureListener() {
            @Override
            public boolean onDown(MotionEvent event) {
                scroller.forceFinished(true);
                return true;
            }

            @Override
            public boolean onScroll(MotionEvent first, MotionEvent event, float x, float y) {
                moveTo(left + x, top + y);
                return true;
            }

            @Override
            public boolean onFling(MotionEvent first, MotionEvent event, float x, float y) {
                scroller.fling(Math.round(left), Math.round(top), Math.round(-x), Math.round(-y), 0,
                        Math.round(getMaxLeft()), 0, Math.round(getMaxTop()));
                postInvalidateOnAnimation();
                return true;
            }

            @Override
            public boolean onDoubleTap(MotionEvent event) {
                zoomTo(zoom > 1.01f ? 1 : TAP_ZOOM, event.getX(), event.getY());
                return true;
            }
        });
        pinch = new ScaleGestureDetector(context, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override
            public boolean onScale(ScaleGestureDetector detector) {
                zoomTo(zoom * detector.getScaleFactor(), detector.getFocusX(), detector.getFocusY());
                return true;
            }
        });
    }

    void setListener(Listener listener) {
        this.listener = listener;
    }

    /** Show a file, or nothing. The same file stays where it is. */
    void show(File newFile) {
        if (newFile == null ? file == null : newFile.equals(file)) {
            return;
        }
        file = newFile;
        shapes = new float[0];
        zoom = 1;
        left = 0;
        top = 0;
        forget();
        invalidate();
        int now = generation;
        painter.execute(() -> {
            close();
            if (newFile == null || now != generation) {
                return;
            }
            float[] found = null;
            try {
                descriptor = ParcelFileDescriptor.open(newFile, ParcelFileDescriptor.MODE_READ_ONLY);
                renderer = new PdfRenderer(descriptor);
                found = new float[renderer.getPageCount()];
                for (int number = 0; number < found.length; number++) {
                    try (PdfRenderer.Page page = renderer.openPage(number)) {
                        found[number] = (float) page.getHeight() / Math.max(1, page.getWidth());
                    }
                }
            } catch (IOException | RuntimeException error) {
                Log.w("OpenLP", "The PDF can not be shown", error);
                close();
            }
            float[] result = found;
            handler.post(() -> {
                if (newFile != file) {
                    return;
                }
                if (result == null) {
                    file = null;
                    if (listener != null) {
                        listener.onFailed();
                    }
                    return;
                }
                shapes = result;
                invalidate();
            });
        });
    }

    /** Go up or down by nearly a screen, for a pedal or a keyboard */
    void turn(boolean forward) {
        scroller.forceFinished(true);
        float target = Math.max(0, Math.min(getMaxTop(), top + (forward ? .9f : -.9f) * getHeight()));
        scroller.startScroll(Math.round(left), Math.round(top), 0, Math.round(target - top), 200);
        postInvalidateOnAnimation();
    }

    /** Nothing can be shown any more */
    void release() {
        file = null;
        forget();
        painter.execute(this::close);
        painter.shutdown();
    }

    private void close() {
        try {
            if (renderer != null) {
                renderer.close();
            }
            if (descriptor != null) {
                descriptor.close();
            }
        } catch (IOException | RuntimeException error) {
            Log.w("OpenLP", "Not closed", error);
        }
        renderer = null;
        descriptor = null;
    }

    private void forget() {
        generation++;
        scroller.forceFinished(true);
        handler.removeCallbacks(sharpen);
        waiting.clear();
        pages.evictAll();
        sharp = null;
    }

    // ---- Where things are ----

    private float getPageHeight(int number) {
        return shapes[number] * getWidth() * zoom;
    }

    private float getMaxLeft() {
        return getWidth() * (zoom - 1);
    }

    private float getMaxTop() {
        float height = 0;
        for (int number = 0; number < shapes.length; number++) {
            height += getPageHeight(number) + gap * zoom;
        }
        return Math.max(0, height - getHeight());
    }

    private void moveTo(float newLeft, float newTop) {
        left = Math.max(0, Math.min(getMaxLeft(), newLeft));
        top = Math.max(0, Math.min(getMaxTop(), newTop));
        handler.removeCallbacks(sharpen);
        handler.postDelayed(sharpen, REST);
        invalidate();
    }

    /** What is under the fingers stays there */
    private void zoomTo(float newZoom, float x, float y) {
        float limited = Math.max(1, Math.min(MAX_ZOOM, newZoom));
        float factor = limited / zoom;
        zoom = limited;
        moveTo((left + x) * factor - x, (top + y) * factor - y);
    }

    @Override
    protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
        super.onSizeChanged(width, height, oldWidth, oldHeight);
        if (width == 0 || height == 0) {
            return;
        }
        if (oldWidth > 0 && width != oldWidth) {
            // The device has been turned
            top *= (float) width / oldWidth;
            left *= (float) width / oldWidth;
            forget();
        }
        moveTo(left, top);
    }

    @Override
    public void computeScroll() {
        if (scroller.computeScrollOffset()) {
            moveTo(scroller.getCurrX(), scroller.getCurrY());
        }
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        pinch.onTouchEvent(event);
        if (!pinch.isInProgress()) {
            gestures.onTouchEvent(event);
        }
        if (event.getActionMasked() == MotionEvent.ACTION_UP) {
            performClick();
        }
        return true;
    }

    @Override
    public boolean performClick() {
        return super.performClick();
    }

    // ---- Painting ----

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        float y = -top;
        boolean needsSharp = false;
        for (int number = 0; number < shapes.length && y < getHeight(); number++) {
            float height = getPageHeight(number);
            if (y + height > 0) {
                place.set(-left, y, -left + getWidth() * zoom, y + height);
                paint.setColor(Color.WHITE);
                canvas.drawRect(place, paint);
                Bitmap page = pages.get(number);
                if (page == null) {
                    paintPage(number);
                } else {
                    canvas.drawBitmap(page, null, place, paint);
                    needsSharp |= page.getWidth() * 1.05f < place.width();
                }
            }
            y += height + gap * zoom;
        }
        if (needsSharp && sharp != null) {
            float factor = zoom / sharpZoom;
            place.set(sharpLeft * factor - left, sharpTop * factor - top,
                    (sharpLeft + getWidth()) * factor - left, (sharpTop + getHeight()) * factor - top);
            canvas.drawBitmap(sharp, null, place, paint);
        }
    }

    private void paintPage(int number) {
        if (!waiting.add(number) || getWidth() == 0) {
            return;
        }
        int now = generation;
        float shape = shapes[number];
        // A very long page is not painted in full size at once, as it would need too much memory
        int width = Math.max(1, (int) Math.min(getWidth(), Math.sqrt(MAX_PIXELS / Math.max(shape, .01f))));
        int height = Math.max(1, Math.round(width * shape));
        run(now, () -> {
            Bitmap bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
            bitmap.eraseColor(Color.WHITE);
            try (PdfRenderer.Page page = renderer.openPage(number)) {
                page.render(bitmap, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
            }
            return bitmap;
        }, bitmap -> {
            waiting.remove(number);
            if (bitmap != null) {
                pages.put(number, bitmap);
                handler.removeCallbacks(sharpen);
                handler.postDelayed(sharpen, REST);
            }
        });
    }

    private void paintSharp() {
        int width = getWidth();
        int height = getHeight();
        if (shapes.length == 0 || width == 0 || height == 0) {
            return;
        }
        boolean needsSharp = false;
        for (Bitmap page : pages.snapshot().values()) {
            needsSharp |= page.getWidth() * 1.05f < width * zoom;
        }
        if (!needsSharp || (sharp != null && sharpZoom == zoom && sharpLeft == left && sharpTop == top)) {
            return;
        }
        float wantedZoom = zoom;
        float wantedLeft = left;
        float wantedTop = top;
        float[] heights = shapes;
        run(generation, () -> {
            Bitmap bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(bitmap);
            Paint white = new Paint();
            white.setColor(Color.WHITE);
            float y = -wantedTop;
            for (int number = 0; number < heights.length && y < height; number++) {
                float pageHeight = heights[number] * width * wantedZoom;
                if (y + pageHeight > 0) {
                    canvas.drawRect(-wantedLeft, y, width * wantedZoom - wantedLeft, y + pageHeight, white);
                    try (PdfRenderer.Page page = renderer.openPage(number)) {
                        Matrix matrix = new Matrix();
                        matrix.setScale(width * wantedZoom / page.getWidth(), pageHeight / page.getHeight());
                        matrix.postTranslate(-wantedLeft, y);
                        page.render(bitmap, null, matrix, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
                    }
                }
                y += pageHeight + gap * wantedZoom;
            }
            return bitmap;
        }, bitmap -> {
            if (bitmap != null && zoom == wantedZoom && left == wantedLeft && top == wantedTop) {
                sharp = bitmap;
                sharpZoom = wantedZoom;
                sharpLeft = wantedLeft;
                sharpTop = wantedTop;
            }
        });
    }

    private interface Painting {
        Bitmap paint();
    }

    private interface Painted {
        void onPainted(Bitmap bitmap);
    }

    private void run(int now, Painting painting, Painted painted) {
        painter.execute(() -> {
            if (now != generation || renderer == null) {
                return;
            }
            Bitmap bitmap = null;
            try {
                bitmap = painting.paint();
            } catch (RuntimeException | OutOfMemoryError error) {
                Log.w("OpenLP", "Not painted", error);
            }
            Bitmap result = bitmap;
            handler.post(() -> {
                if (now == generation) {
                    painted.onPainted(result);
                    if (result != null) {
                        invalidate();
                    }
                }
            });
        });
    }
}
