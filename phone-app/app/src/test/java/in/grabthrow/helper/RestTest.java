package in.grabthrow.helper;

import static org.junit.Assert.*;

import org.junit.Test;

/** For which apps Athena rests, and that waking it leaves others alone. */
public class RestTest {
    @Test public void banksByTheirNames() {
        for (String s : new String[]{"HDFC Bank", "Google Pay", "BHIM UPI", "Some Wallet", "U.S. Bank", "City Banking", "ACME Payments"}) assertTrue(s, Rest.money(false, s));
        for (String s : new String[]{"Google Play Store", "Banksy Art", "Display", "WhatsApp", "", null}) assertFalse(String.valueOf(s), Rest.money(false, s));
        assertTrue(Rest.money(true, "CRED"));
    }

    @Test public void wakingLeavesTheOthersOn() {
        assertEquals("me/.A", Rest.with(null, "me/.A"));
        assertEquals("me/.A", Rest.with("", "me/.A"));
        assertEquals("x/.B:me/.A", Rest.with("x/.B", "me/.A"));
        assertEquals("x/.B:me/.A", Rest.with("x/.B:me/.A", "me/.A"));
    }
}
