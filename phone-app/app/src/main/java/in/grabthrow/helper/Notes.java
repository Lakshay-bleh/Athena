package in.grabthrow.helper;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.graphics.BitmapFactory;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.GridLayout;
import android.widget.ImageView;
import android.widget.PopupMenu;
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
    private TextView toggle, count, title;
    private Sketch sketch;
    private boolean seen;
    private final android.os.Handler ui = new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable often = this::update;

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
        if (b != null) { begun = b.getBoolean("begun"); down = b.getInt("down"); }
        draw(b == null ? i.getIntExtra("page", 1) - 1 : b.getInt("page"));
    }

    @Override protected void onResume() { super.onResume(); seen = true; if (sketch == null) again(); update(); }
    @Override protected void onPause() { super.onPause(); seen = false; ui.removeCallbacks(often); }

    /** Turned or unfolded. A drawing that has begun stays under your finger; everything else is laid out anew. */
    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c);
        if (sketch != null) { foot(); return; }
        draw(open == null ? 0 : open.page());
    }

    @Override protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        b.putBoolean("cute", cute);
        b.putInt("page", open == null ? 0 : open.page());
        b.putBoolean("begun", begun);
        b.putInt("down", down);
    }

    /** Both sides stay the same while you look. */
    private void update() {
        ui.removeCallbacks(often);
        new Thread(() -> {
            boolean there = Shelf.fetch(getApplicationContext(), () -> runOnUiThread(this::again));
            runOnUiThread(() -> { boolean other = away == there; away = !there; if (other) again(); if (seen) { ui.removeCallbacks(often); ui.postDelayed(often, there ? 3000 : 15_000); } });
        }).start();
    }

    private void again() {
        if (isDestroyed() || sketch != null) return;
        if (open == null) { draw(0); return; }
        Shelf.Book b = Shelf.find(this, id);
        if (b != null) { title.setText(b.name()); name(b); } else { Toast.makeText(this, "This notebook was deleted", Toast.LENGTH_SHORT).show(); finish(); }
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
        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.addView(words(all.isEmpty() ? "No notebooks yet" : "My notebooks", 32), new LinearLayout.LayoutParams(0, -2, 1));
        if (id == null) top.addView(pill("New notebook", R.color.icon, v -> fresh()));
        page.addView(top);
        if (all.isEmpty() || id != null) page.addView(words(id != null ? (away ? "Your laptop is away, and this notebook isn't here yet." : "Fetching your notebook…") : away ? "Your laptop is away." : "Snap a page, and it lands here and on your laptop.", 18));
        GridLayout grid = new GridLayout(this);
        int wide = Room.px(this, getResources().getConfiguration().screenWidthDp), columns = Math.max(2, (int) (wide / dp(190))), cell = (wide - dp(24)) / columns;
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
            one.setOnLongClickListener(v -> { menu(v, b, false); return true; });
            grid.addView(one, new android.view.ViewGroup.LayoutParams(cell, -2));
        }
        page.addView(grid);
        ScrollView whole = new ScrollView(this);
        whole.setBackgroundColor(getColor(R.color.paper));
        whole.setClipToPadding(false);
        whole.addView(page);
        whole.setOnScrollChangeListener((v, x, y, a, b) -> down = y);
        int was = down;
        whole.post(() -> whole.scrollTo(0, was));   // drawn again, but where you were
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
        title = words(b.name(), 24);
        title.setSingleLine();
        title.setOnClickListener(v -> rename(id, title.getText().toString()));
        title.setContentDescription("Rename " + b.name());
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
        LinearLayout low = new LinearLayout(this);
        low.setGravity(Gravity.CENTER_VERTICAL);
        low.setPadding(dp(12), dp(4), dp(12), dp(4));
        low.addView(pill("Draw", R.color.icon, v -> pen()), new LinearLayout.LayoutParams(dp(96), -2));
        low.addView(count, new LinearLayout.LayoutParams(0, -2, 1));
        low.addView(pill("More", R.color.card, v -> { Shelf.Book is = Shelf.find(this, id); if (is != null) menu(v, is, true); }), new LinearLayout.LayoutParams(dp(96), -2));
        all.addView(low, new LinearLayout.LayoutParams(-1, -2));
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

    // Your own changes
    private AlertDialog.Builder ask(String what) { return new AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Light_Dialog_Alert).setTitle(what); }

    private void menu(View at, Shelf.Book b, boolean inside) {
        PopupMenu m = new PopupMenu(this, at);
        for (String s : inside ? new String[]{"Rename", "Add an empty page", "Share as PDF", "Delete notebook"} : new String[]{"Rename", "Share as PDF", "Delete notebook"}) m.getMenu().add(s);
        m.setOnMenuItemClickListener(i -> {
            switch (i.getTitle().toString()) {
                case "Rename" -> rename(b.id(), b.name());
                case "Share as PDF" -> share(b, inside && cute);
                case "Delete notebook" -> delete(b);
                default -> kept(Shelf.save(this, b.id(), "Photo", 1, Sketch.blank(), true));
            }
            return true;
        });
        m.show();
    }

    private boolean making;

    /** The side you are looking at, made here out of this phone's own copies. */
    private void share(Shelf.Book b, boolean rewritten) {
        if (making) return;
        making = true;
        List<java.io.File> of = new java.util.ArrayList<>(b.shown(rewritten).values());
        String name = b.name().replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", " ").replaceAll("\\s+", " ").replaceAll("^[. ]+|[. ]+$", "");
        new Thread(() -> {
            java.io.File home = new java.io.File(getCacheDir(), "share"), f = new java.io.File(home, (name.isEmpty() ? "Notes" : name) + ".pdf");
            boolean made = false;
            try {
                home.mkdirs();
                java.io.File[] old = home.listFiles();
                if (old != null) for (java.io.File o : old) if (System.currentTimeMillis() - o.lastModified() > 3_600_000) o.delete();   // whoever got it has read it by now
                Pdf.write(of, f);
                made = true;
            } catch (Exception | OutOfMemoryError e) {
                android.util.Log.w(Catch.TAG, "pdf", e);
                f.delete();
            }
            boolean good = made;
            runOnUiThread(() -> {
                making = false;
                if (isDestroyed()) return;
                if (!good) { Toast.makeText(this, "The PDF could not be made. Is the phone full?", Toast.LENGTH_LONG).show(); return; }
                android.net.Uri u = androidx.core.content.FileProvider.getUriForFile(this, "in.grabthrow.helper.share", f);
                Intent i = new Intent(Intent.ACTION_SEND).setType("application/pdf").putExtra(Intent.EXTRA_STREAM, u).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                i.setClipData(android.content.ClipData.newRawUri(null, u));
                startActivity(Intent.createChooser(i, null));
            });
        }).start();
    }

    private void rename(String book, String name) {
        EditText e = new EditText(this);
        e.setText(name);
        e.setSingleLine();
        e.setSelectAllOnFocus(true);
        e.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(60)});
        FrameLayout f = new FrameLayout(this);
        f.setPadding(dp(20), dp(8), dp(20), 0);
        f.addView(e);
        AlertDialog d = ask("Name of this notebook").setView(f).setNegativeButton("Cancel", null).setPositiveButton("Rename", (x, w) -> { Shelf.rename(this, book, e.getText().toString().trim().replaceAll("\\s+", " ")); again(); update(); }).create();
        d.getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
        d.show();
        e.requestFocus();
    }

    private void delete(Shelf.Book b) {
        ask("Delete \u201c" + b.name() + "\u201d?").setMessage("It goes from this phone, and to the trash on your laptop.").setNegativeButton("Cancel", null).setPositiveButton("Delete", (x, w) -> {
            Shelf.delete(this, b.id());
            if (open != null) { new Thread(() -> Shelf.fetch(getApplicationContext(), () -> { })).start(); finish(); } else { again(); update(); }
        }).show();
    }

    private void fresh() {
        String made = Shelf.begin(this, "New notebook", Sketch.blank());
        if (made != null) startActivity(at(this, made, 1, false)); else kept(0);
    }

    /** After a page was saved: back to the book, open at it. */
    private void kept(int page) {
        if (page == 0) { Toast.makeText(this, "It could not be saved. Is the phone full?", Toast.LENGTH_LONG).show(); return; }
        sketch = null;
        Shelf.Book b = Shelf.find(this, id);
        if (b != null) book(b, new java.util.ArrayList<>(b.shown(cute).keySet()).indexOf(page));
        update();
    }

    private LinearLayout foot;
    private int down;

    /** Colours and tools in one line where there is room, so that more is left for the page. */
    private void foot() {
        android.content.res.Configuration c = getResources().getConfiguration();
        foot.setOrientation(c.screenWidthDp / c.fontScale >= 760 ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
    }

    private void pen() {
        java.io.File f = pages.get(open.page());
        android.graphics.Bitmap b = BitmapFactory.decodeFile(f.getPath());
        if (b == null) return;
        int number = Integer.parseInt(f.getName().replace(".jpg", ""));
        String kind = f.getParentFile().getName().equals("cute") ? "Cute" : "Photo";
        LinearLayout all = new LinearLayout(this), top = new LinearLayout(this), low = new LinearLayout(this), inks = new LinearLayout(this);
        all.setOrientation(LinearLayout.VERTICAL);
        all.setBackgroundColor(getColor(R.color.cloth));
        TextView undo = pill("Undo", R.color.card, v -> sketch.undo()), redo = pill("Redo", R.color.card, v -> sketch.redo()), save = pill("Save", R.color.icon, null);
        Runnable can = () -> { for (TextView t : new TextView[]{undo, redo, save}) { boolean on = t == undo ? sketch.canUndo() : t == redo ? sketch.canRedo() : !sketch.empty(); t.setEnabled(on); t.setAlpha(on ? 1 : .4f); } };
        sketch = new Sketch(this, b, can);
        sketch.setContentDescription("Draw on page " + number);
        save.setOnClickListener(v -> {
            PopupMenu m = new PopupMenu(this, v);
            m.getMenu().add("On this page");
            m.getMenu().add("As a new page");
            m.setOnMenuItemClickListener(i -> { kept(Shelf.save(this, id, kind, number, sketch.picture(), i.getTitle().toString().startsWith("As"))); return true; });
            m.show();
        });
        top.setPadding(dp(12), dp(8), dp(12), dp(4));
        for (TextView t : new TextView[]{undo, redo}) top.addView(t, gap());
        top.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        top.addView(save);
        low.setPadding(dp(12), dp(4), dp(12), dp(2));
        low.setGravity(Gravity.CENTER);
        List<TextView> tools = new java.util.ArrayList<>();
        for (Sketch.Tool t : Sketch.Tool.values()) {
            String n = t.name().charAt(0) + t.name().substring(1).toLowerCase(java.util.Locale.ROOT);
            TextView p = pill(n, t == sketch.tool ? R.color.icon : R.color.card, null);
            p.setOnClickListener(v -> { sketch.tool = t; for (TextView o : tools) paint(o, o == p ? R.color.icon : R.color.card); });
            tools.add(p);
            low.addView(p, gap());
        }
        String[] sizes = {"Thin", "Medium", "Thick"};
        TextView size = pill(sizes[1], R.color.card, null);
        size.setOnClickListener(v -> { int k = (java.util.Arrays.asList(sizes).indexOf(size.getText().toString()) + 1) % 3; size.setText(sizes[k]); sketch.wide = new float[]{.0028f, .0055f, .011f}[k]; });
        low.addView(size);
        inks.setGravity(Gravity.CENTER);
        inks.setPadding(0, dp(4), 0, dp(6));
        int[] colors = {0xFF28305E, 0xFFE8432E, 0xFF2F6BFF, 0xFF2E9E5B, 0xFFFF5C93, 0xFFFFC93C};
        String[] called = {"Ink", "Red", "Blue", "Green", "Pink", "Yellow"};
        List<View> dots = new java.util.ArrayList<>();
        for (int i = 0; i < colors.length; i++) {
            int color = colors[i];
            View dot = new View(this);
            dot.setContentDescription(called[i]);
            GradientDrawable round = new GradientDrawable();
            round.setShape(GradientDrawable.OVAL);
            round.setColor(color);
            round.setStroke(dp(i == 0 ? 4 : 1), i == 0 ? 0xFFFFFFFF : 0x22000000);
            dot.setBackground(round);
            dot.setElevation(dp(2));
            dot.setOnClickListener(v -> { sketch.color = color; for (View o : dots) ((GradientDrawable) o.getBackground()).setStroke(dp(o == v ? 4 : 1), o == v ? 0xFFFFFFFF : 0x22000000); });
            dots.add(dot);
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(dp(38), dp(38));
            p.setMargins(dp(6), dp(4), dp(6), dp(4));
            inks.addView(dot, p);
        }
        all.addView(top);
        all.addView(sketch, new LinearLayout.LayoutParams(-1, 0, 1));
        foot = new LinearLayout(this);
        foot.setGravity(Gravity.CENTER);
        foot.addView(inks, new LinearLayout.LayoutParams(-2, -2));
        foot.addView(low, new LinearLayout.LayoutParams(-2, -2));
        foot();
        all.addView(foot, new LinearLayout.LayoutParams(-1, -2));
        all.setOnApplyWindowInsetsListener((v, i) -> { v.setPadding(i.getSystemWindowInsetLeft(), i.getSystemWindowInsetTop(), i.getSystemWindowInsetRight(), dp(6) + i.getSystemWindowInsetBottom()); return i; });
        setContentView(all);
        can.run();
    }

    @Override public void onBackPressed() {
        if (sketch == null) { super.onBackPressed(); return; }
        if (sketch.empty()) { close(); return; }
        ask("Leave without saving?").setMessage("Your drawing on this page would be lost.").setNegativeButton("Keep drawing", null).setPositiveButton("Leave", (x, w) -> close()).show();
    }

    private void close() {
        sketch = null;
        Shelf.Book b = Shelf.find(this, id);
        if (b == null) finish(); else book(b, open.page());
    }

    private LinearLayout.LayoutParams gap() {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-2, -2);
        p.setMarginEnd(dp(8));
        return p;
    }

    private TextView pill(String s, int color, View.OnClickListener tap) {
        TextView t = words(s, 18);
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(dp(44));
        t.setPadding(dp(14), 0, dp(14), 0);
        t.setOnClickListener(tap);
        paint(t, color);
        return t;
    }

    private void paint(TextView t, int color) {
        GradientDrawable g = new GradientDrawable();
        g.setCornerRadius(dp(22));
        g.setColor(getColor(color));
        t.setBackground(g);
        t.setTextColor(color == R.color.icon ? 0xFF3B1F33 : getColor(R.color.ink));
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
