package in.grabthrow.helper;

import static org.junit.Assert.*;

import java.io.DataInputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.Arrays;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

/** From phone to phone, as far as it works without a phone. */
public class PhonesTest {
    private static final Thing.Videos NONE = (t, w, a, l, m) -> "https://www.youtube.com/results?search_query=x";
    private static final double STEP = 1 / 30.;

    private static JSONObject said(String... kv) throws Exception {
        JSONObject j = new JSONObject().put("app", "com.example.app").put("label", "Example");
        for (int i = 0; i < kv.length; i += 2) j.put(kv[i], kv[i + 1]);
        return j;
    }

    private static JSONObject item(JSONObject what) throws Exception { return Thing.safe(Thing.of(what, new JSONObject(), NONE)); }

    private static String stays(JSONObject what) throws Exception {
        try {
            Thing.of(what, new JSONObject(), NONE);
            return null;
        } catch (Thing.Stays e) {
            return e.getMessage();
        }
    }

    @Test public void whatWasCopied() throws Exception {
        assertEquals("milk, eggs", item(said("copied", "text", "text", "milk, eggs")).getString("text"));
        assertEquals("https://example.com/a", item(said("copied", "text", "text", " https://example.com/a ")).getString("url"));
        JSONObject cat = item(said("copied", "file", "file", "cat.png").put("size", 9));
        assertEquals("files", cat.getString("send"));
        assertEquals("cat.png", cat.getString("name"));
        assertNotNull(stays(said("copied", "file")));
    }

    // the hand

    /** Plays seconds of what both phones see, and says who has the hand at the end. */
    private static int play(Judge j, double[] t, Object... parts) {
        int who = -1;
        for (int p = 0; p < parts.length; p += 5) {
            for (int i = 0; i < (double) parts[p + 4] / STEP; i++) {
                t[0] += STEP;
                j.feed(0, Judge.shape((String) parts[p]), (double) parts[p + 1], t[0], .5);
                j.feed(1, Judge.shape((String) parts[p + 2]), (double) parts[p + 3], t[0], .5);
                who = j.owner(t[0]);
            }
        }
        return who;
    }

    @Test public void theHandMovesToTheOtherPhone() {
        Judge j = new Judge();
        double[] t = {100};
        play(j, t, "open", .15, "none", 0., .5, "fist", .15, "none", 0., .5);
        assertEquals(1, j.grab(0, t[0]));
        j.begin(0);
        assertEquals(1, play(j, t, "none", 0., "fist", .15, .6));
        assertTrue(j.holds(1, t[0]));
        play(j, t, "none", 0., "open", .2, .4);
        assertTrue(j.opened(1, t[0]));
    }

    @Test public void thePhoneThatSeesItBetterGrabs() {
        Judge j = new Judge();
        double[] t = {100};
        play(j, t, "fist", .06, "fist", .16, .5);
        assertEquals(-1, j.grab(0, t[0]));
        assertEquals(1, j.grab(1, t[0]));
    }

    @Test public void aShortGapOrAnEqualViewDoesNotMoveIt() {
        Judge j = new Judge();
        double[] t = {100};
        play(j, t, "fist", .15, "fist", .02, 1.);
        j.begin(0);
        assertEquals(0, play(j, t, "none", 0., "fist", .02, 1.));
        assertEquals(0, play(j, t, "fist", .15, "fist", .16, 1.));
    }

    @Test public void aFistThatFlickersOpenDoesNotLetGo() {
        Judge j = new Judge();
        double[] t = {100};
        play(j, t, "fist", .15, "none", 0., 1., "open", .15, "none", 0., .1);
        assertFalse(j.opened(0, t[0]));
    }

    // what goes across

    @Test public void eachKindOfThing() throws Exception {
        assertEquals("https://example.com/a?b=1", item(said("url", "example.com/a?b=1")).getString("url"));
        assertEquals("https://example.com/post/7", item(said("url", "www.example.com", "link", "https://example.com/post/7")).getString("url"));
        assertEquals("com.example.app", item(said()).getString("app"));
        assertEquals("files", item(said("file", "a.pdf").put("size", 5)).getString("send"));
        assertEquals("hello", item(said("paper", "text", "text", "hello")).getString("text"));
        assertEquals("https://meet.google.com/abc-defg-hij", item(said("meeting", "abc-defg-hij").put("call", true)).getString("url"));
    }

