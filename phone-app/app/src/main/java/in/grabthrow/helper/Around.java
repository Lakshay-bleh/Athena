package in.grabthrow.helper;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.RouteInfo;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.net.*;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

/** Where the laptop, or a friend's phone, is when it isn't where it was: on another Wi-Fi, on a hotspot, with a new address.
 * Here places are only guessed. Who is there shows with the key, as always. */
final class Around {
    private Around() { }

    /** A network this phone is in. gate: who gives it out, or "" when that is this phone itself. */
    record Net(String mine, int bits, String gate, Network at) { }

    private static final int MDNS = 5353, REST = 10_000;
    private static String tired = "";   // the networks in which nobody was found
    private static long until;

    static List<Net> nets(Context c) {
        List<Net> l = new ArrayList<>();
        Set<String> known = new HashSet<>();
        try {
            ConnectivityManager m = c.getSystemService(ConnectivityManager.class);
            for (Network n : m.getAllNetworks()) {
                LinkProperties p = m.getLinkProperties(n);
                if (p == null || p.getInterfaceName() == null) continue;
                known.add(p.getInterfaceName());
                if (Friends.far(p.getInterfaceName())) continue;
                String gate = "";
                for (RouteInfo r : p.getRoutes()) if (r.isDefaultRoute() && r.getGateway() instanceof Inet4Address g && Invite.address(g.getHostAddress())) gate = g.getHostAddress();
                for (LinkAddress a : p.getLinkAddresses()) if (a.getAddress() instanceof Inet4Address) l.add(new Net(a.getAddress().getHostAddress(), a.getPrefixLength(), gate, n));
            }
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {   // a network Android doesn't list is this phone's own hotspot
                if (!n.isUp() || n.isLoopback() || known.contains(n.getName()) || Friends.far(n.getName())) continue;
                for (InterfaceAddress a : n.getInterfaceAddresses()) if (a.getAddress() instanceof Inet4Address && Invite.address(a.getAddress().getHostAddress())) l.add(new Net(a.getAddress().getHostAddress(), a.getNetworkPrefixLength(), "", null));
            }
        } catch (IOException | RuntimeException e) {
            android.util.Log.w(Catch.TAG, "nets " + e.getClass().getSimpleName());
        }
        return l;
    }

    /** A socket that goes out where this address is. Without the internet, Android sends everything over mobile data, and the laptop next to you would be out of reach. */
    static Socket socket(InetAddress to) throws IOException {
        Socket s = new Socket();
        lead(s, to);
        return s;
    }

    static void lead(Socket s, InetAddress to) throws IOException {
        if (Athena.on == null) return;
        for (Net n : nets(Athena.on)) if (n.at != null && within(to.getHostAddress(), n)) try {
            n.at.bindSocket(s);
            return;
        } catch (IOException e) {   // mobile data can have the same addresses as the Wi-Fi, and apps are kept out of it while the Wi-Fi is there
            android.util.Log.i(Catch.TAG, "not this network");
        }
    }

    /** One place after the other, the likely ones first. A guess is made only when it is its turn, because it takes a moment. */
    static Iterable<String> laptop(Context c) {
        SharedPreferences n = c.getSharedPreferences("door", Context.MODE_PRIVATE);
        String host = n.getString("host", ""), name = n.getString("name", "");
        int port = n.getInt("port", 0);
        return () -> each(List.of(() -> host, () -> rested(c, l -> {
            String gate = first(gates(l), port, 700);
            return gate != null ? gate : named(l, name, 900);
        }, false), () -> name, () -> rested(c, l -> first(guests(l), port, 500), true)));
    }

    /** A friend that doesn't announce itself: whoever gives out the network, or is on this phone's hotspot. */
    static String friend(Context c, int port) {
        List<Net> l = nets(c);
        String gate = first(gates(l), port, 700);
        return gate != null ? gate : first(guests(l), port, 500);
    }

    private interface Search { String in(List<Net> l); }

