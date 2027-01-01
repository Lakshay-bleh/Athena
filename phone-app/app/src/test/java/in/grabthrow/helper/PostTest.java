package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.io.*;
import java.net.*;
import java.nio.file.Files;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

/** Both halves of Post over a real line on this computer. The laptop's own half has its test in test_post.py, and tools for both together. */
public class PostTest {
    private static final byte[] KEY = new byte[32];

    /** In memory, as Downloads does it on a phone. */
    static final class Box implements Post.Room {
        final List<ByteArrayOutputStream> parts = new ArrayList<>();
        final Set<Integer> ok = new HashSet<>();
        boolean settled, cleared;
        long free = 1L << 40;
        Box(int n) { for (int i = 0; i < n; i++) parts.add(new ByteArrayOutputStream()); }
        @Override public long have(int n) { return parts.get(n).size(); }
        @Override public boolean ready(int n) { return ok.contains(n); }
        @Override public InputStream read(int n) { return new ByteArrayInputStream(parts.get(n).toByteArray()); }
        @Override public OutputStream write(int n, boolean anew) { if (anew) parts.get(n).reset(); return parts.get(n); }
        @Override public void ready(int n, boolean yes) { if (yes) ok.add(n); else parts.get(n).reset(); }
        @Override public void settle() { settled = true; }
        @Override public long free() { return free; }
        @Override public void clear() { cleared = true; }
    }

    /** The other side. cut: after so many bytes the line goes, once for each number. */
    private static final class Other implements Closeable {
        final ServerSocket door = new ServerSocket(0);
        final Box box;
        final Deque<Integer> cuts = new ArrayDeque<>();
        final List<Long> starts = Collections.synchronizedList(new ArrayList<>());
        volatile String mode = "", said;
        Other(int files, Integer... cuts) throws IOException {
            box = new Box(files);
            this.cuts.addAll(List.of(cuts));
            Thread t = new Thread(() -> { while (!door.isClosed()) try (Socket s = door.accept()) { serve(s); } catch (Exception e) { /* the next one */ } });
            t.setDaemon(true);
            t.start();
        }
        private void serve(Socket s) throws Exception {
            if (mode.equals("stranger")) return;
            if (mode.equals("old")) { s.getInputStream().readAllBytes(); return; }
            Wire w = new Wire(KEY, s, new DataInputStream(new BufferedInputStream(s.getInputStream())), 0);
            JSONObject m = w.hear();
            said = m.toString();
            w.send("{\"t\":\"wait\"}");
            if (m.has("files")) {
                int[] left = {cuts.isEmpty() ? Integer.MAX_VALUE : cuts.poll()};
                for (int i = 0; i < box.parts.size(); i++) if (!box.ready(i)) { starts.add(box.have(i)); break; }
                try {
                    Post.take(w, m.getString("id"), Post.listed(m), box, share -> { if (box.parts.stream().mapToInt(ByteArrayOutputStream::size).sum() > left[0]) w.close(); });
                } catch (Post.No e) { w.send(new JSONObject().put("t", "no").put("why", e.getMessage()).toString()); return; }
            }
            w.send("{\"t\":\"kept\"}");
        }
        Wire open() throws IOException {
            Socket s = new Socket("127.0.0.1", door.getLocalPort());
            return new Wire(KEY, s, new DataInputStream(new BufferedInputStream(s.getInputStream())), 1);
        }
        @Override public void close() throws IOException { door.close(); }
    }

    private static byte[] data(int n) { byte[] b = new byte[n]; new Random(n).nextBytes(b); return b; }
    private static Post.One one(String name, byte[] b) { return new Post.One(name, "", b.length, () -> new ByteArrayInputStream(b)); }

    @Test public void aBigFileGoesOnWhereItStopped() throws Exception {
        byte[] b = data(7_000_000), small = data(10);
        List<Double> seen = new ArrayList<>();
        try (Other o = new Other(3, 2_000_000, 5_000_000)) {
            assertNull(Post.go(o::open, new JSONObject(), "", List.of(one("film", b), one("empty", new byte[0]), one("small", small)), seen::add, () -> false, 20_000));
            assertArrayEquals(b, o.box.parts.get(0).toByteArray());
            assertArrayEquals(small, o.box.parts.get(2).toByteArray());
            assertTrue(o.box.settled);
            assertEquals(3, o.starts.size());
            assertTrue(o.starts.get(1) >= 2_000_000 && o.starts.get(2) >= 5_000_000);
        }
        assertEquals(1, seen.get(seen.size() - 1), 0);
    }

