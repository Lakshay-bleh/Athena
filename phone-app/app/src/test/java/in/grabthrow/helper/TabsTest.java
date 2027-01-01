package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.util.List;
import org.json.JSONArray;
import org.junit.Test;

public class TabsTest {
    @Test public void frontComesLast() throws Exception {
        assertEquals(List.of("https://a.example/", "https://c.example/", "https://b.example/"), Tabs.order(new JSONArray("[\"https://a.example/\",\"https://b.example/\",\"https://c.example/\"]"), 1));
        assertEquals(1, Tabs.order(new JSONArray("[\"http://a.example/\"]"), 7).size());
    }

    @Test public void addressLine() {
        List<String> none = List.of(), others = List.of("https://b.example/");
        assertTrue(Tabs.shows("a.example/x", "https://www.a.example/x", none));
        assertTrue(Tabs.shows("a.example", "https://a.example/long/way", others));
        assertTrue(Tabs.shows("login.example", "https://a.example/", others));
        assertFalse(Tabs.shows("login.example", "https://a.example/", none));
        assertFalse(Tabs.shows("b.example", "https://a.example/", others));
        assertFalse(Tabs.shows(null, "https://a.example/", others));
    }

    @Test public void onlyPages() throws Exception {
        for (String s : new String[]{"[]", "[\"https://a.example/\",\"intent://x\"]", "[\"file:///sdcard/x\"]", "[\"javascript:1\"]"}) assertNull(s, Tabs.order(new JSONArray(s), 0));
        assertNull(Tabs.order(null, 0));
    }
}