    @Test public void aChatGoesByNameAndFingerprintsOnly() throws Exception {
        JSONObject c = new JSONObject().put("name", "Asha").put("seen", new JSONArray().put("0123456789abcdef").put("not one")).put("id", "123@s.whatsapp.net");
        JSONObject i = item(said("title", "Asha").put("chat", c));
        assertEquals("app", i.getString("send"));
        assertEquals("Asha", i.getJSONObject("chat").getString("name"));
        assertEquals(1, i.getJSONObject("chat").getJSONArray("seen").length());
        assertFalse(i.getJSONObject("chat").has("id"));
    }

    @Test public void aPrivateAppSaysOnlyItsName() throws Exception {
        JSONObject i = item(said("url", "https://bank.example.com/me", "title", "Balance").put("private", true));
        assertEquals("app", i.getString("send"));
        assertFalse(i.toString().contains("Balance") || i.toString().contains("bank"));
    }

    @Test public void whatStays() throws Exception {
        assertNotNull(stays(said().put("home", true)));
        assertNotNull(stays(said().put("call", true)));
        assertNotNull(stays(said("lost", "gone")));
        assertNotNull(stays(said("paper", "none")));
        assertNull(stays(said()));
    }

    @Test public void theVeryVideo() throws Exception {
        String page = "<script>var ytInitialData = {\"a\":[" + video("abcdefghijk", "Other title", "Maker", "3:00") + "," + video("bbbbbbbbbbb", "My film", "Copycat", "3:00") + "," + video("ccccccccccc", "My film", "Maker", "3:00") + "]};</script>";
        List<String[]> v = Thing.videos(page);
        assertEquals(3, v.size());
        assertEquals("ccccccccccc", Thing.same(v, "My film", "Maker", 180, false));
        assertNull(Thing.same(v, "My film", "Nobody", 180, false));
        assertEquals("bbbbbbbbbbb", Thing.same(v, "My Film", "Nobody", 180, true));
        assertTrue(Thing.videos("nothing").isEmpty());
    }

    private static String video(String id, String title, String who, String clock) {
        return "{\"videoRenderer\":{\"videoId\":\"" + id + "\",\"title\":{\"runs\":[{\"text\":\"" + title + "\"}]},\"ownerText\":{\"runs\":[{\"text\":\"" + who + "\"}]},\"lengthText\":{\"simpleText\":\"" + clock + "\"}}}";
    }

    // what arrives

    @Test public void strangeThingsAreNotOpened() throws Exception {
        for (String u : new String[]{"javascript:alert(1)", "intent://x#Intent;end", "athena:notes/a/1/Cute", "file:///sdcard/a", "content://a/b", "https://", "https://a b", "http://user:pass@example.com/", ""})
            assertNull(u, Thing.safe(new JSONObject().put("send", "link").put("url", u)));
        for (String a : new String[]{"", "nodots", "com.a/.B", "com.a b", "../x.y"}) assertNull(a, Thing.safe(new JSONObject().put("send", "app").put("app", a)));
        assertNull(Thing.safe(new JSONObject().put("send", "files").put("size", -1)));
        assertNull(Thing.safe(new JSONObject().put("send", "shell")));
    }

    @Test public void fileNamesStayInTheirFolder() {
        assertEquals("_.._etc_passwd", Thing.name("../../etc/passwd"));
        assertEquals("hidden", Thing.name(".hidden"));
        assertEquals("File", Thing.name(".."));
        assertTrue(Thing.name("x".repeat(300) + ".pdf").length() <= 120);
        assertTrue(Thing.name("x".repeat(300) + ".pdf").endsWith(".pdf"));
    }

    // the code and the line

    private static Invite invite() {
        Invite i = new Invite();
        i.hosts.add("192.168.1.7");
        i.port = 40001;
        i.secret = new byte[32];
        Arrays.fill(i.secret, (byte) 7);
        i.id = "0123456789abcdef";
        i.name = "Asha's phone + 1";
        return i;
    }

    @Test public void theCodeReadsBack() {
        Invite i = invite(), o = Invite.read(i.text());
        assertEquals(i.hosts, o.hosts);
        assertEquals(i.port, o.port);
        assertEquals(i.name, o.name);
        assertArrayEquals(i.secret, o.secret);
        assertArrayEquals(i.lasting("fedcba9876543210"), o.lasting("fedcba9876543210"));
        assertFalse(Arrays.equals(i.secret, i.lasting("fedcba9876543210")));
    }

