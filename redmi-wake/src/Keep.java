package in.grabthrow.wake;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.provider.Settings;
import android.util.Log;
import java.net.InetSocketAddress;
import java.net.Socket;
/** Android switches wireless debugging off at every restart and Wi-Fi change. On Wi-Fi, when the laptop's own port is closed,
 *  this switches it on again. Android itself still asks before allowing it on a Wi-Fi network that was never approved. */
public class Keep extends JobService {
    static final int NOW = 1, OFTEN = 2, CHANGED = 3;
    static final String KEY = "adb_wifi_enabled";
    private static JobInfo.Builder job(Context c, int id) { return new JobInfo.Builder(id, new ComponentName(c, Keep.class)); }
    private static NetworkRequest wifi() { return new NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
        .removeCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED).build(); }
    static void plan(Context c) {
        JobScheduler s = c.getSystemService(JobScheduler.class);
        s.schedule(job(c, NOW).setRequiredNetwork(wifi()).build());
        if (s.getPendingJob(OFTEN) == null) s.schedule(job(c, OFTEN).setRequiredNetwork(wifi()).setPeriodic(15 * 60_000L).setPersisted(true).build());
        watch(c);
    }
    private static void watch(Context c) {
        c.getSystemService(JobScheduler.class).schedule(job(c, CHANGED).addTriggerContentUri(new JobInfo.TriggerContentUri(Settings.Global.getUriFor(KEY), 0))
            .setTriggerContentUpdateDelay(2000).setTriggerContentMaxDelay(5000).build());
    }
    private static boolean laptopPortOpen() {
        try (Socket s = new Socket()) { s.connect(new InetSocketAddress("127.0.0.1", 5555), 700); return true; } catch (Exception e) { return false; }
    }
    @Override public boolean onStartJob(JobParameters p) {
        if (p.getJobId() == CHANGED) {   // a switch-off comes with a Wi-Fi change, so let NOW wait for Wi-Fi
            getSystemService(JobScheduler.class).schedule(job(this, NOW).setRequiredNetwork(wifi()).build()); watch(this); return false;
        }
        new Thread(() -> {
            try {
                if (!laptopPortOpen() && Settings.Global.getInt(getContentResolver(), KEY, 0) == 0) {
                    Settings.Global.putInt(getContentResolver(), KEY, 1); Log.i("GrabKeep", "wireless debugging switched on");
                } else Log.i("GrabKeep", "nothing to do");
            } catch (Exception e) { Log.e("GrabKeep", "could not switch it on", e); }
            if (getSystemService(JobScheduler.class).getPendingJob(CHANGED) == null) watch(this);
            jobFinished(p, false);
        }).start();
        return true;
    }
    @Override public boolean onStopJob(JobParameters p) { return true; }
}
