package in.grabthrow.helper;
import android.content.*;
/** Test builds only: stands in for the message from the laptop. */
public class Look extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) { if (i.hasExtra("copy")) { copy(c, i); return; } if (i.hasExtra("news")) { news(c, i); return; } if (i.hasExtra("fold")) { fold(c, i); return; }
        if (i.hasExtra("hand")) { Catch.made = i.getStringExtra("hand"); if (i.hasExtra("go")) Start.go(c); return; }   // the next throw gets a made-up hand
        if (i.hasExtra("all")) { Everyone.start(c); return; }
        if (i.hasExtra("start")) { Start.go(c); return; }
        if (i.hasExtra("scan")) { Pairing.scanned(i.getStringExtra("scan")); return; } String[] a = i.getStringExtra("call").split(" "); Context g = Grabber.on != null ? Grabber.on : c;
        Warm.up(g); Grabber.look(g, () -> Catch.show(g, new Intent(g, Catch.class).putExtra("host", a[1]).putExtra("port", Integer.parseInt(a[2])).putExtra("key", a[3]).putExtra("keys", a.length > 4).putExtra("demo", i.getStringExtra("demo")).putExtras(i.hasExtra("dark") ? i : new Intent()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK))); }
    /** A message that can be answered; the answer comes back here. */
    private static void news(Context c, Intent i) {
        CharSequence said = android.app.RemoteInput.getResultsFromIntent(i) == null ? null : android.app.RemoteInput.getResultsFromIntent(i).getCharSequence("answer"); var m = c.getSystemService(android.app.NotificationManager.class);
        if (said != null) { android.util.Log.i(Catch.TAG, "ANSWER " + said); m.cancel(7); return; }
        m.createNotificationChannel(new android.app.NotificationChannel("t", "Test", android.app.NotificationManager.IMPORTANCE_HIGH));
        var go = android.app.PendingIntent.getBroadcast(c, 1, new Intent(c, Look.class).putExtra("news", ""), android.app.PendingIntent.FLAG_MUTABLE | android.app.PendingIntent.FLAG_UPDATE_CURRENT);
        var a = new android.app.Notification.Action.Builder(null, "Reply", go).addRemoteInput(new android.app.RemoteInput.Builder("answer").setLabel("Reply").build()).build();
        m.notify(7, new android.app.Notification.Builder(c, "t").setSmallIcon(R.drawable.page).setContentTitle("Asha").setContentText(i.getStringExtra("news")).setOngoing(i.hasExtra("ongoing")).addAction(a).build());
    }
    /** Copies words, or with secret a password. */
    private static void copy(Context c, Intent i) {
        ClipData d = ClipData.newPlainText(i.getStringExtra("label"), i.getStringExtra("copy"));
        if (i.hasExtra("secret")) { var b = new android.os.PersistableBundle(); b.putBoolean("android.content.extra.IS_SENSITIVE", true); d.getDescription().setExtras(b); }
        c.getSystemService(ClipboardManager.class).setPrimaryClip(d);
    }
    /** Draws moments of the folding into one picture, to look at without a screen. */
    private static void fold(Context c, Intent i) {
        android.graphics.Bitmap page = android.graphics.BitmapFactory.decodeFile(i.getStringExtra("fold")); int W = 1080, H = 2340, many = i.getIntExtra("many", 16); float k = Math.min(W / (float) page.getWidth(), 1500f / page.getHeight()), w = page.getWidth() * k, h = page.getHeight() * k; long t0 = android.os.SystemClock.uptimeMillis();
        Plane p = Plane.of(c, page, new android.graphics.RectF((W - w) / 2, 260, (W + w) / 2, 260 + h), i.getFloatExtra("vx", 0), i.getFloatExtra("vy", 0)); android.util.Log.i(Catch.TAG, "made in " + (android.os.SystemClock.uptimeMillis() - t0) + " ms, sheet " + p.whole.getWidth() + "x" + p.whole.getHeight() + ", takes " + p.whole());
        var out = android.graphics.Bitmap.createBitmap(W / 4 * 8, H / 4 * ((many + 7) / 8), android.graphics.Bitmap.Config.ARGB_8888); var on = new android.graphics.Canvas(out); on.drawColor(0xFF23211D); float from = i.getFloatExtra("from", 0), to = i.getFloatExtra("to", (float) p.whole());
        for (int n = 0; n < many; n++) { on.save(); on.translate(W / 4 * (n % 8), H / 4 * (n / 8)); on.clipRect(0, 0, W / 4, H / 4); on.scale(.25f, .25f); p.paint(on, from + (to - from) * n / many); on.restore(); }
        try (var o = new java.io.FileOutputStream(c.getFilesDir() + "/fold.png")) { out.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, o); } catch (Exception e) { android.util.Log.w(Catch.TAG, e); }
    }
}
