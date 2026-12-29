package in.grabthrow.helper;

import android.content.AttributionSource;
import android.content.Context;
import android.content.ContextWrapper;
import android.media.AudioAttributes;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.media.AudioTrack;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.Looper;
import java.io.FileDescriptor;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;

/**
 * The sound of the running call, both ways, for the laptop. Not part of the app itself: the laptop starts it over Wireless debugging, which you allow once.
 * Android has this for calls that go on at another device. It works for every app that makes calls, and none of them has to know.
 * Says "here" and a new line first, then the other person's voice comes out; what goes in is heard instead of this phone's microphone.
 */
public final class Bridge {
    private static final class Shell extends ContextWrapper {
        Shell(Context c) { super(c); }
        @Override public String getPackageName() { return "com.android.shell"; }
        @Override public String getOpPackageName() { return "com.android.shell"; }
        @Override public Context getApplicationContext() { return this; }
        @Override public AttributionSource getAttributionSource() { return new AttributionSource.Builder(2000).setPackageName("com.android.shell").build(); }
        @Override public int getDeviceId() { return 0; }
    }

    public static void main(String[] a) {
        OutputStream out = new FileOutputStream(FileDescriptor.out);
        try {
            run(a.length > 0 ? Integer.parseInt(a[0]) : 48000, a.length > 1 && a[1].equals("here"), out);
        } catch (Throwable e) {
            e.printStackTrace();
            say(out, "refused");
        }
        Runtime.getRuntime().halt(1);
    }

    private static void say(OutputStream out, String word) {
        try { out.write((word + "\n").getBytes()); out.flush(); } catch (java.io.IOException e) { /* nobody listens */ }
    }

    /** here: the call is the laptop's, and this phone is its microphone and loudspeaker. Android's own echo canceller works on both, as in any call. */
    private static void run(int rate, boolean here, OutputStream out) throws Exception {
        Looper.prepareMainLooper();
        AudioManager sound = sound();
        if (here ? sound.getMode() != AudioManager.MODE_NORMAL : sound.getMode() != AudioManager.MODE_IN_COMMUNICATION) {
            say(out, here ? "busy" : "no call");
            Runtime.getRuntime().halt(2);
        }
        AudioRecord voice = here ? ear(rate) : (AudioRecord) AudioManager.class.getMethod("getCallDownlinkExtractionAudioRecord", AudioFormat.class).invoke(sound, form(rate, AudioFormat.CHANNEL_IN_MONO));
        AudioTrack mine = here ? mouth(rate) : (AudioTrack) AudioManager.class.getMethod("getCallUplinkInjectionAudioTrack", AudioFormat.class).invoke(sound, form(rate, AudioFormat.CHANNEL_OUT_MONO));
        mine.setBufferSizeInFrames(rate / 25);
        if (here) loud(sound);
        voice.startRecording();
        mine.play();
        if (voice.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING || mine.getPlayState() != AudioTrack.PLAYSTATE_PLAYING) throw new IllegalStateException("no sound");
        say(out, "here");

        thread(() -> {
            byte[] b = new byte[rate / 50];
            while (true) {
                int n = voice.read(b, 0, b.length);
                if (n < 0) return;
                out.write(b, 0, n);
            }
        });
        thread(() -> {
            InputStream in = new FileInputStream(FileDescriptor.in);
            byte[] b = new byte[rate / 50];
            int have = 0, late = 0;
            while (true) {
                late = in.available() > rate / 10 ? late + 1 : 0;   // more than a twentieth of a second is waiting
                if (late > 30) {   // and it stays so: skip it, or your voice is late until the call ends
                    byte[] old = new byte[in.available() / 2 * 2 - rate / 25];
                    for (int k = 0, m; k < old.length; k += m) if ((m = in.read(old, k, old.length - k)) < 0) return;
                    late = 0;
                }
                int n = in.read(b, have, b.length - have);
                if (n < 0) return;
                have += n;
                int whole = have / 2 * 2;
                if (whole > 0 && mine.write(b, 0, whole) < 0) return;
                if (have > whole) b[0] = b[whole];
                have -= whole;
            }
        });
        while (here) Thread.sleep(60000);   // until the laptop closes the line
        for (int quiet = 0; quiet < 4; Thread.sleep(250)) quiet = sound.getMode() == AudioManager.MODE_NORMAL ? quiet + 1 : 0;   // the app hung up
        Runtime.getRuntime().halt(0);
    }

    private static AudioRecord ear(int rate) {
        AudioRecord.Builder b = new AudioRecord.Builder().setAudioSource(MediaRecorder.AudioSource.VOICE_COMMUNICATION).setAudioFormat(form(rate, AudioFormat.CHANNEL_IN_MONO)).setBufferSizeInBytes(Math.max(rate / 12, AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)));
        if (Build.VERSION.SDK_INT >= 31) b.setContext(shell);
        return b.build();
    }

    private static AudioTrack mouth(int rate) {
        return new AudioTrack.Builder().setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                .setAudioFormat(form(rate, AudioFormat.CHANNEL_OUT_MONO)).setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY).build();
    }

    /** As in a call, and out loud, unless headphones are there. */
    private static void loud(AudioManager sound) {
        try {
            sound.setMode(AudioManager.MODE_IN_COMMUNICATION);
            if (Build.VERSION.SDK_INT < 31) return;
            AudioDeviceInfo loud = null;
            for (AudioDeviceInfo d : sound.getAvailableCommunicationDevices()) {
                if (d.getType() == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER) loud = d;
                else if (d.getType() != AudioDeviceInfo.TYPE_BUILTIN_EARPIECE) return;
            }
            if (loud != null) sound.setCommunicationDevice(loud);
        } catch (RuntimeException e) { e.printStackTrace(); }
    }

    private static Shell shell;

    private interface Work { void go() throws Exception; }

    /** When one direction breaks, the laptop is gone, and the call has its microphone back. */
    private static void thread(Work w) {
        new Thread(() -> {
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
            try { w.go(); } catch (Exception e) { /* closed */ }
            Runtime.getRuntime().halt(0);
        }).start();
    }

    private static AudioFormat form(int rate, int channel) {
        return new AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(channel).build();
    }

    @SuppressWarnings({"PrivateApi", "DiscouragedPrivateApi", "SoonBlockedPrivateApi", "BlockedPrivateApi"})
    private static AudioManager sound() throws Exception {
        Class<?> threads = Class.forName("android.app.ActivityThread");
        Constructor<?> make = threads.getDeclaredConstructor();
        make.setAccessible(true);
        Object thread = make.newInstance();
        Field now = threads.getDeclaredField("sCurrentActivityThread"), system = threads.getDeclaredField("mSystemThread");
        now.setAccessible(true);
        now.set(null, thread);
        system.setAccessible(true);
        system.setBoolean(thread, true);
        try {   // Samsung's phones ask the process for its screen settings on the way, and one started like this has none yet
            Constructor<?> settings = Class.forName("android.app.ConfigurationController").getDeclaredConstructor(Class.forName("android.app.ActivityThreadInternal"));
            settings.setAccessible(true);
            Field held = threads.getDeclaredField("mConfigurationController");
            held.setAccessible(true);
            held.set(thread, settings.newInstance(thread));
        } catch (ReflectiveOperationException e) { /* before Android 12 there is none, and nothing asks */ }
        Constructor<AudioManager> manager = AudioManager.class.getDeclaredConstructor(Context.class);
        manager.setAccessible(true);
        shell = new Shell((Context) threads.getDeclaredMethod("getSystemContext").invoke(thread));
        return manager.newInstance(shell);
    }
}
