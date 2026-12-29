package in.grabthrow.helper;

import static org.junit.Assert.*;
import android.text.InputType;
import org.junit.Test;

public class TypedTest {
    private static boolean takes(String text, boolean many, String about) { return Typed.takes(text, true, false, InputType.TYPE_CLASS_TEXT, many, about); }

    @Test public void boxes() {
        assertTrue(takes("milk", false, "Message"));
        assertTrue(takes("milk\neggs", true, "Message"));
        assertFalse(takes("milk\neggs", false, "Search"));
        assertTrue(takes("milk\n", false, "Search"));
        assertFalse(takes("", true, ""));
        assertFalse(takes("x".repeat(20_001), true, ""));
        assertFalse(Typed.takes("milk", false, false, 0, true, ""));
    }

    @Test public void neverSecrets() {
        assertFalse(Typed.takes("milk", true, true, 0, false, ""));
        assertFalse(Typed.takes("milk", true, false, InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD, false, ""));
        assertFalse(Typed.takes("12", true, false, InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD, false, ""));
        for (String s : new String[]{"Enter password", "UPI PIN", "CVV", "One-time code", "com.app:id/passcode"}) assertFalse(s, takes("milk", false, s));
        assertTrue(takes("milk", false, "Shipping address"));
    }

    @Test public void merging() {
        assertEquals("one milk two", Typed.merge("one  two", 4, 4, "milk"));
        assertEquals("milk", Typed.merge("old", 3, 0, "milk"));
        assertEquals("oldmilk", Typed.merge("old", -1, -1, "milk"));
    }
}
