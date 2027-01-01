package in.grabthrow.helper;

import android.content.Context;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Finds a paired phone again when the router gave it another address. It says only a made-up number and a port, and only on this Wi-Fi. */
final class Near {
    private static final String TYPE = "_athena._tcp.";
    private static NsdManager.RegistrationListener shown;
    private static NsdManager nsd;

    static synchronized void show(Context c) {
        if (shown != null || Line.port() == 0 || Friends.all(c).isEmpty() && !Door.known(c)) return;
        NsdServiceInfo i = new NsdServiceInfo();
        i.setServiceName(Friends.me(c));
        i.setServiceType(TYPE);
        i.setPort(Line.port());
        shown = new NsdManager.RegistrationListener() {
            @Override public void onServiceRegistered(NsdServiceInfo n) { }
            @Override public void onRegistrationFailed(NsdServiceInfo n, int why) { android.util.Log.w(Catch.TAG, "not shown " + why); }
            @Override public void onServiceUnregistered(NsdServiceInfo n) { }
            @Override public void onUnregistrationFailed(NsdServiceInfo n, int why) { }
        };
        try {
            nsd = c.getSystemService(NsdManager.class);
            nsd.registerService(i, NsdManager.PROTOCOL_DNS_SD, shown);
        } catch (RuntimeException e) {
            shown = null;
        }
    }

    static synchronized void hide() {
        if (shown == null) return;
        try {
            nsd.unregisterService(shown);
        } catch (IllegalArgumentException e) { /* it never was */ }
        shown = null;
    }

    /** {address, port}, or null. */
    @SuppressWarnings("deprecation") static Object[] find(Context c, String id, int patience) {
        NsdManager n = c.getSystemService(NsdManager.class);
        CountDownLatch done = new CountDownLatch(1);
        Object[][] got = {null};
        NsdManager.DiscoveryListener look = new NsdManager.DiscoveryListener() {
            @Override public void onServiceFound(NsdServiceInfo i) {
                if (!i.getServiceName().startsWith(id)) return;   // Android may add a number behind it
                n.resolveService(i, new NsdManager.ResolveListener() {
                    @Override public void onServiceResolved(NsdServiceInfo r) {
                        String host = r.getHost() == null ? "" : r.getHost().getHostAddress();
                        if (Invite.address(host)) {
                            got[0] = new Object[]{host, r.getPort()};
                            done.countDown();
                        }
                    }
                    @Override public void onResolveFailed(NsdServiceInfo r, int why) { }
                });
            }
            @Override public void onServiceLost(NsdServiceInfo i) { }
            @Override public void onDiscoveryStarted(String t) { }
            @Override public void onDiscoveryStopped(String t) { }
            @Override public void onStartDiscoveryFailed(String t, int why) { done.countDown(); }
            @Override public void onStopDiscoveryFailed(String t, int why) { }
        };
        try {
            n.discoverServices(TYPE, NsdManager.PROTOCOL_DNS_SD, look);
            done.await(patience, TimeUnit.MILLISECONDS);
            n.stopServiceDiscovery(look);
        } catch (InterruptedException | RuntimeException e) {
            android.util.Log.w(Catch.TAG, "find " + e.getClass().getSimpleName());
        }
        return got[0];
    }
}
