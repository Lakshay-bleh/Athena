package in.grabthrow.helper;

import static org.junit.Assert.*;

import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.File;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.file.Files;
import org.json.JSONObject;
import org.junit.Test;

/** Who may throw here, as far as it works without a phone. */
public class FriendsTest {
    private static final long NOW = 1_800_000_000_000L, MINUTE = 60_000;

    private static JSONObject old() throws Exception { return new JSONObject().put("id", "0123456789abcdef").put("name", "Sam").put("host", "192.168.1.7").put("port", 40001).put("key", "00ff"); }

    @Test public void nobodyIsLetInByThemselves() throws Exception {
        Friends.One f = Friends.One.of(old());   // paired before there was a question
        assertFalse(f.free);
        assertFalse(f.over(NOW));
        assertFalse(new Friends.One().free);
    }

    /** The laptop's code (meet.py) reads like a phone's, and the proof is the one worked out there. */
    @Test public void theLaptopsCodeIsUnderstood() {
        byte[] secret = new byte[32];
        for (int n = 0; n < 32; n++) secret[n] = (byte) n;
        Invite i = Invite.read("ATHENA1 192.168.1.4,10.0.0.2 40000 AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8 0123456789abcdef My+Laptop");
        assertArrayEquals(secret, i.secret);
        assertEquals("My Laptop", i.name);
        assertEquals("3755eeaadf6227280af4892f63571c41100db5e7190ad1f836d61a8dcb24ad43", Friends.hex(Invite.mac(Door.bytes("ab".repeat(32)), "athena again", secret)));
    }

    @Test public void aGuestIsGoneAfterAnHour() throws Exception {
        Friends.One f = Friends.One.of(old());
        f.guest(NOW);
        f = Friends.One.of(f.json());
        assertFalse(f.over(NOW));
        assertFalse(f.over(NOW + 59 * MINUTE));
        assertTrue(f.over(NOW + 60 * MINUTE));
        assertTrue("the clock was set back", f.over(NOW - 10 * MINUTE));
        f.guest(0);
        assertFalse(f.over(NOW + 600 * MINUTE));
    }

    @Test public void whatIsKeptReadsBack() throws Exception {
        Friends.One f = Friends.One.of(old());
        f.free = true;
        Friends.One g = Friends.One.of(new JSONObject(f.json().toString()));
        assertTrue(g.free);
        assertEquals("Sam 192.168.1.7 40001 00ff", g.name + " " + g.host + " " + g.port + " " + g.key);
    }

    @Test public void theQuestionNamesTheSiteNotTheTitle() throws Exception {
        assertEquals("evil.example", Let.what(new JSONObject().put("send", "link").put("url", "https://evil.example/login").put("label", "Your bank")));
        assertEquals("a link", Let.what(new JSONObject().put("send", "link").put("url", "javascript:alert(1)")));
        assertEquals("a_b.pdf", Let.what(new JSONObject().put("send", "files").put("name", "a/b.pdf").put("label", "x")));
        assertEquals("some text", Let.what(new JSONObject().put("send", "text").put("text", "secret words")));
        assertTrue(Let.what(new JSONObject().put("send", "app").put("label", "x".repeat(500))).length() <= 40);
    }

    @Test public void beingBlockedLooksLikeAnyOtherNo() {
        assertEquals(Let.word(Let.Said.NO), Let.word(Let.Said.BLOCK));
        for (Let.Said s : Let.Said.values()) assertFalse(Send.turned("Sam", Let.word(s)).toLowerCase().contains("block"));
    }

    /** Plays the friend's phone: takes everything, then gives this answer. */
    private static String[] give(Send.What what, String hello, String answer) throws Exception {
        byte[] key = new byte[32];
        String[] got = {"", ""};
        try (ServerSocket door = new ServerSocket(0, 1, InetAddress.getLoopbackAddress()); Socket s = new Socket(InetAddress.getLoopbackAddress(), door.getLocalPort()); Socket t = door.accept()) {
            Thread there = new Thread(() -> {
                try {
                    Wire w = new Wire(key, t, new DataInputStream(t.getInputStream()), 1);
                    ByteArrayOutputStream all = new ByteArrayOutputStream();
                    StringBuilder order = new StringBuilder();
                    w.send(hello);
                    while (true) {
                        byte[] m = w.read();
                        if (m[0] == Wire.DATA) all.write(m, 1, m.length - 1);
                        if (m[0] != Wire.JSON) continue;
                        String said = new JSONObject(new String(m, 1, m.length - 1, "UTF-8")).getString("t");
                        order.append(said).append(' ');
                        if (said.equals("open")) break;
                    }
                    got[0] = order + String.valueOf(java.util.Arrays.hashCode(all.toByteArray()));
                    w.send(answer);
                } catch (Exception e) { got[0] = e.toString(); }
            });
            there.start();
            got[1] = Send.give(new Wire(key, s, new DataInputStream(s.getInputStream()), 0), "Sam", what);
            t.close();
            there.join();
        }
        return got;
    }

    @Test public void theOthersGetTheWholeFile() throws Exception {
        byte[] all = new byte[700_001];
        new java.util.Random(4).nextBytes(all);
        File f = File.createTempFile("athena", ".pdf");
        Files.write(f.toPath(), all);
        Send.What what = new Send.What();
        what.item = new JSONObject().put("t", "item").put("send", "files").put("name", "a.pdf");
        what.file = f;
        String[] got = give(what, "{\"t\":\"ready\"}", "{\"t\":\"opened\",\"how\":\"itself\"}");
        assertTrue(f.delete());
        assertEquals("hello item hold file endfile all open " + java.util.Arrays.hashCode(all), got[0]);
        assertNull(got[1]);
        what.file = null;
        what.bytes = all;
        got = give(what, "{\"t\":\"ready\"}", "{\"t\":\"failed\",\"why\":\"No room.\"}");
        assertEquals("hello item hold file endfile all open " + java.util.Arrays.hashCode(all), got[0]);
        assertEquals("Sam: No room.", got[1]);
        assertEquals("Sam is locked.", give(what, "{\"t\":\"locked\"}", "")[1]);
    }
}
