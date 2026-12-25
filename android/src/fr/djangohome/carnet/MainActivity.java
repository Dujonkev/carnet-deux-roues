package fr.djangohome.carnet;

import android.app.Activity;
import android.appwidget.AppWidgetManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.LocalDate;
import java.time.YearMonth;
import java.time.format.TextStyle;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Écran unique, avec quatre onglets : accueil, pneus, entretien et journal. */
public class MainActivity extends Activity {

    interface Done { void run(); }

    static final int HOME = 0, TYRES = 1, SERVICE = 2, LOG = 3;
    private static final int REQ_BLUETOOTH = 1, REQ_EXPORT = 2;
    private static final String[] WHEELS = {"front", "rear"}, WHEEL_NAMES = {"Avant", "Arrière"};
    private static final String[] KINDS = {"energy", "repair", "gear", "other"}, KIND_NAMES = {"Énergie", "Réparation", "Équipement", "Autre"};

    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Map<String, Tpms> heard = new LinkedHashMap<>();
    private final Set<String> sent = new HashSet<>();
    private SharedPreferences prefs;
    private Kit k;
    private TpmsScanner scanner;
    private LinearLayout content, navBar;
    private ScrollView scroll;
    private TextView status;
    private JSONObject data;
    private int tab = HOME;
    private String scanNote = "";
    private boolean askedToScan;

    // ------------------------------------------------------------------ cycle de vie

    @Override
    protected void onCreate(Bundle state) {
        prefs = Api.prefs(this);
        boolean dark = Kit.isDark(this, prefs);
        setTheme(dark ? android.R.style.Theme_Material_NoActionBar : android.R.style.Theme_Material_Light_NoActionBar);
        super.onCreate(state);
        k = new Kit(this, dark);
        scanner = new TpmsScanner(this, new TpmsScanner.Listener() {
            @Override public void found(Tpms t) { heard(t); }
            @Override public void ended(String problem) { scanEnded(problem); }
        });

        LinearLayout root = k.vertical();
        root.setBackgroundColor(k.bg);
        LinearLayout header = k.horizontal();
        header.setPadding(k.dp(20), k.dp(8), k.dp(8), k.dp(8));
        LinearLayout titles = k.vertical();
        titles.addView(k.text("Carnet deux-roues", 22, k.text, true));
        status = k.text("", 13, k.muted, false);
        status.setMaxLines(3);
        titles.addView(status);
        header.addView(titles, Kit.weight());
        header.addView(k.iconButton(R.drawable.ic_refresh, "Actualiser", k.text, this::refresh));
        header.addView(k.iconButton(R.drawable.ic_settings, "Réglages", k.text, () -> showSettings(false)));
        root.addView(header, Kit.fill());

        scroll = new ScrollView(this);
        scroll.setVerticalScrollBarEnabled(false);
        content = k.vertical();
        content.setPadding(k.dp(16), k.dp(4), k.dp(16), k.dp(24));
        scroll.addView(content);
        root.addView(scroll, new LinearLayout.LayoutParams(Kit.FILL, 0, 1));
        root.addView(k.divider());
        navBar = k.horizontal();
        navBar.setPadding(k.dp(8), k.dp(2), k.dp(8), k.dp(2));
        root.addView(navBar, Kit.fill());
        setContentView(root);
        k.edgeToEdge(getWindow(), root);

        data = Api.saved(this);
        if (state != null) tab = state.getInt("tab", HOME);
        else open(getIntent());
        showStatus();
        render(true);
        if (!Api.configured(this)) showSettings(true);
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putInt("tab", tab);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        open(intent);
        render(true);
    }

    /** Un widget ouvre le deux-roues et l'onglet qu'il montre. */
    private void open(Intent intent) {
        tab = Math.max(HOME, Math.min(LOG, intent.getIntExtra("tab", tab)));
        String id = intent.getStringExtra("vehicle");
        if (id != null && !id.isEmpty()) prefs.edit().putString("vehicle", id).apply();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (Api.configured(this)) refresh();
        if (tab == TYRES) listenIfPaired();
    }

