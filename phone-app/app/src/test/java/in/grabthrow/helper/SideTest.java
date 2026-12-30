package in.grabthrow.helper;

import static org.junit.Assert.*;
import org.junit.Test;

public class SideTest {
    @Test public void privateApps() {
        for (String[] a : new String[][]{{"com.snapwork.hdfc", "HDFC Bank"}, {"in.org.npci.upiapp", "BHIM"}, {"com.google.android.apps.authenticator2", "Authenticator"}, {"net.one97.paytm", "Paytm Wallet"}, {"x.y", "Netbanking"}}) assertTrue(a[1], News.secret(a[0], a[1]));
        for (String[] a : new String[][]{{"com.whatsapp", "WhatsApp"}, {"com.google.android.gm", "Gmail"}, {"com.slack", "Slack"}, {"com.spotify.music", "Spotify"}}) assertFalse(a[1], News.secret(a[0], a[1]));
    }

    @Test public void copyButtons() {
        for (String s : new String[]{"Copy", "Copy link", "cut", "COPY TEXT"}) assertTrue(s, Board.Button.copies(s));
        for (String s : new String[]{"", "Copyright", "Copy of my notes", "Paste", "Make a copy of this file"}) assertFalse(s, Board.Button.copies(s));
    }
}
