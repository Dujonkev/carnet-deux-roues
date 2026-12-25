package fr.djangohome.carnet;

import android.app.Activity;
import android.appwidget.AppWidgetManager;
import android.content.Intent;
import android.os.Bundle;
import android.widget.LinearLayout;

import org.json.JSONArray;
import org.json.JSONObject;

/** Choix du deux-roues affiché par un widget. */
public class WidgetSetup extends Activity {

    @Override
    protected void onCreate(Bundle state) {
        boolean dark = Kit.isDark(this, Api.prefs(this));
        setTheme(dark ? android.R.style.Theme_Material_NoActionBar : android.R.style.Theme_Material_Light_NoActionBar);
        super.onCreate(state);
        int id = getIntent().getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID);
        Intent answer = new Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        setResult(RESULT_CANCELED, answer);
        if (id == AppWidgetManager.INVALID_APPWIDGET_ID) { finish(); return; }
        JSONObject data = Api.saved(this);
        JSONArray all = data == null ? null : data.optJSONArray("vehicles");
        if (all == null || all.length() < 2) { done(id, "", answer); return; }

        Kit k = new Kit(this, dark);
        LinearLayout root = k.vertical();
        root.setBackgroundColor(k.bg);
        LinearLayout body = k.vertical();
        body.setPadding(k.dp(20), k.dp(24), k.dp(20), k.dp(24));
        body.addView(k.text("Quel deux-roues afficher ?", 22, k.text, true));
        for (int i = 0; i < all.length(); i++) {
            JSONObject v = all.optJSONObject(i);
            k.space(body, 12);
            body.addView(k.button(R.drawable.ic_two_wheeler, v.optString("name"), Kit.TONAL, () -> done(id, v.optString("device_id"), answer)), Kit.fill());
        }
        root.addView(body, Kit.fill());
        setContentView(root);
        k.edgeToEdge(getWindow(), root);
    }

    private void done(int id, String vehicle, Intent answer) {
        Api.prefs(this).edit().putString("widget_" + id, vehicle).apply();
        Widgets.update(this);
        Widgets.start(this);
        setResult(RESULT_OK, answer);
        finish();
    }
}
