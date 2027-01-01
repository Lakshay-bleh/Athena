package in.grabthrow.helper;
import android.app.Activity;
import android.content.Intent;
import android.graphics.*;
import android.graphics.pdf.PdfRenderer;
import android.os.*;
import android.util.LruCache;
import android.view.*;
import android.widget.*;
import java.util.concurrent.*;

/** A small PDF reader that starts at the page you were on. Everything else a reader can do is one tap away, in the phone's own. */
public class Pages extends Activity {
    private PdfRenderer pdf; private ParcelFileDescriptor file; private final ExecutorService draw = Executors.newSingleThreadExecutor(); private final LruCache<Integer, Bitmap> kept = new LruCache<>(6); private float[] shape; private ListView list; private TextView where;
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b); float d = getResources().getDisplayMetrics().density; int screen = getResources().getDisplayMetrics().widthPixels, wide = Math.min(screen, (int) (900 * d)), side = (screen - wide) / 2;   // a page on a large screen, not a wall
        try { file = getContentResolver().openFileDescriptor(getIntent().getData(), "r"); pdf = new PdfRenderer(file); shape = new float[pdf.getPageCount()];
            for (int i = 0; i < shape.length; i++) try (var p = pdf.openPage(i)) { shape[i] = p.getHeight() / (float) p.getWidth(); if (i > 400) { java.util.Arrays.fill(shape, i, shape.length, shape[i]); break; } }
        } catch (Exception e) { other(); finish(); return; }   // locked with a password, or damaged
        FrameLayout all = new FrameLayout(this); all.setBackgroundColor(0xFFE9E5DB); list = new ListView(this); list.setDivider(new android.graphics.drawable.ColorDrawable(0xFFE9E5DB)); list.setDividerHeight((int) (8 * d)); list.setSelector(android.R.color.transparent);
        list.setAdapter(new BaseAdapter() {
            @Override public int getCount() { return shape.length; } @Override public Object getItem(int i) { return i; } @Override public long getItemId(int i) { return i; }
            @Override public View getView(int i, View old, ViewGroup g) {
                ImageView v = old instanceof ImageView o ? o : new ImageView(Pages.this); v.setBackgroundColor(Color.WHITE); v.setLayoutParams(new AbsListView.LayoutParams(-1, Math.round(wide * shape[i]))); v.setTag(i); Bitmap k = kept.get(i); v.setImageBitmap(k); v.setContentDescription("Page " + (i + 1));
                if (k == null) draw.execute(() -> { if (!Integer.valueOf(i).equals(v.getTag()) || pdf == null) return; Bitmap m = Bitmap.createBitmap(wide, Math.max(1, Math.round(wide * shape[i])), Bitmap.Config.ARGB_8888); m.eraseColor(Color.WHITE);
                    try (var p = pdf.openPage(i)) { p.render(m, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY); } catch (RuntimeException e) { return; } kept.put(i, m); v.post(() -> { if (Integer.valueOf(i).equals(v.getTag())) v.setImageBitmap(m); }); });
                return v; }
        });
        where = pill("", 0xCC23211D, d); TextView open = pill("Open in another app", 0xFF2546E8, d); open.setOnClickListener(v -> { other(); finish(); });
        list.setOnScrollListener(new AbsListView.OnScrollListener() { @Override public void onScrollStateChanged(AbsListView v, int s) {} @Override public void onScroll(AbsListView v, int first, int n, int total) { View top = v.getChildAt(0); int now = top != null && top.getBottom() < v.getHeight() / 3 && first + 1 < total ? first + 2 : first + 1; where.setText(now + " of " + total); } });
        list.setClipToPadding(false); all.addView(list, new FrameLayout.LayoutParams(-1, -1)); LinearLayout bar = new LinearLayout(this); bar.setGravity(Gravity.CENTER_VERTICAL); bar.addView(where); Space s = new Space(this); bar.addView(s, (int) (10 * d), 1); bar.addView(open);
        FrameLayout.LayoutParams at = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL); all.addView(bar, at); all.setOnApplyWindowInsetsListener((v, i) -> { list.setPadding(Math.max(side, i.getSystemWindowInsetLeft()), i.getSystemWindowInsetTop(), Math.max(side, i.getSystemWindowInsetRight()), i.getSystemWindowInsetBottom() + (int) (70 * d)); at.bottomMargin = i.getSystemWindowInsetBottom() + (int) (16 * d); bar.setLayoutParams(at); return i; });
        setContentView(all); int page = Math.max(0, Math.min(shape.length, b == null ? getIntent().getIntExtra("page", 1) : b.getInt("page", 1)) - 1); list.setSelectionFromTop(page, b == null ? 0 : -(int) (b.getFloat("down") * wide * shape[page]));
    }
    @Override protected void onSaveInstanceState(Bundle b) { super.onSaveInstanceState(b); if (list == null) return; b.putInt("page", list.getFirstVisiblePosition() + 1); View top = list.getChildAt(0); if (top != null && top.getHeight() > 0) b.putFloat("down", (list.getPaddingTop() - top.getTop()) / (float) top.getHeight()); }   // the same line after a turn, too
    private TextView pill(String t, int color, float d) { TextView v = new TextView(this); v.setText(t); v.setTextColor(Color.WHITE); v.setTextSize(15); v.setPadding((int) (18 * d), (int) (11 * d), (int) (18 * d), (int) (11 * d)); var g = new android.graphics.drawable.GradientDrawable(); g.setCornerRadius(24 * d); g.setColor(color); v.setBackground(g); return v; }
    private void other() { try { startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(getIntent().getData(), "application/pdf").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)); } catch (RuntimeException e) { Toast.makeText(this, "No other app opens PDFs here", Toast.LENGTH_SHORT).show(); } }
    @Override protected void onDestroy() { super.onDestroy(); draw.execute(() -> { try { if (pdf != null) pdf.close(); pdf = null; if (file != null) file.close(); } catch (Exception e) { /* closed */ } }); draw.shutdown(); }
}
