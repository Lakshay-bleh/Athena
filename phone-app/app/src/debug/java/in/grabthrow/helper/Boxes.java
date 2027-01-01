package in.grabthrow.helper;

import android.app.Activity;
import android.os.Bundle;
import android.text.InputType;
import android.util.Log;
import android.widget.EditText;
import android.widget.LinearLayout;

/** Test builds only: one box to type in, and what stands in it afterwards. */
public class Boxes extends Activity {
    private EditText e;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        String kind = getIntent().getStringExtra("kind");
        LinearLayout l = new LinearLayout(this);
        l.setPadding(60, 300, 60, 0);
        e = new EditText(this);
        e.setHint("Message");
        e.setInputType(InputType.TYPE_CLASS_TEXT | (kind.equals("many") ? InputType.TYPE_TEXT_FLAG_MULTI_LINE : kind.equals("pass") ? InputType.TYPE_TEXT_VARIATION_PASSWORD : 0));
        e.setText("old");
        e.setSelection(1);
        e.setOnEditorActionListener((v, id, k) -> { Log.i("Boxes", "sent"); return true; });
        l.setFocusableInTouchMode(true);
        l.addView(e, new LinearLayout.LayoutParams(-1, -2));
        setContentView(l);
        if (kind.equals("none")) l.requestFocus(); else e.requestFocus();
        tick();
    }

    private void tick() {
        Log.i("Boxes", "has " + e.getText().toString().replace("\n", "/"));
        if (!isDestroyed()) e.postDelayed(this::tick, 400);
    }
}