    @Test public void neverSentWhenItIsNot() throws Exception {
        try (Other o = new Other(1)) {
            o.mode = "stranger";
            assertEquals(Post.STRANGER, Post.go(o::open, new JSONObject().put("text", "milk"), "", List.of(), s -> { }, () -> false, 20_000));
            o.mode = "old";
            assertEquals(Post.OLD, Post.go(o::open, new JSONObject().put("text", "milk"), "", List.of(), s -> { }, () -> false, 60_000));
            o.mode = "";
            o.box.free = 5;
            assertEquals("The phone is full.", Post.go(o::open, new JSONObject(), "", List.of(one("a", data(9))), s -> { }, () -> false, 9_000));
        }
        assertEquals(Post.AWAY, Post.go(() -> null, new JSONObject().put("text", "milk"), "", List.of(), s -> { }, () -> false, 600));
        assertEquals("Stopped.", Post.go(() -> null, new JSONObject().put("text", "milk"), "", List.of(), s -> { }, () -> true, 600));
    }

    /** What the phone itself got wrong is said. A broken line isn't, because then it goes on. */
    @Test public void whoseFault() {
        for (Exception e : new Exception[]{new SocketException("reset"), new SocketTimeoutException(), new EOFException(), new javax.crypto.AEADBadTagException(), new IOException("closed")}) assertNull(e.toString(), Post.why(e));
        assertEquals("The phone is full.", Post.why(new IOException("write failed: ENOSPC (No space left on device)")));
        for (Exception e : new Exception[]{new FileNotFoundException(), new SecurityException(), new IllegalStateException(), new IOException("no place")}) assertTrue(Post.why(e).contains(e.getClass().getSimpleName()));
    }

    @Test public void aFileThatChanges() throws Exception {
        AtomicInteger n = new AtomicInteger();
        try (Other o = new Other(1)) {
            assertTrue(Post.go(o::open, new JSONObject(), "", List.of(new Post.One("a", "", 9, () -> new ByteArrayInputStream(data(5)))), s -> { }, () -> false, 9_000).contains("changed"));
        }
        try (Other o = new Other(1)) {
            assertTrue(Post.go(o::open, new JSONObject(), "", List.of(new Post.One("a", "", 9, () -> { n.incrementAndGet(); throw new FileNotFoundException(); })), s -> { }, () -> false, 9_000).contains("can't be read"));
            assertEquals(1, n.get());
            assertFalse(o.box.settled);
        }
    }

    @Test public void moreThanItSaid() throws Exception {
        try (ServerSocket door = new ServerSocket(0); Socket a = new Socket("127.0.0.1", door.getLocalPort()); Socket b = door.accept()) {
            Wire phone = new Wire(KEY, b, new DataInputStream(b.getInputStream()), 1), laptop = new Wire(KEY, a, new DataInputStream(a.getInputStream()), 0);
            Thread t = new Thread(() -> { try { laptop.hear(); laptop.send(Wire.DATA, new byte[9]); } catch (Exception e) { /* seen below */ } });
            t.start();
            Box box = new Box(1);
            try { Post.take(phone, "1", List.of(new Post.Coming("a", "", 5)), box, s -> { }); fail(); } catch (Post.No e) { assertTrue(box.cleared); }
            assertEquals(0, box.have(0));
            t.join();
        }
    }

    @Test public void namesLeadNowhere() throws Exception {
        assertEquals("_.._etc_passwd", Post.name("../../etc/passwd"));
        assertEquals("bashrc", Post.name(".bashrc"));
        assertEquals("From the laptop", Post.name(" .. "));
        String far = Post.name("न".repeat(300) + ".jpeg");
        assertTrue(far.endsWith(".jpeg") && far.getBytes("UTF-8").length <= 180);
        for (String bad : new String[]{"[]", "[7]", "[{\"name\":\"a\"}]", "[{\"name\":\"a\",\"size\":-1}]", "[{\"name\":\"a\",\"size\":\"9\"}]", "[{\"name\":\"a\",\"size\":1,\"in\":\"a/../..\"}]", "[{\"name\":\"a\",\"size\":99999999999999999}]"})
            try { Post.listed(new JSONObject().put("files", new JSONArray(bad))); fail(bad); } catch (Post.No e) { /* right */ }
        assertEquals("a/b", Post.listed(new JSONObject("{\"files\":[{\"name\":\"x\",\"size\":1,\"in\":\"/a//./b\"}]}")).get(0).in());
        assertTrue(Post.link("https://example.org/a?b"));
        for (String bad : new String[]{"file:///a", "intent://a", "javascript:1", "https://a b", "https://a\nb", ""}) assertFalse(bad, Post.link(bad));
    }

    /** KDE Connect is not needed any more: only what leaves its notifications alone may name it. */
    @Test public void nothingNeedsKdeConnect() throws Exception {
        File src = new File("src/main");
        assertTrue(src.isDirectory());
        List<String> found = new ArrayList<>();
        try (var all = Files.walk(src.toPath())) {
            for (var p : (Iterable<java.nio.file.Path>) all.filter(f -> f.toString().matches(".*\\.(java|xml)"))::iterator)
                if (!p.endsWith("OldWay.java") && new String(Files.readAllBytes(p), "UTF-8").toLowerCase(Locale.ROOT).matches("(?s).*kde.?connect.*")) found.add(p.toString());
        }
        assertEquals(List.of(), found);
    }
}