    @Override
    protected void onPause() {
        super.onPause();
        scanner.stop(null);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        io.shutdown();
    }

    // ------------------------------------------------------------------ données

    private JSONObject vehicle() { return Api.vehicle(data, prefs.getString("vehicle", "")); }

    private void toast(String message) { Toast.makeText(this, message, Toast.LENGTH_LONG).show(); }

    private void background(Runnable work) { if (!io.isShutdown()) io.execute(work); }

    private void front(Runnable work) { ui.post(() -> { if (!isFinishing() && !isDestroyed()) work.run(); }); }

    private static String explain(Exception e) {
        return e instanceof Api.Problem ? e.getMessage() : "Home Assistant ne répond pas. Vérifie le réseau.";
    }

    private void showStatus() {
        long at = data == null ? 0 : data.optLong("at");
        status.setTextColor(k.muted);
        status.setText(at == 0 ? "" : "Actualisé " + Format.ago(Instant.ofEpochMilli(at)));
    }

    private void refresh() {
        if (!Api.configured(this)) { showSettings(true); return; }
        background(() -> {
            try {
                JSONObject fresh = Api.refresh(this);
                front(() -> { data = fresh; showStatus(); render(false); Widgets.update(this); });
            } catch (Exception e) {
                front(() -> { status.setTextColor(k.bad); status.setText(explain(e)); });
            }
        });
    }

    /** Envoie une action pour le deux-roues affiché, puis relit le carnet. */
    private void send(String action, JSONObject body, String success, Done then) {
        JSONObject v = vehicle();
        if (v == null) return;
        try { body.put("device_id", v.optString("device_id")); } catch (Exception ignored) { }
        background(() -> {
            try {
                Api.action(this, action, body, false);
                front(() -> { if (success != null) toast(success); if (then != null) then.run(); refresh(); });
            } catch (Exception e) {
                front(() -> toast(explain(e)));
            }
        });
    }

    private static JSONObject json(Object... pairs) {
        JSONObject o = new JSONObject();
        try { for (int i = 0; i < pairs.length; i += 2) if (pairs[i + 1] != null) o.put((String) pairs[i], pairs[i + 1]); } catch (Exception ignored) { }
        return o;
    }

    private static Double decimal(EditText e) {
        try { return Double.parseDouble(e.getText().toString().trim().replace(" ", "").replace(',', '.')); } catch (Exception x) { return null; }
    }

    // ------------------------------------------------------------------ affichage

    private void render(boolean top) {
        k.nav(navBar, new int[]{R.drawable.ic_home, R.drawable.ic_tyre, R.drawable.ic_build, R.drawable.ic_euro},
                new String[]{"Accueil", "Pneus", "Entretien", "Journal"}, tab, i -> {
                    if (tab == TYRES && i != TYRES) scanner.stop(null);
                    tab = i;
                    render(true);
                    if (i == TYRES) listenIfPaired();
                });
        content.removeAllViews();
        JSONObject v = vehicle();
        if (v == null) {
            content.addView(k.empty(R.drawable.ic_two_wheeler, data == null ? "Pas encore de données" : "Aucun deux-roues",
                    data == null ? "Connecte l'appli à Home Assistant, puis actualise."
                            : "Ajoute-en un dans Home Assistant : Paramètres → Appareils et services → Carnet deux-roues."));
        } else {
            vehicles(v);
            if (tab == HOME) home(v);
            else if (tab == TYRES) tyres(v);
            else if (tab == SERVICE) service(v);
            else log(v);
        }
        if (top) scroll.scrollTo(0, 0);
    }

    private void vehicles(JSONObject current) {
        JSONArray all = data.optJSONArray("vehicles");
        if (all == null || all.length() < 2) return;
        String[] names = new String[all.length()];
        int selected = 0;
        for (int i = 0; i < names.length; i++) {
            names[i] = all.optJSONObject(i).optString("name");
            if (all.optJSONObject(i) == current) selected = i;
        }
        content.addView(k.chips(names, selected, i -> {
            prefs.edit().putString("vehicle", all.optJSONObject(i).optString("device_id")).apply();
            sent.clear();
            render(true);
            Widgets.update(this);
        }));
        k.space(content, 12);
    }

