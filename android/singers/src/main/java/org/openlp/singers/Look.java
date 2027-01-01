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
import android.content.SharedPreferences;
import android.content.res.Configuration;

/** Dark or light, as the singer wants it. It does not depend on the device, as a stage is often dark. */
final class Look {
    private static final String IS_LIGHT = "light";

    private Look() {
    }

    private static SharedPreferences getPreferences(Context context) {
        return context.getSharedPreferences("look", Context.MODE_PRIVATE);
    }

    static boolean isLight(Context context) {
        return getPreferences(context).getBoolean(IS_LIGHT, false);
    }

    static void setLight(Context context, boolean isLight) {
        getPreferences(context).edit().putBoolean(IS_LIGHT, isLight).apply();
    }

    /** What an activity needs for its colors: the light ones are in values-notnight */
    static Context apply(Context context) {
        Configuration configuration = new Configuration();
        // Only what is set here is another one than on the device
        configuration.fontScale = 0;
        configuration.uiMode = isLight(context) ? Configuration.UI_MODE_NIGHT_NO : Configuration.UI_MODE_NIGHT_YES;
        return context.createConfigurationContext(configuration);
    }
}
