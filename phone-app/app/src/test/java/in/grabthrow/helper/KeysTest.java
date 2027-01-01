package in.grabthrow.helper;

import static org.junit.Assert.*;
import org.junit.Test;

public class KeysTest {
    private static String after(String old, int from, int to, String typed, String key) {
        Keys.Change c = Keys.change(old, from, to, typed, key);
        return c == null ? null : c.text.substring(0, c.at) + "|" + c.text.substring(c.at);
    }

    @Test public void lettersAndKeys() {
        assertEquals("mi|lk", after("mlk", 1, 1, "i", ""));
        assertEquals("a|d", after("abcd", 3, 1, null, "BackSpace"));   // what is marked goes, whichever way it was marked
        assertEquals("tea|", after("coffee", 0, 6, "tea", ""));
        assertEquals("|bc", after("abc", 1, 1, null, "BackSpace"));
        assertEquals("|abc", after("abc", 0, 0, null, "BackSpace"));
        assertEquals("ab|", after("abc", 2, 2, null, "Delete"));
        assertEquals("abc|", after("abc", 3, 3, null, "Delete"));
        assertEquals("a\n|b", after("ab", 1, 1, null, "Return"));
        assertEquals("abcx|", after("abc", -1, -1, "x", ""));   // a box that doesn't tell where the cursor is
        assertNull(after("abc", 1, 1, null, "Up"));
    }

    @Test public void anEmojiIsOneStep() {
        assertEquals("a|", after("a😀", 3, 3, null, "BackSpace"));
        assertEquals("|😀", after("😀", 2, 2, null, "Left"));
        assertEquals("😀|b", after("😀b", 0, 0, null, "Right"));
    }

    @Test public void lines() {
        assertEquals("one\n|two\nsix", after("one\ntwo\nsix", 6, 6, null, "Home"));
        assertEquals("one\ntwo|\nsix", after("one\ntwo\nsix", 5, 5, null, "End"));
        assertEquals("|one", after("one", 0, 0, null, "Home"));
    }

    @Test public void clickHoldAndDrag() {
        Keys.Finger f = new Keys.Finger();
        f.down(100, 100, 0, 10);
        f.move(104, 101, 20);   // a hand is never quite still
        Keys.Stroke k = f.up(104, 101, 90);
        assertEquals(1, k.way.size());
        assertEquals(100, k.way.get(0)[0], 0);
        assertTrue(k.ms < 100);

        f.down(100, 100, 0, 10);
        assertNotNull(f.held(f.turn));
        assertNull(f.up(100, 100, 900));   // it was pressed already

        f.down(100, 100, 0, 10);
        int first = f.turn;
        f.up(100, 100, 50);
        f.down(100, 100, 200, 10);
        assertNull(f.held(first));   // two quick clicks are no long press

        f.down(100, 500, 0, 10);
        f.move(100, 400, 50);
        assertNull(f.held(f.turn));
        k = f.up(100, 300, 220);
        assertEquals(220, k.ms);
        assertEquals(300, k.way.get(k.way.size() - 1)[1], 0);
        assertNull(f.up(1, 1, 300));
    }

    @Test public void theWheelSwipes() {
        Keys.Stroke k = Keys.wheel(500, 1000, 0, 1, 1000, 2000, 50);
        assertEquals(1000, k.way.get(0)[1], .1);
        assertEquals(860, k.way.get(1)[1], .1);   // the wheel down, the finger up
        assertNull(Keys.wheel(500, 1000, 0, .1f, 1000, 2000, 50));
        for (float y : new float[]{0, 1000, 1999}) for (float turns : new float[]{-30, 30}) {
            k = Keys.wheel(500, y, 0, turns, 1000, 2000, 50);
            assertEquals(800, Math.abs(k.way.get(0)[1] - k.way.get(1)[1]), 1);
            for (float[] at : k.way) assertTrue(at[1] >= 199 && at[1] <= 1761);   // the edges belong to Android
        }
        k = Keys.wheel(500, 1000, 2, .5f, 1000, 2000, 50);
        assertEquals(1000, k.way.get(1)[1], 0);
        assertTrue(k.way.get(1)[0] < 500);
    }
}
