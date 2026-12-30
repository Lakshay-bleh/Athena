package in.grabthrow.helper;

import static org.junit.Assert.*;
import org.junit.Test;

public class HeadsetTest {
    private final Headset.Notice notice = new Headset.Notice();

    @Test public void onlyWhileItSoundsOnTheLaptop() {
        Object line = new Object();
        assertEquals(0, notice.next(line, false));   // the hand is still on its way
        assertEquals(1, notice.next(line, true));
        assertEquals(0, notice.next(line, true));    // not again each second
        assertEquals(-1, notice.next(line, false));  // the sound is back on the phone
        assertEquals(1, notice.next(line, true));    // and on the laptop once more
        assertEquals(-1, notice.next(line, false));
        assertEquals(0, notice.next(line, false));   // the line ends after that
    }

    /** The Wi-Fi was gone for a moment: the laptop has opened a second line before the first one noticed. */
    @Test public void anOldLineLeavesItAlone() {
        Object old = new Object(), now = new Object();
        assertEquals(1, notice.next(old, true));
        assertEquals(0, notice.next(now, true));
        assertEquals(0, notice.next(old, false));
        assertEquals(-1, notice.next(now, false));
    }
}
