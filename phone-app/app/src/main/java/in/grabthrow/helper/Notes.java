package in.grabthrow.helper;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.BitmapFactory;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.GridLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.util.List;

/** All notebooks with their covers, and one of them open. */
public class Notes extends Activity {
    private static final int[] SPINES = {0xFFF0503C, 0xFF3558E6, 0xFFF6B73C, 0xFFFF7FA0, 0xFF4FA97A};

    private Typeface hand;
    private String id;
    private boolean cute, away, begun;
    private BookView open;
    private TextView toggle, count;

    /** page: 1 is the first. */
    static Intent at(Context c, String book, int page, boolean cute) {
        return new Intent(c, Notes.class).putExtra("book", book).putExtra("page", page).putExtra("cute", cute);
    }

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        hand = getResources().getFont(R.font.patrick_hand);
        Intent i = getIntent();
        id = i.getStringExtra("book");
        cute = b == null ? i.getBooleanExtra("cute", false) : b.getBoolean("cute");
        draw(b == null ? i.getIntExtra("page", 1) - 1 : b.getInt("page"));
        update();
    }

    @Override protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        b.putBoolean("cute", cute);
        b.putInt("page", open == null ? 0 : open.page());
    }

    /** New pages come in while you look. */
    private void update() {
        new Thread(() -> {
            boolean there = Shelf.fetch(getApplicationContext(), () -> runOnUiThread(this::again));
            runOnUiThread(() -> { away = !there; again(); });
        }).start();
    }

    private void again() {
        if (isDestroyed()) return;
        if (open == null) { draw(0); return; }
        Shelf.Book b = Shelf.find(this, id);
        if (b != null) name(b);
    }

    private void draw(int page) {
        if (id != null) {
            Shelf.Book b = Shelf.find(this, id);
            if (b != null) { book(b, page); return; }
        }
        shelf();
    }

    private void shelf() {
        List<Shelf.Book> all = Shelf.books(this);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.addView(words(all.isEmpty() ? "No notebooks yet" : "My notebooks", 32));
        if (all.isEmpty() || id != null) page.addView(words(id != null ? (away ? "Your laptop is away, and this notebook isn't here yet." : "Fetching your notebook…") : away ? "Your laptop is away." : "Snap a page, and it lands here and on your laptop.", 18));
        GridLayout grid = new GridLayout(this);
        int wide = getResources().getDisplayMetrics().widthPixels, columns = Math.max(2, (int) (wide / dp(190))), cell = (wide - dp(24)) / columns;
        grid.setColumnCount(columns);
        for (Shelf.Book b : all) {
            LinearLayout one = new LinearLayout(this);
            one.setOrientation(LinearLayout.VERTICAL);
            one.setPadding(dp(10), dp(14), dp(10), dp(10));
            LinearLayout cover = new LinearLayout(this);
            GradientDrawable paper = new GradientDrawable();
            paper.setColor(0xFFFFFFFF);
            paper.setCornerRadii(new float[]{dp(4), dp(4), dp(14), dp(14), dp(14), dp(14), dp(4), dp(4)});
            cover.setBackground(paper);
            cover.setClipToOutline(true);
            cover.setElevation(dp(4));
            View spine = new View(this);
            int sum = 0;
            for (char k : b.id().toCharArray()) sum += k;
            spine.setBackgroundColor(SPINES[sum % SPINES.length]);
            cover.addView(spine, new LinearLayout.LayoutParams(dp(14), -1));
            ImageView first = new ImageView(this);
            first.setScaleType(ImageView.ScaleType.CENTER_CROP);
            BitmapFactory.Options small = new BitmapFactory.Options();
            small.inSampleSize = 4;
            first.setImageBitmap(BitmapFactory.decodeFile(b.own().firstEntry().getValue().getPath(), small));
            cover.addView(first, new LinearLayout.LayoutParams(0, -1, 1));
            one.addView(cover, new LinearLayout.LayoutParams(-1, (int) (cell * 1.25f)));
            one.addView(words(b.name(), 20));
            int n = b.own().size();
            TextView when = words(b.when() + (b.when().isEmpty() ? "" : " · ") + n + (n == 1 ? " page" : " pages"), 15);
            when.setTextColor(getColor(R.color.soft));
            one.addView(when);
            one.setContentDescription(b.name() + ", " + when.getText());
            one.setOnClickListener(v -> startActivity(at(this, b.id(), 1, false)));
            grid.addView(one, new android.view.ViewGroup.LayoutParams(cell, -2));
        }
        page.addView(grid);
        ScrollView whole = new ScrollView(this);
        whole.setBackgroundColor(getColor(R.color.paper));
        whole.setClipToPadding(false);
        whole.addView(page);
        page.setPadding(dp(12), dp(14), dp(12), dp(20));
        whole.setOnApplyWindowInsetsListener((v, i) -> { v.setPadding(i.getSystemWindowInsetLeft(), i.getSystemWindowInsetTop(), i.getSystemWindowInsetRight(), i.getSystemWindowInsetBottom()); return i; });
        setContentView(whole);
    }

    private void book(Shelf.Book b, int page) {
        LinearLayout all = new LinearLayout(this);
        all.setOrientation(LinearLayout.VERTICAL);
        all.setBackgroundColor(getColor(R.color.cloth));
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(16), dp(8), dp(12), dp(4));
        TextView title = words(b.name(), 24);
        title.setSingleLine();
        title.setEllipsize(android.text.TextUtils.TruncateAt.END);
        bar.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        toggle = words("", 19);
        toggle.setGravity(Gravity.CENTER);
        toggle.setMinHeight(dp(44));
        toggle.setPadding(dp(16), 0, dp(16), 0);
        toggle.setOnClickListener(v -> other());
        bar.addView(toggle);
        all.addView(bar);
        count = words("", 17);
        count.setGravity(Gravity.CENTER);
        open = new BookView(this, n -> name(null));
        open.setContentDescription(b.name());
        open.setFocusable(true);
        all.addView(open, new LinearLayout.LayoutParams(-1, 0, 1));
        all.addView(count, new LinearLayout.LayoutParams(-1, -2));
        all.setOnApplyWindowInsetsListener((v, i) -> { v.setPadding(i.getSystemWindowInsetLeft(), i.getSystemWindowInsetTop(), i.getSystemWindowInsetRight(), dp(6) + i.getSystemWindowInsetBottom()); return i; });
        setContentView(new FrameLayout(this) {{ addView(all); }});
        pages = new java.util.ArrayList<>(b.shown(cute).values());
        open.show(pages, page);
        open.requestFocus();
        name(b);
    }

    private List<java.io.File> pages = List.of();

    /** b: what is on the shelf now, or null when only the page has changed. */
    private void name(Shelf.Book b) {
        if (count != null && open != null) count.setText((open.page() + 1) + " / " + pages.size());
        if (b == null) return;
        List<java.io.File> now = new java.util.ArrayList<>(b.shown(cute).values());
        if (!now.equals(pages)) { pages = now; open.show(now, open.page()); }
        boolean ready = !b.cute().isEmpty();
        toggle.setText(cute ? "My own page" : ready || !begun ? "Cute notes" : "Writing…");
        GradientDrawable pill = new GradientDrawable();
        pill.setCornerRadius(dp(22));
        pill.setColor(getColor(cute ? R.color.card : R.color.icon));
        toggle.setBackground(pill);
        toggle.setTextColor(0xFF3B1F33);
        if (cute) toggle.setTextColor(getColor(R.color.ink));
        if (begun && ready && !cute) { begun = false; other(); }
    }

    /** One button: the rewritten pages, and again for your own. */
    private void other() {
        Shelf.Book b = Shelf.find(this, id);
        if (b == null) return;
        if (!cute && b.cute().isEmpty()) {
            if (begun) return;
            begun = true;
            name(b);
            new Thread(() -> {
                String wrong = Door.cute(getApplicationContext(), id);
                if (wrong != null) { runOnUiThread(() -> { begun = false; again(); Toast.makeText(this, wrong, Toast.LENGTH_LONG).show(); }); return; }
                while (begun && !isDestroyed()) {   // each page is there as soon as it is written
                    android.os.SystemClock.sleep(6000);
                    Shelf.fetch(getApplicationContext(), () -> runOnUiThread(this::again));
                }
            }).start();
            return;
        }
        cute = !cute;
        name(b);
    }

    private TextView words(String s, int size) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTypeface(hand);
        t.setTextColor(getColor(R.color.ink));
        t.setPadding(dp(6), dp(3), dp(6), 0);
        return t;
    }

    private int dp(float n) { return Math.round(n * getResources().getDisplayMetrics().density); }
}