    /** After a search for nothing it rests a little, unless this phone has changed its network. */
    private static String rested(Context c, Search how, boolean last) {
        List<Net> l = nets(c);
        StringBuilder is = new StringBuilder();
        for (Net n : l) is.append(n.mine).append(' ').append(n.gate).append(' ');
        synchronized (Around.class) { if (tired.contentEquals(is) && System.nanoTime() / 1_000_000 < until) return ""; }
        String found = how.in(l);
        if (found == null && last) synchronized (Around.class) {
            tired = is.toString();
            until = System.nanoTime() / 1_000_000 + REST;
        }
        return found;
    }

    /** Every place once, and only when it is asked for. */
    static Iterator<String> each(List<Callable<String>> guesses) {
        Iterator<Callable<String>> all = guesses.iterator();
        Set<String> had = new HashSet<>(Set.of(""));
        return new Iterator<>() {
            private String next;
            @Override public boolean hasNext() {
                while (next == null && all.hasNext()) try {
                    String s = all.next().call();
                    if (s != null && had.add(s)) next = s;
                } catch (Exception e) {
                    android.util.Log.w(Catch.TAG, "around " + e.getClass().getSimpleName());
                }
                return next != null;
            }
            @Override public String next() {
                if (!hasNext()) throw new NoSuchElementException();
                String s = next;
                next = null;
                return s;
            }
        };
    }

    static List<String> gates(List<Net> l) {
        List<String> all = new ArrayList<>();
        for (Net n : l) if (!n.gate.isEmpty() && !n.gate.equals(n.mine) && !all.contains(n.gate)) all.add(n.gate);
        return all;
    }

    /** Everybody who can be on this phone's own hotspot. In other people's networks nobody is asked. */
    static List<String> guests(List<Net> l) {
        List<String> all = new ArrayList<>();
        for (Net n : l) if (n.gate.isEmpty() && n.at == null) {
            int me = number(n.mine), bits = Math.max(24, n.bits), base = me & -1 << 32 - bits;
            for (int i = 1; i < (1 << 32 - bits) - 1; i++) if (base + i != me) all.add(text(base + i));
        }
        return all;
    }

    static boolean within(String host, Net n) {
        if (!Invite.address(host) || n.bits < 1 || n.bits > 32) return false;
        return number(host) >> 32 - n.bits == number(n.mine) >> 32 - n.bits;
    }

    private static int number(String a) {
        int n = 0;
        for (String p : a.split("\\.")) n = n << 8 | Integer.parseInt(p);
        return n;
    }

    private static String text(int n) { return (n >>> 24) + "." + (n >> 16 & 255) + "." + (n >> 8 & 255) + "." + (n & 255); }

    /** Who opens this port first and speaks first, as Athena's door does. All are asked at once. */
    static String first(List<String> hosts, int port, int patience) {
        if (hosts.isEmpty() || port < 1) return null;
        ExecutorService many = Executors.newFixedThreadPool(Math.min(64, hosts.size()));
        CompletionService<String> done = new ExecutorCompletionService<>(many);
        for (String h : hosts) done.submit(() -> knock(h, port, patience) ? h : null);
        try {
            for (int i = 0; i < hosts.size(); i++) {
                String h = done.take().get();
                if (h != null) return h;
            }
        } catch (InterruptedException | ExecutionException e) {
            android.util.Log.w(Catch.TAG, "around " + e.getClass().getSimpleName());
        } finally {
            many.shutdownNow();
        }
        return null;
    }

    private static boolean knock(String host, int port, int patience) {
        try {
            InetAddress a = InetAddress.getByName(host);
            try (Socket s = socket(a)) {
                s.connect(new InetSocketAddress(a, port), patience);
                s.setSoTimeout(patience);
                new DataInputStream(s.getInputStream()).readFully(new byte[16]);
                return true;
            }
        } catch (IOException e) {
            return false;
        }
    }

    // The laptop's own name, asked by hand: not every Android looks it up, and none does on its hotspot

