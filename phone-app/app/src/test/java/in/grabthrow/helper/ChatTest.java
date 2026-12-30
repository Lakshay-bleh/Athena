package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

/** A chat opens by its own number or address, and a name alone opens none. */
public class ChatTest {
    private static Page.Bit bit(String text, int l, int t, int r, int b) {
        Page.Bit x = new Page.Bit();
        x.text = text;
        x.l = l; x.t = t; x.r = r; x.b = b;
        return x;
    }

    /** A screen of a chat: the way back, who it is with, one message right below, and the line to write in. */
    private static Page chat(String... who) {
        Page p = new Page();
        p.r = 400;
        p.b = 800;
        Page.Bit back = bit("Navigate up", 0, 30, 48, 78), box = bit("", 60, 740, 340, 790);
        back.tap = back.spoken = true;
        box.field = true;
        p.bits.add(back);
        for (String w : who) p.bits.add(bit(w, 60, 42, 300, 66));
        p.bits.add(bit("482913", 20, 90, 200, 112));   // a code somebody sent
        p.bits.add(box);
        return p;
    }

    @Test public void aButtonIsNoDraft() throws Exception {
        Page p = chat("+1 555 010 0100");
        Page.Bit line = p.bits.get(p.bits.size() - 1);
        assertNull(Chat.draft(p, Chat.MESSAGES));
        line.text = "see you at";
        assertEquals("see you at", Chat.draft(p, Chat.MESSAGES));
        line.hint = "see you at";
        assertNull(Chat.draft(p, Chat.MESSAGES));
        line.hint = "";
        line.field = false;
        line.spoken = true;
        line.id = "ComposeRowIcon:Shortcuts";
        line.text = "Show more options";
        assertNotNull(Chat.of(p, Chat.MESSAGES));
        assertNull(Chat.draft(p, Chat.MESSAGES));
    }

    @Test public void aNumberOnTopSaysWhichChat() throws Exception {
        JSONObject c = Chat.of(chat("\u202a+1 (555) 010-0100\u202c"), Chat.MESSAGES);
        assertEquals("+15550100100", c.getString("id"));
        assertNull(Chat.of(chat("+1 555 010 0100", "+1 555 010 0199"), Chat.MESSAGES));   // a group
        assertNull(Chat.of(chat("+1 555 010 0100"), "com.discord"));
    }

    @Test public void theRealScreenHasNoFieldToWriteIn() throws Exception {
        Page p = chat("(555) 010-0100");
        Page.Bit line = p.bits.get(p.bits.size() - 1);
        line.field = false;
        assertNull(Chat.of(p, Chat.MESSAGES));   // such as the page about one person
        line.id = "ComposeRowIcon:Shortcuts";
        assertEquals("5550100100", Chat.of(p, Chat.MESSAGES).getString("id"));
        assertNull(Chat.of(p, "com.discord"));
    }

    @Test public void aNameDoesNot() throws Exception {
        Page p = chat("Asha Example");
        p.title = "Asha Example";
        JSONObject c = Chat.of(p, Chat.MESSAGES);
        assertEquals("Asha Example", c.getString("name"));
        assertFalse(c.has("id"));   // and never the code from the message
        for (String s : new String[]{"Asha", "12", "+1 555 010 0100, +1 555 010 0199", "AB-SHOP", "1234567890123456"}) assertNull(s, Chat.number(s));
    }

    @Test public void onlyTheAppsOwnKindOfNumber() {
        String one = "19:0a1b2c3d-0000-4000-8000-000000000001_0a1b2c3d-0000-4000-8000-000000000002@unq.gbl.spaces";
        assertEquals("https://teams.microsoft.com/l/chat/" + one + "/conversations", Chat.address("com.microsoft.teams", one));
        assertEquals("smsto:+15550100", Chat.address(Chat.MESSAGES, "+15550100"));
        assertEquals("tg://openmessage?chat_id=77", Chat.address("org.telegram.messenger", "-77"));
        for (String bad : new String[]{"", "Asha", "19:abc@thread.tacv2", "19:a/b@thread.v2", "+15550100?body=hi", one + "?x"}) {
            assertNull(bad, Chat.address("com.microsoft.teams", bad));
            assertNull(bad, Chat.address(Chat.MESSAGES, bad));
        }
        assertNull(Chat.address("com.discord", "+15550100"));
    }

    /** What the list makes of an address, in the order it is tried. */
    private static List<String> list(String name, String url) throws Exception {
        List<String> out = new ArrayList<>();
        JSONArray all = new JSONArray(new String(Files.readAllBytes(Path.of("src/main/assets/apps.json")), "UTF-8"));
        for (int i = 0; i < all.length(); i++) {
            JSONArray links = all.getJSONObject(i).getString("name").equals(name) ? all.getJSONObject(i).optJSONArray("links") : null;
            for (int k = 0; links != null && k < links.length(); k++) if (url.matches(links.getJSONArray(k).getString(0))) out.add(url.replaceFirst(links.getJSONArray(k).getString(0), links.getJSONArray(k).getString(1)));
        }
        return out;
    }

    @Test public void theAddressIsEnough() throws Exception {
        assertEquals("https://discord.com/channels/111/444", list("Discord", "https://discord.com/channels/111/222/threads/444").get(0));
        assertEquals("https://discord.com/channels/@me/333", list("Discord", "https://ptb.discord.com/channels/@me/333").get(0));
        assertEquals(List.of("slack://channel?team=T0ABC&id=D0DEF"), list("Slack", "https://app.slack.com/client/T0ABC/D0DEF"));
        assertEquals(List.of("https://www.messenger.com/t/100001", "https://m.me/100001"), list("Messenger", "https://www.facebook.com/messages/t/100001/"));
        assertEquals(List.of("https://www.messenger.com/e2ee/t/7000"), list("Messenger", "https://www.facebook.com/messages/e2ee/t/7000/"));
        for (String s : new String[]{"https://discord.com/channels/@me", "https://discord.com/blog/222"}) assertEquals(List.of(), list("Discord", s));
    }

    @Test public void aNumberGoesOnToAnotherPhone() throws Exception {
        JSONObject c = new JSONObject().put("name", "+1 555 0100").put("id", "+15550100"), item = new JSONObject().put("t", "item").put("send", "app").put("app", Chat.MESSAGES).put("name", "Messages").put("chat", c);
        assertEquals("+15550100", Thing.safe(item).getJSONObject("chat").getString("id"));
        c.put("id", "sms:1;x");
        assertFalse(Thing.safe(item).getJSONObject("chat").has("id"));
    }
}