    @Test public void thePictureOfTheCodeReadsBack() throws Exception {
        String text = invite().text();
        var m = new com.google.zxing.qrcode.QRCodeWriter().encode(text, com.google.zxing.BarcodeFormat.QR_CODE, 640, 640);
        int[] dots = new int[640 * 640];
        for (int i = 0; i < dots.length; i++) dots[i] = m.get(i % 640, i / 640) ? 0xFF303030 : 0xFFD0D0D0;   // as pale as a camera sees it
        assertEquals(text, Pairing.read(640, 640, dots));
    }

    @Test public void otherCodesAreRefused() {
        String good = invite().text();
        for (String s : new String[]{null, "", "https://example.com", good.replace("192.168.1.7", "8.8.8.8"), good.replace("192.168.1.7", "evil.example.com"), good.replace("40001", "80"), good.replace("0123456789abcdef", "xyz"), good + " more"}) assertNull(s, Invite.read(s));
    }

    @Test public void theCodeSaysWhatShowsIt() {
        Invite i = invite();
        assertEquals("", Invite.read(i.text()).kind);   // an older Athena, or a TV
        i.kind = "phone";
        Invite o = Invite.read(i.text());
        assertEquals("phone", o.kind);
        assertEquals(i.hosts, o.hosts);
        assertEquals("laptop", Invite.read(i.text().replace("phone,", "laptop,")).kind);
    }

    /** The same numbers stand in tests/test_meet.py. */
    @Test public void theCodeForTypingIsTheLaptops() throws Exception {
        byte[] b = {(byte) 192, (byte) 168, 1, 7, (byte) 0x9c, 0x41, 1, 2, 3, 4, 5, 6, 7, 8};
        assertEquals("R2M021WW840G40R40M30E22R", Invite.letters(b));
        assertEquals("6d621b931d193395ed86a52b43c6b2e1d3cc377297aa97f8c2d1e6b369b9826c", Friends.hex(Invite.stretched("R2M021WW840G40R40M30E22R")));
        Invite i = invite();
        i.typed();
        assertTrue(i.shown(), i.shown().matches("([0-9A-Z]{4}-){5}[0-9A-Z]{4}"));
        assertArrayEquals(Invite.stretched(i.letters), Invite.read(i.text()).secret);   // the picture holds the same secret
        assertEquals("R2M021WW840G40R40M30E22R".substring(0, 9), i.letters.substring(0, 9));   // the same place
    }

    @Test public void otherCodesAreExplained() {
        for (String[] s : new String[][]{{"WIFI:T:ADB;S:x;;", "Wi-Fi"}, {"https://example.com", "web address"}, {"ATHENA2 x", "newer"}, {"ATHENA1 10.0.0.2", "isn't whole"}, {"890123", "isn't a code from Athena"}})
            assertTrue(s[0], Invite.wrong(s[0]).contains(s[1]));
    }

    private static Laptops.One laptop(String id, String key) { return new Laptops.One(id, key, 5000, "desk.local", "192.168.1.9"); }

    @Test public void aLaptopFromBeforeTheListStays() {
        Laptops.One old = laptop("", "aa"), two = laptop("22", "bb");
        assertEquals(List.of(old), Laptops.joined(List.of(), old));
        assertEquals(List.of(two, old), Laptops.joined(List.of(old), two));
        assertEquals(List.of(old, two), Laptops.joined(List.of(two, old), old));
        assertEquals(List.of(two, old), Laptops.joined(List.of(old, two), laptop("", "bb")));   // a throw tells no number
        assertEquals(List.of(laptop("22", "cc"), old), Laptops.joined(List.of(two, old), laptop("22", "cc")));   // the same laptop with a new key
        assertEquals("desk", old.called());
    }

    @Test public void onlyAKnownKeyIsHeard() throws Exception {
        byte[] a = new byte[32], b = new byte[32], c = new byte[32];
        b[0] = 1;
        c[0] = 2;
        assertEquals("1 hello back", talk(List.of(a, b), b));
        assertNull(talk(List.of(a, b), c));
    }

    private static String talk(List<byte[]> known, byte[] key) throws Exception {
        try (ServerSocket door = new ServerSocket(0, 1, InetAddress.getLoopbackAddress()); Socket s = new Socket(InetAddress.getLoopbackAddress(), door.getLocalPort()); Socket t = door.accept()) {
            Wire w = new Wire(key, s, new DataInputStream(s.getInputStream()), 0);
            w.send("{\"t\":\"hello\"}");
            Wire there;
            try {
                there = Wire.first(known, t, new DataInputStream(t.getInputStream()), 1);
            } catch (java.io.IOException e) {
                return null;
            }
            String said = there.hear().getString("t");
            there.send("{\"t\":\"back\"}");
            return there.which + " " + said + " " + w.hear().getString("t");
        }
    }
}