    static String named(List<Net> l, String name, int patience) {
        if (!name.endsWith(".local") || l.isEmpty()) return null;
        ExecutorService many = Executors.newFixedThreadPool(Math.min(8, l.size()));
        CompletionService<String> done = new ExecutorCompletionService<>(many);
        for (Net n : l) done.submit(() -> ask(n, name, new InetSocketAddress("224.0.0.251", MDNS), patience));
        try {
            for (int i = 0; i < l.size(); i++) {
                String h = done.take().get();
                if (h != null) return h;
            }
        } catch (InterruptedException | ExecutionException e) {
            android.util.Log.w(Catch.TAG, "named " + e.getClass().getSimpleName());
        } finally {
            many.shutdownNow();
        }
        return null;
    }

    /** Asked twice, because a Wi-Fi may lose what goes to everybody. */
    static String ask(Net n, String name, InetSocketAddress to, int patience) {
        try (MulticastSocket s = new MulticastSocket(new InetSocketAddress(n.mine, 0))) {
            if (n.at != null) n.at.bindSocket(s);
            NetworkInterface face = NetworkInterface.getByInetAddress(InetAddress.getByName(n.mine));
            if (face != null && to.getAddress().isMulticastAddress()) s.setNetworkInterface(face);
            byte[] q = question(name, ByteBuffer.wrap(Friends.fresh(2)).getShort()), got = new byte[1500];
            for (int turn = 0; turn < 2; turn++) {
                s.send(new DatagramPacket(q, q.length, to));
                long end = System.nanoTime() + patience * 500_000L;
                for (int left; (left = (int) ((end - System.nanoTime()) / 1_000_000)) > 0; ) {
                    s.setSoTimeout(left);
                    DatagramPacket p = new DatagramPacket(got, got.length);
                    try { s.receive(p); } catch (SocketTimeoutException e) { break; }
                    String a = answer(got, p.getLength(), q, name);
                    if (a != null) return a;
                }
            }
        } catch (IOException e) {
            android.util.Log.i(Catch.TAG, "ask " + e.getClass().getSimpleName());
        }
        return null;
    }

    static byte[] question(String name, short id) {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        b.write(id >> 8);
        b.write(id);
        for (int i : new int[]{0, 0, 0, 1, 0, 0, 0, 0, 0, 0}) b.write(i);
        for (String part : name.split("\\.")) {
            byte[] p = part.getBytes(StandardCharsets.UTF_8);
            b.write(p.length);
            b.write(p, 0, p.length);
        }
        for (int i : new int[]{0, 0, 1, 0, 1}) b.write(i);   // the end, an address, the internet
        return b.toByteArray();
    }

    /** The address in this answer, or null when it is about something else or broken. */
    static String answer(byte[] got, int size, byte[] asked, String name) {
        try {
            ByteBuffer b = ByteBuffer.wrap(got, 0, size);
            if (b.getShort() != ByteBuffer.wrap(asked).getShort() || b.getShort() >= 0) return null;   // below zero: the bit that says it is an answer
            int questions = b.getShort(), answers = b.getShort();
            b.getInt();
            for (int i = 0; i < questions; i++) {
                name(b);
                b.getInt();
            }
            for (int i = 0; i < answers; i++) {
                String of = name(b);
                int type = b.getShort(), kind = b.getShort() & 0x7fff;
                b.getInt();
                int long_ = b.getShort() & 0xffff;
                if (type == 1 && kind == 1 && long_ == 4) {
                    String a = text(b.getInt());
                    if (of.equalsIgnoreCase(name) && Invite.address(a)) return a;
                } else b.position(b.position() + long_);
            }
        } catch (RuntimeException e) { /* broken */ }
        return null;
    }

    /** A name in such a message. It may go on at an earlier place. */
    private static String name(ByteBuffer b) {
        StringBuilder s = new StringBuilder();
        int back = -1;
        for (int jumps = 0; jumps < 20; ) {
            int n = b.get() & 255;
            if (n == 0) break;
            if (n >= 192) {
                int to = (n & 63) << 8 | b.get() & 255;
                if (back < 0) back = b.position();
                b.position(to);
                jumps++;
                continue;
            }
            byte[] p = new byte[n];
            b.get(p);
            if (s.length() > 0) s.append('.');
            s.append(new String(p, StandardCharsets.UTF_8));
        }
        if (back >= 0) b.position(back);
        return s.toString();
    }
}
