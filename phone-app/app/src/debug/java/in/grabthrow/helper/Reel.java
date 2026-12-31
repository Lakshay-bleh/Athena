package in.grabthrow.helper;

import android.content.*;
import android.graphics.*;
import java.io.*;
import java.nio.file.Files;
import java.util.*;
import org.json.*;

/** Test builds only: gives the pictures of a folder to Sight, 30 a second, and writes down what it saw. With "after", something is held from that picture on. */
public class Reel extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        File dir = new File(c.getFilesDir(), i.getStringExtra("reel"));
        int after = i.getIntExtra("after", 20);
        new Thread(() -> {
            try {
                Warm w = Warm.get(c);
                w.quick(c);
                while (w.strict() == null) Thread.sleep(50);
                long t = android.os.SystemClock.uptimeMillis();
                for (File one : Objects.requireNonNull(dir.listFiles(File::isDirectory))) {
                    Sight s = new Sight(w.hand, w::one, w::strict, () -> w.quick(c));
                    JSONArray out = new JSONArray();
                    File[] all = one.listFiles((d, n) -> n.endsWith(".jpg"));
                    Arrays.sort(all);
                    List<Bitmap> pictures = new ArrayList<>();
                    for (File f : all) pictures.add(BitmapFactory.decodeFile(f.getPath()));
                    t += 20_000;
                    for (int n = 0; n < all.length; n++) {
                        long began = System.nanoTime();
                        List<Hand> l = s.look(pictures.get(n), t + n * 33L, n >= after, true, false);
                        long took = (System.nanoTime() - began) / 1_000_000;
                        JSONArray hands = new JSONArray();
                        for (Hand h : l) {
                            JSONArray k = new JSONArray();
                            for (float v : h.knuckles) k.put(v);
                            hands.put(new JSONObject().put("shape", h.shape == Hand.FIST ? "fist" : h.shape == Hand.OPEN ? "open" : "between").put("x", h.x).put("y", h.y).put("size", h.size).put("side", h.side).put("sure", h.sure).put("k", k));
                        }
                        out.put(new JSONObject().put("ms", took).put("near", s.brushed).put("hands", hands));
                        Thread.sleep(Math.max(1, 33 - took));
                    }
                    s.close();
                    Files.write(new File(dir, one.getName() + ".json").toPath(), out.toString().getBytes());
                }
                Warm.rest();
                Files.write(new File(dir, "done").toPath(), new byte[0]);
            } catch (Throwable e) { android.util.Log.e("Reel", "reel", e); }
        }).start();
    }
}
