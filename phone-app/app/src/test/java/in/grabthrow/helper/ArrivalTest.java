package in.grabthrow.helper;

import static org.junit.Assert.*;
import android.view.KeyEvent;
import java.io.*;
import java.net.*;
import java.nio.file.Files;
import java.util.*;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.*;
import org.junit.rules.TemporaryFolder;

/** What a TV takes from a phone, over a real line on this computer. */
public class ArrivalTest {
    @Rule public final TemporaryFolder folder = new TemporaryFolder();
    private final byte[] key = new byte[32];
    private final List<String> shown = Collections.synchronizedList(new ArrayList<>());
    private String why;

    private interface Sends { String to(Wire phone) throws Exception; }

    private String meet(Sends s) throws Exception {
        try (ServerSocket door = new ServerSocket(0, 1, InetAddress.getLoopbackAddress())) {
            File dir = folder.newFolder();
            Thread tv = new Thread(() -> {
                try (Wire w = Wire.reach(key, "127.0.0.1", door.getLocalPort(), () -> false)) {
                    w.patience(4000);
                    Arrival.take(w, dir, (item, files) -> {
                        StringBuilder b = new StringBuilder(item.optString("send") + " " + Arrival.address(item));
                        for (File f : files) b.append(" ").append(f.getName()).append("=").append(Files.readAllBytes(f.toPath()).length).append(f.getParentFile().equals(dir));
                        shown.add(b.toString());
                        return why;
                    });
                } catch (Exception e) { shown.add(e.getClass().getSimpleName()); }
            });
            tv.start();
            try (Socket c = door.accept()) {
                c.setSoTimeout(6000);
                return s.to(new Wire(key, c, new DataInputStream(new BufferedInputStream(c.getInputStream())), 0));
            } finally { tv.join(6000); }
        }
    }

    private static Send.What link(String url) throws Exception {
        Send.What w = new Send.What();
        w.item = new JSONObject().put("t", "item").put("send", "link").put("url", url);
        return w;
    }

    @Test public void aLinkAndAFile() throws Exception {
        assertNull(meet(w -> Send.give(w, "TV", link("https://example.com/a?t=90"))));
        assertEquals("link https://example.com/a?t=90", shown.remove(0));
        Send.What f = new Send.What();
        f.item = new JSONObject().put("t", "item").put("send", "files").put("name", "../plan.pdf");
        f.bytes = new byte[700_000];
        f.picture = new byte[]{1, 2};
        assertNull(meet(w -> Send.give(w, "TV", f)));
        assertEquals("files null 1 _plan.pdf=700000true", shown.remove(0).replace(".._", "_"));
    }

    @Test public void itSaysWhyNot() throws Exception {
        why = "A TV can't show this kind of file.";
        assertEquals("TV: " + why, meet(w -> Send.give(w, "TV", link("https://example.com/"))));
        shown.clear();
        assertEquals("TV: This can't be opened there.", meet(w -> Send.give(w, "TV", link("file:///etc/passwd"))));
        assertTrue(shown.isEmpty());
    }

    @Test public void neverMoreThanWasSaid() throws Exception {
        String end = meet(w -> {
            w.hear();
            w.send("{\"t\":\"item\",\"send\":\"files\",\"name\":\"a.png\",\"size\":10}");
            w.send("{\"t\":\"file\",\"name\":\"a.png\"}");
            w.send(Wire.DATA, new byte[11]);
            w.send("{\"t\":\"endfile\"}");
            w.send("{\"t\":\"all\"}");
            w.send("{\"t\":\"open\"}");
            return w.hear().optString("t");
        });
        assertEquals("failed", end);
        end = meet(w -> {
            w.hear();
            w.send("{\"t\":\"item\",\"send\":\"files\",\"name\":\"a.png\",\"size\":10}");
            w.send("{\"t\":\"file\",\"name\":\"a.png\"}");
            w.send(Wire.DATA, new byte[4]);
            w.send("{\"t\":\"endfile\"}");
            w.send("{\"t\":\"all\"}");
            w.send("{\"t\":\"open\"}");
            return w.hear().optString("t");
        });
        assertEquals("failed", end);
        assertTrue(shown.isEmpty());
    }

    @Test public void kindsAndTabs() throws Exception {
        assertEquals("picture", Arrival.kind("a.b.JPG"));
        assertEquals("film", Arrival.kind("Clip.mp4"));
        assertEquals("", Arrival.kind("app.apk"));
        assertEquals("", Arrival.kind("noend"));
        JSONObject tabs = new JSONObject().put("send", "tabs").put("urls", new JSONArray(List.of("https://a.example", "https://b.example"))).put("front", 7);
        assertEquals("https://b.example", Arrival.address(tabs));
        assertNull(Arrival.address(new JSONObject().put("send", "text")));
    }

    @Test public void theRemote() {
        assertEquals(1, Tv.step(KeyEvent.KEYCODE_DPAD_RIGHT));
        assertEquals(-1, Tv.step(KeyEvent.KEYCODE_DPAD_LEFT));
        assertEquals(0, Tv.step(KeyEvent.KEYCODE_BACK));
    }

    @Test public void aTvIsRemembered() throws Exception {
        Friends.One f = Friends.One.of(new JSONObject().put("id", "a").put("name", "TV").put("host", "10.0.0.2").put("port", 4000).put("key", "00").put("tv", true));
        assertTrue(Friends.One.of(f.json()).tv);
        assertFalse(Friends.One.of(new JSONObject().put("id", "a").put("name", "Phone").put("host", "10.0.0.2").put("port", 4000).put("key", "00")).tv);   // paired before there were TVs
    }
}
