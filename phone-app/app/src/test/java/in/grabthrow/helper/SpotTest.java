package in.grabthrow.helper;

import static org.junit.Assert.*;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

/** Going on at the exact place, as far as it works without a phone. */
public class SpotTest {
    private static Page page() {
        Page p = new Page();
        p.r = 1080;
        p.b = 2340;
        p.dp = 2.6f;
        return p;
    }

    private static Page.Bit bit(Page p, String text, int top, String id) {
        Page.Bit x = new Page.Bit();
        x.text = text;
        x.id = id;
        x.l = 50;
        x.r = 1000;
        x.t = top;
        x.b = top + 60;
        p.bits.add(x);
        return x;
    }

    @Test public void oneSong() {
        assertTrue(Spot.same("Long Way (Live)", "long way live", 0, 0));
        assertTrue(Spot.same("Long Way", "Long Way - The Band", 200, 201));
        assertFalse(Spot.same("Long Way", "Long Way - The Band", 0, 0));
        assertFalse(Spot.same("Long Way", "Long Way", 200, 260));
        assertFalse(Spot.same("", "", 0, 0));
    }

    @Test public void wordsInAnAddress() {
        assertEquals("https://example.com/a#:~:text=One%2Dtwo%2C%20three%20%26%20four%20five", Spot.words("https://example.com/a", "One-two, three & four  five"));
        assertEquals("https://example.com/a#part:~:text=one%20two%20three%20four", Spot.words("https://example.com/a#part", "one two three four"));
        for (String u : new String[]{"https://example.com/#/a", "https://example.com/#a=1&b", "athena:notes/a"}) assertEquals(u, Spot.words(u, "one two three four"));
        assertEquals("https://example.com/", Spot.words("https://example.com/", ""));
    }

    @Test public void theMiddleOfAPage() {
        Page p = page();
        bit(p, "The harbour opens early in the morning for all", 600, "");
        bit(p, "Near the middle a boat waits for its captain and for the tide to turn again", 1150, "");
        bit(p, "Read more about the harbour here", 1170, "").tap = true;
        assertEquals("Near the middle a boat waits for its captain and for the", Spot.middle(p));
        bit(p, "Near the middle a boat waits for its captain and for the tide to turn again", 2000, "");
        assertNull(Spot.middle(p));   // it stands there twice
        assertNull(Spot.middle(page()));
    }

    private static Page directions(String start, String stop, String end) {
        Page p = page();
        Page.Bit m = bit(p, "Walking mode: 1 hour 18 minutes", 1935, "");
        m.says = m.text;
        m.spoken = m.picked = true;
        m = bit(p, "Transit mode: 30 minutes", 1935, "");
        m.says = m.text;
        m.spoken = true;
        bit(p, end, 243, "").says = "Destination, " + end;
        if (stop != null) bit(p, stop, 180, "").says = "Stop 1, " + stop;
        bit(p, start, 116, "").says = "Start location, " + start;
        return p;
    }

    @Test public void aWay() throws Exception {
        assertEquals("https://www.google.com/maps/dir/?api=1&origin=Old%20Harbour&destination=North%20Gate&travelmode=walking", Spot.route(Spot.way(directions("Old Harbour", null, "North Gate"))));
        assertEquals("https://www.google.com/maps/dir/?api=1&destination=North%20Gate&waypoints=Mill&travelmode=walking", Spot.route(Spot.way(directions("Your location", "Mill", "North Gate"))));
        Page other = directions("Old Harbour", null, "North Gate");
        other.bits.get(3).says = "Départ, Old Harbour";
        assertNull(Spot.way(other));
        assertNull(Spot.way(page()));
    }

    @Test public void aMailBeingWritten() throws Exception {
        Page p = page();
        bit(p, "From", 200, "");
        bit(p, "me@example.com", 200, "from_account_name");
        bit(p, "To", 300, "");
        bit(p, "asha@example.com", 300, "chip").says = "Asha, asha@example.com";
        bit(p, "Bcc", 400, "");
        bit(p, "ravi@example.com", 400, "chip");
        Page.Bit s = bit(p, "Boats", 500, "subject"), t = bit(p, "First line\nSecond line", 640, "");
        s.field = t.field = true;
        JSONObject m = Spot.letter(p);
        assertEquals("[\"asha@example.com\"]", m.getJSONArray("to").toString());
        assertEquals("[\"ravi@example.com\"]", m.getJSONArray("bcc").toString());
        assertFalse(m.toString().contains("me@"));
        assertEquals("Boats", m.getString("subject"));
        assertEquals("First line\nSecond line", m.getString("text"));
        assertFalse(Page.line(t).contains("First"));   // not in the log of a test build either
        s.field = false;
        assertNull(Spot.letter(p));   // an opened mail
    }

    private static JSONObject go(JSONObject what, JSONObject known) throws Exception { return Thing.safe(Thing.of(what.put("label", "Example"), known, (t, w, a, l, m) -> null)); }

    @Test public void toAnotherPhone() throws Exception {
        JSONObject song = new JSONObject().put("app", "com.spotify.music").put("title", "Long Way").put("id", "spotify:track:t1").put("at", 61000).put("long", 200000);
        JSONObject i = go(new JSONObject().put("app", "com.spotify.music").put("media", song), new JSONObject());
        assertEquals("https://open.spotify.com/track/t1", i.getString("url"));
        assertEquals("Long Way", i.getString("song"));
        assertEquals(61, i.getInt("at"));
        i = go(new JSONObject().put("app", "com.android.chrome").put("url", "https://example.com/a").put("words", "one two three four").put("typed", "a secret line").put("mail", new JSONObject().put("text", "a secret line")), new JSONObject());
        assertEquals("one two three four", i.getString("words"));
        assertFalse(i.toString().contains("secret"));   // what is being written goes only to one's own laptop
        i = go(new JSONObject().put("app", "com.google.android.apps.maps").put("way", new JSONObject().put("to", "North Gate").put("mode", "transit")), new JSONObject());
        assertEquals("https://www.google.com/maps/dir/?api=1&destination=North%20Gate&travelmode=transit", i.getString("url"));
    }

    @Test public void neverAListInsteadOfTheThing() throws Exception {
        JSONObject shop = new JSONObject().put("exact", true).put("find", "https://shop.example.com/s?q=%s").put("sites", new JSONArray().put("shop.example.com"));
        assertEquals("app", go(new JSONObject().put("app", "com.example.shop").put("title", "Blue shoes"), shop).getString("send"));
        assertEquals("https://shop.example.com/s?q=shoes", go(new JSONObject().put("app", "com.example.shop").put("search", "shoes"), shop).getString("url"));   // the list is what was open
        assertEquals("app", go(new JSONObject().put("app", "com.google.android.youtube").put("media", new JSONObject().put("app", "com.google.android.youtube").put("title", "A Film")), shop).getString("send"));
    }
}
