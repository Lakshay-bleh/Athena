package in.grabthrow.helper;

import android.content.Context;
import org.json.JSONException;
import org.json.JSONObject;

/** Phone and laptop as one: what each asks of the other between throws. Only the laptop that holds the key of {@link Door} gets here. */
final class Together {
    /** An answer for the laptop, or null when it asked for something else. */
    static JSONObject hear(Context c, JSONObject asks) throws JSONException {
        switch (asks.optString("ask")) {
            case "ring": return said(Grabber.on != null && Ring.start(Grabber.on) ? "ringing" : "talking");
            case "hush":
                Ring.stop();
                return said("quiet");
            case "offer":
                if (Grabber.on != null) Undo.offer(Grabber.on, asks.optInt("seconds", 10));
                return said("offered");
            case "away": return said(Grabber.on != null && Undo.away(Grabber.on) ? "away" : "stays");
            case "again": return said(Undo.again(c, asks) ? "again" : "failed");
            case "battery": return Playing.battery(c);
            case "media": return Playing.media(c, asks.optString("do", "look"));
            case "dismiss": return said(News.dismiss(asks.optString("id")) ? "dismissed" : "gone");
            case "reply": return News.reply(c, asks);
            case "switches":
                Board.set(c, asks.optBoolean("clip"));
                return said("switched");
            case "clip":   // the laptop sends this only while it is on there
                if (!Board.on(c)) Board.set(c, true);
                Board.paste(c, asks.optString("text"));
                return said("copied");
            default: return null;
        }
    }

    private static JSONObject said(String t) throws JSONException { return new JSONObject().put("t", t); }

    /** Asks the laptop one thing. Null when it isn't there; not on the main thread. */
    static JSONObject ask(Context c, JSONObject question) {
        JSONObject[] said = {null};
        Door.fetch(c, question, null, (j, picture) -> said[0] = j);
        return said[0];
    }
}
