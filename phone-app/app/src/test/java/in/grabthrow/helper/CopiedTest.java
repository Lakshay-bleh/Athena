package in.grabthrow.helper;

import static org.junit.Assert.*;
import org.junit.Test;

public class CopiedTest {
    private static final long NOW = 1_000_000;

    private static boolean meant(int copied, int since) {
        return Copied.meant(NOW - copied * 1000L, NOW, NOW - since * 1000L, 0);
    }

    @Test public void justCopied() {
        assertTrue(meant(2, 60));
        assertTrue(meant(19, 60));
        assertFalse(meant(21, 60));
    }

    @Test public void anotherAppByAccident() {
        assertTrue(meant(10, 3));
    }

    @Test public void movedOnToAnotherApp() {
        assertFalse(meant(15, 8));
    }

    @Test public void onceOnly() {
        assertFalse(Copied.meant(NOW - 2000, NOW, 0, NOW - 2000));
        assertFalse(Copied.meant(0, NOW, 0, 0));
    }
}