    private void home(JSONObject v) {
        String currency = v.optString("currency", "EUR");
        LinearLayout hero = k.heroCard();
        hero.addView(k.text(v.optString("name"), 17, k.onHero, true));
        TextView km = k.digits(Format.km(Math.floor(Format.number(v, "odometer"))), 40, k.onHero);
        km.setSingleLine(true);
        hero.addView(km);
        k.space(hero, 10);
        List<View> figures = new ArrayList<>();
        figures.add(k.figure(Format.km(Format.number(v, "month_km")), "ce mois-ci", k.onHero));
        double battery = Format.number(v, "battery"), range = Format.number(v, "range_km");
        if (!Double.isNaN(battery)) figures.add(k.figure(Math.round(battery) + " %", "batterie", k.onHero));
        if (!Double.isNaN(range)) figures.add(k.figure(Format.km(range), "autonomie", k.onHero));
        if (figures.size() < 3) figures.add(k.figure(Format.km(Format.number(v, "daily_average")), "par jour", k.onHero));
        hero.addView(k.row(figures.toArray(new View[0])), Kit.fill());
        k.space(hero, 16);
        hero.addView(k.row(k.button(R.drawable.ic_straighten, "Relever", Kit.HERO, this::askOdometer),
                k.button(R.drawable.ic_add, "Dépense", Kit.HERO_TONAL, this::askNote)), Kit.fill());
        content.addView(hero, Kit.fill());

        JSONObject tyres = v.optJSONObject("tyres");
        if (tyres != null && tyres.length() > 0) {
            content.addView(k.section("Pneus", "Mesurer", () -> { tab = TYRES; render(true); listen(); }));
            content.addView(tyreCards(v), Kit.fill());
        }
        JSONArray dues = v.optJSONArray("reminders");
        if (dues != null && dues.length() > 0) {
            content.addView(k.section("Prochaine échéance", "Tout voir", () -> { tab = SERVICE; render(true); }));
            content.addView(due(dues.optJSONObject(0)), Kit.fill());
        }
        content.addView(k.section("Cette année", null, null));
        content.addView(k.row(k.stat(R.drawable.ic_straighten, Format.km(Format.number(v, "year_km")), "parcourus", k.accent),
                k.stat(R.drawable.ic_euro, Format.money(Format.number(v, "year_cost"), currency), "dépensés", k.accent),
                k.stat(R.drawable.ic_history, Format.money(Format.number(v, "cost_per_km"), currency), "par km", k.accent)), Kit.fill());
        months(v.optJSONObject("months"));
        place(v);
    }

    /** Kilomètres des douze derniers mois. */
    private void months(JSONObject months) {
        if (months == null) return;
        double top = 0;
        List<String> keys = new ArrayList<>();
        for (Iterator<String> it = months.keys(); it.hasNext(); ) keys.add(it.next());
        java.util.Collections.sort(keys);
        for (String key : keys) top = Math.max(top, months.optDouble(key, 0));
        if (top <= 0) return;
        content.addView(k.section("Kilomètres par mois", null, null));
        LinearLayout card = k.card(), bars = k.horizontal();
        bars.setGravity(Gravity.BOTTOM);
        for (int i = 0; i < keys.size(); i++) {
            double km = months.optDouble(keys.get(i), 0);
            LinearLayout col = k.vertical();
            col.setGravity(Gravity.CENTER_HORIZONTAL);
            View bar = new View(this);
            bar.setBackground(k.round(i == keys.size() - 1 ? k.accent : Kit.alpha(k.accent, 0x66), 4));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(Kit.FILL, Math.max(k.dp(2), (int) (k.dp(96) * km / top)));
            lp.leftMargin = lp.rightMargin = k.dp(3);
            col.addView(bar, lp);
            java.time.Month m = YearMonth.parse(keys.get(i)).getMonth();
            TextView t = k.text(m.getDisplayName(TextStyle.NARROW, Format.FR), 12, k.muted, false);
            t.setPadding(0, k.dp(5), 0, 0);
            col.addView(t, Kit.wrap());
            col.setContentDescription(m.getDisplayName(TextStyle.FULL, Format.FR) + " : " + Format.km(km));
            bars.addView(col, Kit.weight());
        }
        card.addView(bars, Kit.fill());
        content.addView(card, Kit.fill());
    }

