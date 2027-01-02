package in.grabthrow.helper;

import android.content.Context;
import android.text.InputType;
import android.view.KeyEvent;
import android.view.View;
import android.view.inputmethod.BaseInputConnection;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.view.inputmethod.InputMethodManager;
import java.util.function.Consumer;
import org.json.JSONException;
import org.json.JSONObject;

/** The place where the phone's keyboard writes for another device: every letter goes on at once and none stays here. */
class Typist extends View {
    private final Consumer<String> tell;

    Typist(Context c, Consumer<String> tell) {
        super(c);
        this.tell = tell;
        setFocusable(true);
        setFocusableInTouchMode(true);
    }

    void type() {
        requestFocus();
        getContext().getSystemService(InputMethodManager.class).showSoftInput(this, 0);
    }

    @Override public boolean onCheckIsTextEditor() { return true; }

    @Override public InputConnection onCreateInputConnection(EditorInfo i) {
        i.inputType = InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD;
        i.imeOptions = EditorInfo.IME_FLAG_NO_FULLSCREEN | EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | EditorInfo.IME_ACTION_NONE;
        return new BaseInputConnection(this, false) {
            private String half = "";
            @Override public boolean commitText(CharSequence t, int at) { half = ""; return text(t); }
            @Override public boolean setComposingText(CharSequence t, int at) { half = t.toString(); return true; }
            @Override public boolean finishComposingText() { String t = half; half = ""; return text(t); }
            @Override public boolean deleteSurroundingText(int before, int after) {
                for (int n = 0; n < Math.min(50, before); n++) key("BackSpace");
                return true;
            }
            @Override public boolean sendKeyEvent(KeyEvent e) { return e.getAction() == KeyEvent.ACTION_DOWN ? onKeyDown(e.getKeyCode(), e) : true; }
        };
    }

    @Override public boolean onKeyDown(int code, KeyEvent e) {
        String k = switch (code) {
            case KeyEvent.KEYCODE_DEL -> "BackSpace";
            case KeyEvent.KEYCODE_FORWARD_DEL -> "Delete";
            case KeyEvent.KEYCODE_ENTER -> "Return";
            case KeyEvent.KEYCODE_TAB -> "Tab";
            case KeyEvent.KEYCODE_DPAD_LEFT -> "Left";
            case KeyEvent.KEYCODE_DPAD_RIGHT -> "Right";
            case KeyEvent.KEYCODE_DPAD_UP -> "Up";
            case KeyEvent.KEYCODE_DPAD_DOWN -> "Down";
            default -> null;
        };
        if (k != null) { key(k); return true; }
        return e.getUnicodeChar() > 31 ? text(new String(Character.toChars(e.getUnicodeChar()))) : super.onKeyDown(code, e);
    }

    private void key(String k) { tell.accept("{\"key\":\"" + k + "\"}"); }
    private boolean text(CharSequence t) {
        String[] lines = t.toString().split("\n", -1);
        for (int n = 0; n < lines.length; n++) {
            if (n > 0) key("Return");
            for (int at = 0; at < lines[n].length(); at += 400) try { tell.accept(new JSONObject().put("text", lines[n].substring(at, Math.min(lines[n].length(), at + 400))).toString()); } catch (JSONException e) { /* cannot be */ }
        }
        return true;
    }
}
