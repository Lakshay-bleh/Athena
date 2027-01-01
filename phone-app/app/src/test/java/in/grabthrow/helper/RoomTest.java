package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import org.junit.Test;

public class RoomTest {
    /** Width and height in dp: a small phone, a usual one, a folded and an unfolded one, a tablet, half a tablet. */
    private static final float[][] SCREENS = {{320, 569}, {411, 914}, {344, 882}, {673, 841}, {800, 1280}, {640, 800}};

    @Test public void columns() {
        assertFalse(Room.two(411, 1));
        assertTrue(Room.two(914, 1));      // the same phone on its side
        assertTrue(Room.two(673, 1));      // unfolded
        assertFalse(Room.two(673, 1.5f));  // with large letters one column reads better
        assertTrue(Room.two(1280, 1.5f));
    }

    @Test public void onlyAPhoneIsFlat() {
        assertTrue(Room.flat(914, 411));
        assertFalse(Room.flat(411, 914));
        assertFalse(Room.flat(1280, 800));
        assertFalse(Room.flat(841, 673));
        assertFalse(Room.flat(400, 380));   // the lower half of a split screen
    }

    /** Whichever way it is held, nothing is wider than its screen or than a good line, and the code can be seen whole. */
    @Test public void bothWays() {
        for (float[] s : SCREENS) for (float[] now : new float[][]{s, {s[1], s[0]}}) {
            float wide = now[0], tall = now[1], q = Room.square(wide, tall);
            for (int most : new int[]{Room.LINE, Room.BOTH}) {
                float in = wide - 2 * Room.side(wide, most);
                assertTrue(in <= wide && in <= most && (in == wide || in == most));
            }
            assertTrue(wide + "x" + tall + ": " + q, q >= 120 && q <= wide - 44 && q <= tall - 16 && q <= 480);
            if (Room.flat(wide, tall)) assertTrue("no room for the words", wide - q - 66 >= 180);
        }
    }

    /** A turn must not throw a screen away that holds something: each one says that it lays itself out anew. */
    @Test public void nothingStartsAgain() throws Exception {
        String m = new String(Files.readAllBytes(Paths.get("src/main/AndroidManifest.xml")), StandardCharsets.UTF_8);
        for (String name : new String[]{"Main", "Setup", "Capture", "Catch", "Pairing", "Notes", "News", "Throws", "Talk", "Film"}) {
            int at = m.indexOf("<activity android:name=\"." + name + "\"");
            String tag = m.substring(at, m.indexOf('>', at));
            for (String turn : new String[]{"orientation", "screenSize", "screenLayout", "smallestScreenSize"}) assertTrue(name + " " + turn, tag.matches("(?s).*configChanges=\"[^\"]*\\b" + turn + "\\b.*"));
        }
    }
}