    private void place(JSONObject v) {
        double lat = Format.number(v, "latitude"), lon = Format.number(v, "longitude");
        if (Double.isNaN(lat) || Double.isNaN(lon)) return;
        content.addView(k.section("Position", null, null));
        LinearLayout card = k.card(), row = k.horizontal();
        row.addView(k.text(Format.place(Format.text(v, "location")), 16, k.text, true), Kit.weight());
        row.addView(k.small("Y aller", k.accent, () -> {
            String at = lat + "," + lon;
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("geo:" + at + "?q=" + at + "(" + Uri.encode(v.optString("name")) + ")")));
            } catch (Exception e) { toast("Aucune appli de navigation trouvée."); }
        }));
        card.addView(row, Kit.fill());
        content.addView(card, Kit.fill());
    }

    private View tyreCards(JSONObject v) {
        View[] cards = new View[2];
        for (int i = 0; i < 2; i++) {
            JSONObject t = v.optJSONObject("tyres") == null ? null : v.optJSONObject("tyres").optJSONObject(WHEELS[i]);
            String state = Format.text(t, "status");
            boolean bad = Format.bad(state);
            LinearLayout c = k.card();
            if (bad) c.setBackground(k.outlined(k.surface, 22, k.bad));
            c.addView(k.text(WHEEL_NAMES[i], 13.5f, k.muted, true));
            LinearLayout value = k.horizontal();
            value.setGravity(Gravity.BOTTOM);
            value.addView(k.digits(Format.bar(Format.number(t, "pressure")), 28, bad ? k.bad : k.text));
            TextView unit = k.text(" bar", 14, k.muted, true);
            unit.setPadding(0, 0, 0, k.dp(5));
            value.addView(unit);
            c.addView(value);
            String label = Format.tyre(state, t);
            if (!label.isEmpty()) c.addView(k.text(label, 14, bad ? k.bad : "ok".equals(state) ? k.good : k.muted, true));
            double target = Format.number(t, "target"), heat = Format.number(t, "temperature");
            if (!Double.isNaN(target)) c.addView(k.text("visé " + Format.bar(target) + " bar", 13, k.muted, false));
            String at = Format.text(t, "measured_at");
            if (!at.isEmpty()) c.addView(k.text((Double.isNaN(heat) ? "" : String.format(Format.FR, "%.0f °C · ", heat)) + Format.ago(at), 13, k.muted, false));
            cards[i] = c;
        }
        return k.row(cards);
    }

    // ------------------------------------------------------------------ pneus

    private String paired(int wheel) {
        JSONObject v = vehicle();
        return v == null ? "" : prefs.getString("tpms_" + v.optString("device_id") + "_" + WHEELS[wheel], "");
    }

    private void pair(int wheel, String address) {
        String base = "tpms_" + vehicle().optString("device_id") + "_";
        SharedPreferences.Editor e = prefs.edit().putString(base + WHEELS[wheel], address);
        // Un capteur n'est que sur une roue.
        if (address.equals(paired(1 - wheel))) e.remove(base + WHEELS[1 - wheel]);
        e.apply();
        sent.clear();
        Tpms t = heard.get(address);
        if (t != null) sendTyre(wheel, t);
        render(false);
    }

    private void tyres(JSONObject v) {
        content.addView(tyreCards(v), Kit.fill());
        k.space(content, 14);
        boolean on = scanner.running();
        content.addView(k.button(R.drawable.ic_bluetooth, on ? "Arrêter l'écoute" : "Lire les capteurs", on ? Kit.TONAL : Kit.PRIMARY,
                () -> { if (scanner.running()) scanner.stop(null); else listen(); }), Kit.fill());
        k.space(content, 8);
        content.addView(k.button(R.drawable.ic_edit, "Saisir une pression", Kit.TONAL, this::askTyre), Kit.fill());
        TextView note = k.text(on ? "J'écoute pendant une minute, reste près du deux-roues. Un capteur endormi se réveille souvent en roulant quelques mètres." : scanNote, 14, k.muted, false);
        note.setPadding(k.dp(4), k.dp(12), k.dp(4), 0);
        if (note.length() > 0) content.addView(note);

        if (!heard.isEmpty()) {
            content.addView(k.section("Capteurs entendus", null, null));
            LinearLayout card = k.card();
            boolean first = true;
            for (Tpms t : heard.values()) {
                if (!first) { k.space(card, 14); card.addView(k.divider()); k.space(card, 14); }
                first = false;
                card.addView(k.text(Tpms.name(t.address), 16, k.text, true));
                card.addView(k.text(String.format(Format.FR, "%.2f bar · %.0f °C · pile %d %%", t.bar, t.celsius, t.battery), 14, k.muted, false));
                k.space(card, 8);
                int wheel = t.address.equals(paired(0)) ? 0 : t.address.equals(paired(1)) ? 1 : -1;
                card.addView(k.chips(WHEEL_NAMES, wheel, i -> pair(i, t.address)));
            }
            content.addView(card, Kit.fill());
        }
        TextView help = k.text("Mesure les pneus à froid : ils montent en roulant. La pression visée se règle dans Home Assistant, dans les réglages du deux-roues. "
                + "L'appli lit les capteurs de type TPMSII. Pour un autre modèle, saisis la pression.", 13, k.muted, false);
        help.setPadding(k.dp(4), k.dp(18), k.dp(4), 0);
        content.addView(help);
    }

    private void listenIfPaired() {
        if (vehicle() != null && TpmsScanner.allowed(this) && !(paired(0) + paired(1)).isEmpty()) listen();
    }

    private void listen() {
        if (!TpmsScanner.allowed(this)) {
            requestPermissions(TpmsScanner.permissions(), REQ_BLUETOOTH);
            return;
        }
        heard.clear();
        sent.clear();
        scanNote = "";
        scanner.start();
        if (scanner.running()) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        render(false);
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        if (code != REQ_BLUETOOTH) return;
        if (TpmsScanner.allowed(this)) { listen(); return; }
        // Android n'affiche plus la question après deux refus.
        if (askedToScan || !shouldShowRequestPermissionRationale(TpmsScanner.permissions()[0])) {
            Sheet.confirm(k, "Autorisation manquante", "Pour entendre les capteurs, autorise les « Appareils à proximité » (ou la position avant Android 12) dans les réglages du téléphone.",
                    "Ouvrir les réglages", false, () -> startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName()))));
        }
        askedToScan = true;
    }

    private void heard(Tpms t) {
        Tpms before = heard.put(t.address, t);
        for (int i = 0; i < 2; i++) if (t.address.equals(paired(i)) && sent.add(t.address)) sendTyre(i, t);
        if (tab == TYRES && (before == null || before.bar != t.bar)) render(false);
        // Les deux roues sont lues : inutile de continuer à écouter.
        if (!paired(0).isEmpty() && !paired(1).isEmpty() && sent.contains(paired(0)) && sent.contains(paired(1))) scanner.stop(null);
    }

    private void sendTyre(int wheel, Tpms t) {
        send("set_tyre_pressure", json("wheel", WHEELS[wheel], "pressure", t.bar, "temperature", t.celsius, "battery", t.battery),
                WHEEL_NAMES[wheel] + " : " + Format.bar(t.bar) + " bar", null);
    }

    private void scanEnded(String problem) {
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        scanNote = problem != null ? problem : heard.isEmpty() ? "Aucun capteur entendu. Rapproche-toi, ou roule quelques mètres puis recommence."
                : sent.isEmpty() ? "Indique la roue de chaque capteur : l'appli s'en souviendra." : "";
        if (tab == TYRES && !isFinishing()) render(false);
    }

    private void askTyre() {
        Sheet s = new Sheet(k, "Pression relevée");
        int[] wheel = {0};
        s.body.addView(k.liveSegmented(WHEEL_NAMES, 0, i -> wheel[0] = i), Kit.fill());
        EditText bar = k.field(s.body, "Pression (bar)", "", Sheet.DECIMAL);
        EditText heat = k.field(s.body, "Température (°C), facultatif", "", Sheet.DECIMAL | InputType.TYPE_NUMBER_FLAG_SIGNED);
        s.footer(k.button(R.drawable.ic_check, "Enregistrer", Kit.PRIMARY, () -> {
            Double p = decimal(bar), t = decimal(heat);
            if (p == null || p < 0 || p > 15) { bar.setError("Entre 0 et 15 bar"); bar.requestFocus(); return; }
            send("set_tyre_pressure", json("wheel", WHEELS[wheel[0]], "pressure", p, "temperature", t), "Pression notée", s.dialog::dismiss);
        }));
        s.show();
    }

    // ------------------------------------------------------------------ entretien

    private View due(JSONObject d) {
        String state = d.optString("status");
        int color = "overdue".equals(state) ? k.bad : "soon".equals(state) ? k.warn : k.good;
        LinearLayout c = k.card(), row = k.horizontal();
        LinearLayout texts = k.vertical();
        texts.addView(k.text(d.optString("name"), 16.5f, k.text, true));
        texts.addView(k.text(Format.remaining(d), 14, k.muted, false));
        String date = Format.text(d, "expected_date");
        if (!date.isEmpty() && !"overdue".equals(state)) texts.addView(k.text("vers le " + Format.day(date), 14, k.muted, false));
        row.addView(texts, Kit.weight());
        row.addView(k.small("Fait", k.accent, () -> Sheet.confirm(k, d.optString("name") + " : fait ?",
                "L'échéance repart d'aujourd'hui et du kilométrage actuel.", "C'est fait", false,
                () -> send("mark_done", json("reminder", d.optString("id")), "Noté", null))));
        c.addView(row, Kit.fill());
        k.space(c, 12);
        c.addView(k.progress(d.optInt("wear") / 100.0, color, k.surface2), Kit.fill());
        return c;
    }

    private void service(JSONObject v) {
        JSONArray dues = v.optJSONArray("reminders");
        if (dues == null || dues.length() == 0) {
            content.addView(k.empty(R.drawable.ic_build, "Aucune échéance", "Ajoute-les dans Home Assistant, dans Carnet deux-roues."));
            return;
        }
        for (int i = 0; i < dues.length(); i++) {
            if (i > 0) k.space(content, 10);
            content.addView(due(dues.optJSONObject(i)), Kit.fill());
        }
        TextView help = k.text("Les intervalles se règlent dans Home Assistant. Suis ceux du manuel de ton deux-roues.", 13, k.muted, false);
        help.setPadding(k.dp(4), k.dp(16), k.dp(4), 0);
        content.addView(help);
    }

    private void askOdometer() {
        Sheet s = new Sheet(k, "Relever le compteur");
        s.body.addView(k.text("Recopie le kilométrage affiché sur le deux-roues.", 14, k.muted, false));
        EditText km = k.field(s.body, "Kilométrage", String.valueOf((long) Math.floor(vehicle().optDouble("odometer", 0))), Sheet.NUMBER);
        s.footer(k.button(R.drawable.ic_check, "Enregistrer", Kit.PRIMARY, () -> {
            Double value = decimal(km);
            if (value == null || value > 999999) { km.setError("Kilométrage incorrect"); km.requestFocus(); return; }
            send("set_odometer", json("odometer", value), "Compteur à jour", s.dialog::dismiss);
        }));
        s.show();
    }

    // ------------------------------------------------------------------ journal

    private void log(JSONObject v) {
        String currency = v.optString("currency", "EUR");
        JSONArray lines = v.optJSONArray("log");
        content.addView(k.row(k.button(R.drawable.ic_add, "Ajouter", Kit.PRIMARY, this::askNote),
                k.button(R.drawable.ic_file_download, "Exporter", Kit.TONAL, this::export)), Kit.fill());
        content.addView(k.section("Cette année : " + Format.money(Format.number(v, "year_cost"), currency), null, null));
        if (lines == null || lines.length() == 0) {
            content.addView(k.empty(R.drawable.ic_notes, "Journal vide", "Tes dépenses et tes entretiens s'afficheront ici."));
            return;
        }
        LinearLayout card = k.card();
        for (int i = 0; i < lines.length(); i++) {
            JSONObject l = lines.optJSONObject(i);
            if (i > 0) { k.space(card, 6); card.addView(k.divider()); k.space(card, 6); }
            LinearLayout row = k.horizontal(), texts = k.vertical();
            texts.addView(k.text(l.optString("text"), 15.5f, k.text, true));
            texts.addView(k.text(Format.day(l.optString("date")) + " · " + Format.km(l.optDouble("km")), 13, k.muted, false));
            row.addView(texts, Kit.weight());
            if (l.optDouble("cost", 0) > 0) row.addView(k.digits(Format.money(l.optDouble("cost"), currency), 15, k.text));
            row.addView(k.iconButton(R.drawable.ic_delete, "Effacer " + l.optString("text"), k.muted, () -> Sheet.confirm(k, "Effacer cette ligne ?",
                    l.optString("text") + "\nC'est définitif.", "Effacer", true, () -> send("remove_note", json("note_id", l.optString("id")), "Ligne effacée", null))));
            card.addView(row, Kit.fill());
        }
        content.addView(card, Kit.fill());
    }

    private void askNote() {
        Sheet s = new Sheet(k, "Nouvelle dépense");
        int[] kind = {0};
        s.body.addView(k.liveChips(KIND_NAMES, 0, i -> kind[0] = i));
        EditText what = k.field(s.body, "Quoi ?", "", Sheet.TEXT);
        what.setHint("Recharge, pneu arrière…");
        EditText cost = k.field(s.body, "Prix, facultatif", "", Sheet.DECIMAL);
        String[] day = {LocalDate.now().toString()};
        k.space(s.body, 14);
        LinearLayout date = k.vertical();
        Done[] show = new Done[1];
        show[0] = () -> {
            date.removeAllViews();
            date.addView(k.button(R.drawable.ic_event, Format.day(day[0]), Kit.TONAL, () -> {
                LocalDate d = LocalDate.parse(day[0]);
                android.app.DatePickerDialog p = new android.app.DatePickerDialog(this, (x, y, m, n) -> { day[0] = LocalDate.of(y, m + 1, n).toString(); show[0].run(); },
                        d.getYear(), d.getMonthValue() - 1, d.getDayOfMonth());
                p.getDatePicker().setMaxDate(System.currentTimeMillis());
                p.show();
            }), Kit.fill());
        };
        show[0].run();
        s.body.addView(date, Kit.fill());
        s.footer(k.button(R.drawable.ic_check, "Ajouter", Kit.PRIMARY, () -> {
            String text = what.getText().toString().trim();
            Double price = decimal(cost);
            if (text.isEmpty() || text.length() > 200) { what.setError("De 1 à 200 caractères"); what.requestFocus(); return; }
            if (price == null && cost.length() > 0) { cost.setError("Prix incorrect"); cost.requestFocus(); return; }
            send("add_note", json("text", text, "kind", KINDS[kind[0]], "cost", price == null ? 0 : price, "date", day[0]), "Ajouté au journal", s.dialog::dismiss);
        }));
        s.show();
    }

    private void export() {
        try {
            startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("text/csv")
                    .putExtra(Intent.EXTRA_TITLE, "carnet-" + LocalDate.now() + ".csv"), REQ_EXPORT);
        } catch (Exception e) { toast("Ce téléphone ne permet pas de choisir un fichier."); }
    }

    @Override
    protected void onActivityResult(int code, int result, Intent intent) {
        super.onActivityResult(code, result, intent);
        JSONObject v = vehicle();
        if (code != REQ_EXPORT || result != RESULT_OK || intent == null || intent.getData() == null || v == null) return;
        try (OutputStream out = getContentResolver().openOutputStream(intent.getData(), "wt")) {
            out.write(csv(v).getBytes(StandardCharsets.UTF_8));
            toast("Journal exporté");
        } catch (Exception e) { toast("Export impossible."); }
    }

    /** Lisible par Excel et LibreOffice en français. */
    static String csv(JSONObject v) {
        StringBuilder out = new StringBuilder("\uFEFFDate;Kilométrage;Type;Description;Prix\r\n");
        JSONArray lines = v.optJSONArray("log");
        for (int i = 0; lines != null && i < lines.length(); i++) {
            JSONObject l = lines.optJSONObject(i);
            String text = l.optString("text").replace("\"", "\"\"").replaceAll("[\\r\\n]+", " "), kind = "Entretien";
            for (int j = 0; j < KINDS.length; j++) if (KINDS[j].equals(l.optString("kind"))) kind = KIND_NAMES[j];
            // Un tableur ne doit pas prendre une description pour une formule.
            if (text.matches("(?s)^[=+\\-@\\t].*")) text = "'" + text;
            out.append(l.optString("date")).append(';').append(Math.round(l.optDouble("km", 0))).append(';').append(kind).append(";\"").append(text)
                    .append("\";").append(String.format(Format.FR, "%.2f", l.optDouble("cost", 0))).append("\r\n");
        }
        return out.toString();
    }

    // ------------------------------------------------------------------ réglages

    private void showSettings(boolean first) {
        Sheet s = new Sheet(k, first ? "Bienvenue" : "Réglages", !first);
        String[] themes = {"auto", "light", "dark"};
        String before = prefs.getString("theme", "auto");
        int[] theme = {"light".equals(before) ? 1 : "dark".equals(before) ? 2 : 0};
        if (!first) {
            s.body.addView(k.section("Apparence", null, null));
            s.body.addView(k.liveSegmented(new String[]{"Automatique", "Clair", "Sombre"}, theme[0], i -> theme[0] = i));
            s.body.addView(k.section("Widgets de l'écran d'accueil", null, null));
            for (int i = 0; i < Widgets.NAMES.length; i++) {
                int index = i;
                if (i > 0) k.space(s.body, 8);
                s.body.addView(k.button(R.drawable.ic_add, Widgets.NAMES[i], Kit.TONAL, () -> pin(index)), Kit.fill());
            }
            s.body.addView(k.section("Connexion", null, null));
        }
        s.body.addView(k.text("Il faut l'adresse HTTPS de ton Home Assistant et un jeton d'accès longue durée.\n"
                + "Pour le créer : Home Assistant → ton profil → Sécurité → Jetons d'accès longue durée.", 14, k.muted, false));
        EditText url = k.field(s.body, "Adresse de Home Assistant", prefs.getString("url", ""), InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        url.setHint("https://ha.exemple.fr");
        EditText token = k.field(s.body, "Jeton d'accès longue durée", Api.token(this), InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        s.footer(k.button(R.drawable.ic_check, first ? "Se connecter" : "Enregistrer", Kit.PRIMARY, () -> {
            String u = url.getText().toString().trim(), t = token.getText().toString().trim();
            if (!u.startsWith("https://")) { url.setError("Doit commencer par https://"); url.requestFocus(); return; }
            if (t.isEmpty()) { token.setError("Obligatoire"); token.requestFocus(); return; }
            try { SecureStore.putString(prefs, "token", t); } catch (Exception e) { toast("Le jeton n'a pas pu être chiffré."); return; }
            if (!u.equals(prefs.getString("url", ""))) { Api.forget(this); data = null; }
            prefs.edit().putString("url", u).putString("theme", themes[theme[0]]).apply();
            s.dialog.dismiss();
            if (!themes[theme[0]].equals(before)) { recreate(); return; }
            render(true);
            refresh();
        }));
        s.show();
    }

    private void pin(int index) {
        AppWidgetManager m = getSystemService(AppWidgetManager.class);
        if (m == null || !m.requestPinAppWidget(new ComponentName(this, Widgets.ALL[index]), null, null)) {
            toast("Appuie longtemps sur l'écran d'accueil, puis Widgets → Carnet deux-roues.");
        }
    }
}
