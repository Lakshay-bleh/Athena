package in.grabthrow.helper;
import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.view.*;
import android.widget.*;

/** Plays a video or song from the second you were at. Most players on phones always begin at the start. */
public class Film extends Activity {
    private VideoView film; private int at; private boolean playing = true;
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b); float d = getResources().getDisplayMetrics().density; at = b == null ? getIntent().getIntExtra("at", 0) * 1000 : b.getInt("at"); if (b != null) playing = b.getBoolean("playing", true);
        FrameLayout all = new FrameLayout(this); all.setBackgroundColor(Color.BLACK); film = new VideoView(this); all.addView(film, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
        TextView open = new TextView(this); open.setText("Open in another app"); open.setTextColor(Color.WHITE); open.setTextSize(15); open.setPadding((int) (18 * d), (int) (11 * d), (int) (18 * d), (int) (11 * d));
        var g = new android.graphics.drawable.GradientDrawable(); g.setCornerRadius(24 * d); g.setColor(0xFF2546E8); open.setBackground(g); open.setOnClickListener(v -> { other(); finish(); });
        FrameLayout.LayoutParams p = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.END); all.addView(open, p);
        all.setOnApplyWindowInsetsListener((v, i) -> { p.topMargin = i.getSystemWindowInsetTop() + (int) (12 * d); p.rightMargin = i.getSystemWindowInsetRight() + (int) (12 * d); open.setLayoutParams(p); return i; });
        MediaController c = new MediaController(this); c.setAnchorView(film); film.setMediaController(c);
        film.setOnPreparedListener(m -> { film.seekTo(at); if (playing) film.start(); }); film.setOnErrorListener((m, x, y) -> { other(); finish(); return true; });   // a kind of film this phone can't play here
        setContentView(all); film.setVideoURI(getIntent().getData());
    }
    @Override protected void onPause() { super.onPause(); at = film.getCurrentPosition(); playing = film.isPlaying(); film.pause(); }
    @Override protected void onSaveInstanceState(Bundle b) { super.onSaveInstanceState(b); b.putInt("at", at); b.putBoolean("playing", playing); }
    private void other() { try { startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(getIntent().getData(), getIntent().getStringExtra("type")).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)); } catch (RuntimeException e) { Toast.makeText(this, "No other app plays this here", Toast.LENGTH_SHORT).show(); } }
}
