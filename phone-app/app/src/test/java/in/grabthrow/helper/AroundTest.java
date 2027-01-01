package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.net.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.Test;

/** All addresses are made up; whatever is really asked is on this computer. */
public class AroundTest {
    private static Around.Net net(String mine, int bits, String gate) { return new Around.Net(mine, bits, gate, null); }

    @Test public void whoGivesOutTheNetwork() {
        assertEquals(List.of("10.42.0.1", "192.168.1.1"), Around.gates(List.of(net("10.42.0.77", 24, "10.42.0.1"), net("192.168.1.9", 24, "192.168.1.1"), net("192.168.1.10", 24, "192.168.1.1"), net("10.1.4.1", 24, ""))));
    }

    @Test public void everybodyOnThisHotspot() {
        List<String> all = Around.guests(List.of(net("10.193.4.1", 24, ""), net("192.168.1.9", 24, "192.168.1.1")));
        assertEquals(253, all.size());
        assertTrue(all.contains("10.193.4.2") && all.contains("10.193.4.254"));
        assertFalse(all.contains("10.193.4.1") || all.contains("10.193.4.0") || all.contains("10.193.4.255"));
        assertEquals(253, Around.guests(List.of(net("172.20.200.1", 16, ""))).size());   // never a whole large network
        assertEquals(List.of("192.168.43.2"), Around.guests(List.of(net("192.168.43.1", 30, ""))));
    }

    @Test public void theNetworkAnAddressIsIn() {
        assertTrue(Around.within("192.168.1.200", net("192.168.1.9", 24, "")));
        assertFalse(Around.within("192.168.2.200", net("192.168.1.9", 24, "")));
        assertTrue(Around.within("172.20.9.9", net("172.20.3.4", 16, "")));
        assertFalse(Around.within("10.0.0.2", net("10.0.0.1", 32, "")));
        assertFalse(Around.within("93.184.216.34", net("93.184.216.30", 24, "")));   // not a home at all
    }

    /** What was found by looking is asked for only when the known places gave nothing, and no place twice. */
    @Test public void onePlaceAfterTheOther() {
        AtomicInteger looked = new AtomicInteger();
        Iterator<String> i = Around.each(List.of(() -> "192.168.1.5", () -> { looked.incrementAndGet(); return "192.168.1.5"; }, () -> "", () -> null, () -> "laptop.local"));
        assertTrue(i.hasNext());
        assertEquals("192.168.1.5", i.next());
        assertEquals(0, looked.get());
        assertEquals("laptop.local", i.next());
        assertEquals(1, looked.get());
        assertFalse(i.hasNext());
    }

    /** Whoever only opens the port but says nothing isn't the laptop. */
    @Test public void whoeverSpeaksFirst() throws Exception {
        try (ServerSocket mute = new ServerSocket(0, 5, InetAddress.getByName("127.0.0.2")); ServerSocket door = new ServerSocket(mute.getLocalPort(), 5, InetAddress.getByName("127.0.0.3"))) {
            Thread t = new Thread(() -> { try { while (true) door.accept().getOutputStream().write(new byte[16]); } catch (Exception e) { /* over */ } });
            t.setDaemon(true);
            t.start();
            assertEquals("127.0.0.3", Around.first(List.of("127.0.0.2", "127.0.0.3", "127.0.0.4"), door.getLocalPort(), 400));
            assertNull(Around.first(List.of("127.0.0.2", "127.0.0.4"), door.getLocalPort(), 200));
            assertNull(Around.first(List.of(), door.getLocalPort(), 200));
        }
    }

    private static byte[] reply(byte[] q, String name, int... address) {
        byte[] n = Around.question(name, (short) 0), r = new byte[q.length + 12 + address.length];
        System.arraycopy(q, 0, r, 0, q.length);
        r[2] = (byte) 0x84;
        r[7] = 1;   // one answer; its name is the one in the question, at 12
        int at = q.length;
        for (int b : new int[]{0xc0, 12, 0, 1, 0x80, 1, 0, 0, 0, 10, 0, address.length}) r[at++] = (byte) b;
        for (int b : address) r[at++] = (byte) b;
        assertEquals(n.length, q.length);
        return r;
    }

    @Test public void theAnswerToItsName() {
        String name = "laptop.local";
        byte[] q = Around.question(name, (short) 0x9234), r = reply(q, name, 10, 42, 0, 1);
        assertEquals("10.42.0.1", Around.answer(r, r.length, q, name));
        assertEquals("10.42.0.1", Around.answer(r, r.length, q, "Laptop.local"));
        assertNull(Around.answer(r, r.length, q, "tablet.local"));
        assertNull(Around.answer(r, r.length, Around.question(name, (short) 7), name));   // to somebody else's question
        assertNull(Around.answer(q, q.length, q, name));   // the question itself
        byte[] far = reply(q, name, 93, 184, 216, 34), odd = reply(q, name, 10, 42);
        assertNull(Around.answer(far, far.length, q, name));
        assertNull(Around.answer(odd, odd.length, q, name));
        for (int n = 0; n < r.length; n++) assertNull(Around.answer(r, n, q, name));   // cut off anywhere
        byte[] loop = r.clone();
        loop[q.length + 1] = (byte) q.length;   // a name that leads to itself
        assertNull(Around.answer(loop, loop.length, q, name));
    }

    /** Asked and answered over a real socket; the first question gets lost. */
    @Test public void askedTwice() throws Exception {
        try (DatagramSocket there = new DatagramSocket(0, InetAddress.getByName("127.0.0.1"))) {
            Thread t = new Thread(() -> { try {
                DatagramPacket p = new DatagramPacket(new byte[500], 500);
                there.receive(p);
                p.setLength(500);
                there.receive(p);
                byte[] q = Arrays.copyOf(p.getData(), p.getLength()), r = reply(q, "laptop.local", 192, 168, 7, 7);
                there.send(new DatagramPacket(r, r.length, p.getSocketAddress()));
            } catch (Exception e) { /* over */ } });
            t.setDaemon(true);
            t.start();
            assertEquals("192.168.7.7", Around.ask(net("127.0.0.1", 8, ""), "laptop.local", new InetSocketAddress("127.0.0.1", there.getLocalPort()), 800));
            assertNull(Around.ask(net("127.0.0.1", 8, ""), "laptop.local", new InetSocketAddress("127.0.0.1", there.getLocalPort()), 100));
        }
    }
}
