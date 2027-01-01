package in.grabthrow.helper;

import android.content.Context;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.util.Log;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction;
import android.widget.Toast;
import java.util.regex.Pattern;

/** Thrown text goes into the box you are typing in, where the cursor stands. Without one it is only copied. Never into a password, and nothing is sent. */
final class Typed {
    private Typed() { }

    private static final int LONGEST = 20_000;
    private static final Pattern SECRET = Pattern.compile("(?i)pass(word|code|phrase|wort)|\\bpin\\b|\\bcvv|\\bcvc|\\botp\\b|one.time|security code|verification code|card number|पासवर्ड");

    /** Whether text may go into this box. */
    static boolean takes(String text, boolean editable, boolean password, int type, boolean many, String about) {
        if (!editable || password || secret(type) || text.isEmpty() || text.length() > LONGEST) return false;
        if (about != null && SECRET.matcher(about).find()) return false;
        return many || text.strip().indexOf('\n') < 0;   // in a box of one line, a new line could send it
    }

    static boolean secret(int type) {
        int kind = type & InputType.TYPE_MASK_CLASS, form = type & InputType.TYPE_MASK_VARIATION;
        if (kind == InputType.TYPE_CLASS_NUMBER) return form == InputType.TYPE_NUMBER_VARIATION_PASSWORD;
        return kind == InputType.TYPE_CLASS_TEXT && (form == InputType.TYPE_TEXT_VARIATION_PASSWORD || form == InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD || form == InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
    }

    /** What stands in the box afterwards, for a box that can't paste by itself. */
    static String merge(String old, int from, int to, String text) {
        if (from < 0 || to < 0 || from > old.length() || to > old.length()) from = to = old.length();
        return old.substring(0, Math.min(from, to)) + text + old.substring(Math.max(from, to));
    }

    /** Call it when the text is on the clipboard and the throw is leaving the screen. */
    static void into(Context c, String text) {
        Context all = c.getApplicationContext();
        Handler ui = new Handler(Looper.getMainLooper());
        ui.postDelayed(() -> look(all, ui, text, 5), 650);
    }

    private static void look(Context c, Handler ui, String text, int left) {
        AccessibilityNodeInfo box = null;
        try { box = box(c, text); } catch (RuntimeException e) { Log.w(Catch.TAG, "box", e); }
        if (box == null && left > 0 && !text.isEmpty()) { ui.postDelayed(() -> look(c, ui, text, left - 1), 150); return; }   // the app in front is just coming back
        if (box == null || !put(box, text)) Toast.makeText(c, "Copied", Toast.LENGTH_SHORT).show();
    }

    private static AccessibilityNodeInfo box(Context c, String text) {
        Grabber g = Grabber.on;
        AccessibilityNodeInfo top = g == null ? null : g.getRootInActiveWindow();
        if (top == null || Links.closed(c, top.getPackageName())) return null;
        AccessibilityNodeInfo box = top.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (box == null || !box.isVisibleToUser() || !box.isEnabled() || Grabber.address(box)) return null;
        String about = box.getHintText() + " " + box.getContentDescription() + " " + box.getViewIdResourceName();
        return takes(text, box.isEditable(), box.isPassword(), box.getInputType(), box.isMultiLine(), about) ? box : null;
    }

    private static boolean put(AccessibilityNodeInfo box, String text) {
        if (box.getActionList().contains(AccessibilityAction.ACTION_PASTE) && box.performAction(AccessibilityNodeInfo.ACTION_PASTE)) return true;
        if (!box.getActionList().contains(AccessibilityAction.ACTION_SET_TEXT)) return false;
        String old = box.isShowingHintText() || box.getText() == null ? "" : box.getText().toString();
        int at = old.isEmpty() ? 0 : box.getTextSelectionStart(), to = old.isEmpty() ? 0 : box.getTextSelectionEnd();
        Bundle b = new Bundle();
        b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, merge(old, at, to, text));
        return box.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b);
    }
}
