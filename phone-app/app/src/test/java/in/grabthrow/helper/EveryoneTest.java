package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

public class EveryoneTest {
    @Test public void words() {
        assertEquals("It is on Tablet and your laptop.", Everyone.words(List.of("your laptop", "Tablet"), List.of()));
        assertEquals("It is on Tablet. Your laptop didn't take it.", Everyone.words(List.of("Tablet"), List.of("your laptop")));
        assertEquals("It stays here. A, B and C didn't take it.", Everyone.words(List.of(), List.of("C", "A", "B")));
    }

    @Test public void draftsStayWithTheirOwner() throws Exception {
        JSONObject j = new JSONObject().put("send", "link").put("url", "https://a.example/").put("all", true).put("typed", "see you at").put("mail", new JSONObject().put("body", "Dear"));
        JSONObject it = Everyone.bare(j);
        assertEquals("https://a.example/", it.getString("url"));
        assertEquals("item", it.getString("t"));
        assertFalse(it.has("typed") || it.has("mail") || it.has("all"));
        assertTrue(j.has("typed"));
    }

    @Test public void tabsBetweenPhones() throws Exception {
        JSONObject j = new JSONObject().put("send", "tabs").put("title", "2 tabs").put("front", 1).put("urls", new JSONArray(List.of("https://a.example/", "https://b.example/")));
        assertEquals(2, Thing.safe(j).getJSONArray("urls").length());
        assertNull(Thing.safe(j.put("urls", new JSONArray(List.of("https://a.example/", "intent:x")))));
        assertNull(Thing.safe(new JSONObject().put("send", "tabs")));
    }
}
