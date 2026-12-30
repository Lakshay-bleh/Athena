package in.grabthrow.helper;

import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;
import org.json.JSONArray;

/** Many pages at once, each in a tab of its own in the browser. */
final class Tabs {
    private Tabs() { }

    static final int MOST = 60;

    /** The addresses in the order to open them: the one that was in front comes last, so that it is in front here too. Null when there is anything among them that isn't a page. */
    static List<String> order(JSONArray urls, int front) {
        List<String> all = new ArrayList<>();
        if (urls == null || urls.length() == 0 || urls.length() > MOST) return null;
        for (int i = 0; i < urls.length(); i++) {
            String u = urls.optString(i);
            if (!u.matches("(?i)https?://\\S+")) return null;
            all.add(u);
        }
        if (front >= 0 && front < all.size()) all.add(all.remove(front));
        return all;
    }

    /**
     * Throws before anything has opened when there is no browser. A browser that is only just starting forgets pages, so the
     * first one has to be there before the others follow, and the last one is looked at too.
     */
    static void open(Context c, JSONArray urls, int front, Consumer<Boolean> then) {
        List<String> all = order(urls, front);
        String browser = browser(c);
        if (all == null || browser == null) throw new ActivityNotFoundException();
        Context from = Grabber.on != null ? Grabber.on : c;
        Handler ui = new Handler(Looper.getMainLooper());
        go(from, browser, all.get(0));
        await(ui, browser, all.get(0), List.of(), 60, there -> ui.postDelayed(() -> rest(from, ui, browser, all, 1, then), there ? 500 : 2500));
    }

    private static void rest(Context c, Handler ui, String browser, List<String> all, int n, Consumer<Boolean> then) {
        String last = all.get(all.size() - 1);
        boolean told = Grabber.bar(browser) != null;
        try { if (n < all.size()) go(c, browser, all.get(n)); } catch (RuntimeException e) { then.accept(false); return; }
        if (n < all.size() - 1) { ui.postDelayed(() -> rest(c, ui, browser, all, n + 1, then), 150); return; }
        if (all.size() == 1 || !told) { then.accept(true); return; }
        List<String> others = new ArrayList<>(all.subList(0, all.size() - 1));
        String was = Grabber.bar(browser);
        if (was != null) others.add(was);
        await(ui, browser, last, others, 25, there -> {
            if (there) { then.accept(true); return; }
            try { go(c, browser, last); } catch (RuntimeException e) { then.accept(false); return; }   // it was forgotten
            await(ui, browser, last, others, 25, then);
        });
    }

    private static void go(Context c, String browser, String url) {
        c.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)).addCategory(Intent.CATEGORY_BROWSABLE).setPackage(browser)
            .putExtra("create_new_tab", true).putExtra("com.android.browser.application_id", url).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    /** Whether the address line shows this page. A page may send you on to another one, so in the end an address that is none of the others will do too. */
    static boolean shows(String bar, String url, List<String> others) {
        if (bar == null || bar.isEmpty()) return false;
        String line = plain(bar), page = plain(url);
        if (page.startsWith(line) || line.startsWith(page)) return true;
        for (String o : others) if (plain(o).startsWith(line) || line.startsWith(plain(o))) return false;
        return !others.isEmpty();
    }

    private static String plain(String url) { return url.trim().replaceFirst("(?i)^https?://", "").replaceFirst("(?i)^www\\.", "").replaceFirst("/$", ""); }

    private static void await(Handler ui, String browser, String url, List<String> others, int left, Consumer<Boolean> then) {
        if (shows(Grabber.bar(browser), url, left > 12 ? List.of() : others)) then.accept(true);
        else if (left == 0) then.accept(false);
        else ui.postDelayed(() -> await(ui, browser, url, others, left - 1, then), 150);
    }

    /** The browser you use, else any that is here. */
    private static String browser(Context c) {
        PackageManager m = c.getPackageManager();
        Intent any = new Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com/")).addCategory(Intent.CATEGORY_BROWSABLE);
        ResolveInfo yours = m.resolveActivity(any, PackageManager.MATCH_DEFAULT_ONLY);
        if (yours != null && !yours.activityInfo.packageName.equals("android") && !yours.activityInfo.packageName.contains("resolver")) return yours.activityInfo.packageName;
        List<ResolveInfo> all = m.queryIntentActivities(any, PackageManager.MATCH_ALL);
        for (ResolveInfo r : all) if (r.activityInfo.packageName.equals("com.android.chrome")) return "com.android.chrome";
        return all.isEmpty() ? null : all.get(0).activityInfo.packageName;
    }
}
