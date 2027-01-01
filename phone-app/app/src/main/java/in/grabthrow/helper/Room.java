package in.grabthrow.helper;

import android.content.Context;
import android.content.res.Configuration;

/** How much room a screen has: a phone upright or on its side, a tablet, an unfolded one. In dp of the window, so half a screen counts as half. */
final class Room {
    private Room() { }

    /** The longest line anybody likes to read, and the same for two columns. */
    static final int LINE = 640, BOTH = 1080;

    /** Whether two columns fit. Large letters need more room. */
    static boolean two(float wide, float letters) { return wide / letters >= LINE; }

    /** A phone on its side: things go next to each other, because below each other there is no room. */
    static boolean flat(float wide, float tall) { return tall < 480 && wide > 1.3f * tall; }

    /** What stays free on each side, so that nothing gets wider than most. */
    static float side(float wide, float most) { return Math.max(0, (wide - most) / 2); }

    /** The largest square next to or above the words that belong to it, for a code or a camera picture. */
    static float square(float wide, float tall) { return Math.max(120, Math.min(480, flat(wide, tall) ? Math.min(tall - 96, wide / 2 - 40) : Math.min(wide - 60, tall / 2))); }

    private static Configuration now(Context c) { return c.getResources().getConfiguration(); }
    static boolean two(Context c) { return two(now(c).screenWidthDp, now(c).fontScale); }
    static boolean flat(Context c) { return flat(now(c).screenWidthDp, now(c).screenHeightDp); }
    /** In pixels, like everything below here. */
    static int side(Context c, int most) { return px(c, side(now(c).screenWidthDp, most)); }
    static int square(Context c) { return px(c, square(now(c).screenWidthDp, now(c).screenHeightDp)); }
    static int px(Context c, float dp) { return Math.round(dp * c.getResources().getDisplayMetrics().density); }
}
