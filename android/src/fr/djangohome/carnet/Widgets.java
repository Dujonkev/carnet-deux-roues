package fr.djangohome.carnet;

import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.view.View;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;

/** Widgets de l'écran d'accueil : le deux-roues, et ses pneus. */
public final class Widgets {

    /** Grand widget : compteur, prochaine échéance et pneus. */
    public static final class Vehicle extends Provider { }

    /** Petit widget : pression avant et arrière. */
    public static final class Tyres extends Provider { }

    static final Class<?>[] ALL = {Vehicle.class, Tyres.class};
    static final String[] NAMES = {"Mon deux-roues", "Pression des pneus"};
    private static final String REFRESH = "fr.djangohome.carnet.WIDGET_REFRESH";
    private static final int JOB_PERIODIC = 1, JOB_NOW = 2;

    private Widgets() { }

    abstract static class Provider extends AppWidgetProvider {
        @Override
        public void onReceive(Context c, Intent intent) {
            if (REFRESH.equals(intent.getAction())) syncNow(c);
            else super.onReceive(c, intent);
        }

        @Override
        public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
            update(c);
            start(c);
        }

        @Override
        public void onDeleted(Context c, int[] ids) {
            SharedPreferences.Editor e = Api.prefs(c).edit();
            for (int id : ids) e.remove("widget_" + id);
            e.apply();
        }

        @Override
        public void onDisabled(Context c) {
            JobScheduler js = c.getSystemService(JobScheduler.class);
            if (js != null && !present(c)) js.cancel(JOB_PERIODIC);
        }
    }

    private static int[] ids(Context c, Class<?> type) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        return m == null ? new int[0] : m.getAppWidgetIds(new ComponentName(c, type));
    }

    static boolean present(Context c) { return ids(c, Vehicle.class).length + ids(c, Tyres.class).length > 0; }

    private static JobInfo.Builder job(Context c, int id) {
        return new JobInfo.Builder(id, new ComponentName(c, WidgetSync.class)).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY);
    }

    /** Actualise maintenant, puis toutes les 30 minutes : un carnet bouge lentement. */
    static void start(Context c) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        if (js != null && js.getPendingJob(JOB_PERIODIC) == null) js.schedule(job(c, JOB_PERIODIC).setPeriodic(30 * 60_000L).build());
        syncNow(c);
    }

    static void syncNow(Context c) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        if (js != null && Api.configured(c)) js.schedule(job(c, JOB_NOW).setOverrideDeadline(3_000).build());
    }

    static void update(Context c) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        if (m == null || !present(c)) return;
        JSONObject data = Api.saved(c);
        for (int id : ids(c, Vehicle.class)) m.updateAppWidget(id, vehicle(c, data, chosen(c, data, id), id));
        for (int id : ids(c, Tyres.class)) m.updateAppWidget(id, tyres(c, data, chosen(c, data, id), id));
    }

    private static JSONObject chosen(Context c, JSONObject data, int id) {
        String saved = Api.prefs(c).getString("widget_" + id, "");
        return Api.vehicle(data, saved.isEmpty() ? Api.prefs(c).getString("vehicle", "") : saved);
    }

    // ------------------------------------------------------------------ affichage

    static RemoteViews vehicle(Context c, JSONObject data, JSONObject v, int id) {
        RemoteViews r = new RemoteViews(c.getPackageName(), R.layout.widget_vehicle);
        r.setTextViewText(R.id.name, v == null ? "À connecter dans l'appli" : v.optString("name"));
        r.setTextViewText(R.id.updated, updated(data));
        r.setTextViewText(R.id.odometer, Format.km(v == null ? Double.NaN : Math.floor(Format.number(v, "odometer"))));
        double range = Format.number(v, "range_km"), battery = Format.number(v, "battery");
        r.setTextViewText(R.id.month, !Double.isNaN(range) ? "autonomie " + Format.km(range)
                : !Double.isNaN(battery) ? "batterie " + Math.round(battery) + " %"
                : v == null ? "" : Format.km(Format.number(v, "month_km")) + " ce mois-ci");
        JSONArray dues = v == null ? null : v.optJSONArray("reminders");
        JSONObject due = dues == null ? null : dues.optJSONObject(0);
        r.setTextViewText(R.id.due, due == null ? "Aucune échéance" : due.optString("name"));
        r.setTextViewText(R.id.due_left, due == null ? "" : Format.remaining(due));
        r.setProgressBar(R.id.due_wear, 100, due == null ? 0 : due.optInt("wear"), false);
        JSONObject tyres = v == null ? null : v.optJSONObject("tyres");
        r.setViewVisibility(R.id.tyres, tyres != null && tyres.length() > 0 ? View.VISIBLE : View.GONE);
        for (int i = 0; i < 2; i++) {
            JSONObject t = tyres == null ? null : tyres.optJSONObject(i == 0 ? "front" : "rear");
            String value = Format.bar(Format.number(t, "pressure"));
            // Un signe en plus de la valeur : la couleur seule ne se voit pas sur le dégradé.
            r.setTextViewText(i == 0 ? R.id.front : R.id.rear, Format.bad(Format.text(t, "status")) ? "⚠ " + value : value);
        }
        r.setOnClickPendingIntent(android.R.id.background, open(c, id, v, MainActivity.HOME));
        r.setOnClickPendingIntent(R.id.tyres, open(c, id, v, MainActivity.TYRES));
        r.setOnClickPendingIntent(R.id.refresh, refresh(c));
        return r;
    }

    static RemoteViews tyres(Context c, JSONObject data, JSONObject v, int id) {
        RemoteViews r = new RemoteViews(c.getPackageName(), R.layout.widget_tyres);
        r.setTextViewText(R.id.name, v == null ? "Pneus" : v.optString("name"));
        JSONObject tyres = v == null ? null : v.optJSONObject("tyres");
        String oldest = "";
        for (int i = 0; i < 2; i++) {
            JSONObject t = tyres == null ? null : tyres.optJSONObject(i == 0 ? "front" : "rear");
            String status = Format.text(t, "status"), at = Format.text(t, "measured_at");
            r.setTextViewText(i == 0 ? R.id.front : R.id.rear, Format.bar(Format.number(t, "pressure")));
            r.setTextColor(i == 0 ? R.id.front : R.id.rear, c.getColor(Format.bad(status) ? R.color.w_bad : R.color.w_text));
            r.setTextViewText(i == 0 ? R.id.front_state : R.id.rear_state, "leak".equals(status) ? "Fuite ?" : t == null ? "" : Format.tyre(status, t));
            if (!at.isEmpty() && (oldest.isEmpty() || time(at).isBefore(time(oldest)))) oldest = at;
        }
        // La date, pas « il y a… » : un widget ne se redessine pas chaque minute.
        r.setTextViewText(R.id.updated, oldest.isEmpty() ? "Touche pour mesurer" : "Mesuré " + when(time(oldest)));
        r.setOnClickPendingIntent(android.R.id.background, open(c, id, v, MainActivity.TYRES));
        return r;
    }

    private static PendingIntent open(Context c, int id, JSONObject v, int tab) {
        Intent i = new Intent(c, MainActivity.class).putExtra("tab", tab).putExtra("vehicle", v == null ? "" : v.optString("device_id"))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return PendingIntent.getActivity(c, id * 10 + tab, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static PendingIntent refresh(Context c) {
        return PendingIntent.getBroadcast(c, 1, new Intent(c, Vehicle.class).setAction(REFRESH), PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static Instant time(String iso) {
        try { return java.time.OffsetDateTime.parse(iso).toInstant(); } catch (Exception e) { return Instant.EPOCH; }
    }

    private static String when(Instant t) {
        ZonedDateTime at = t.atZone(ZoneId.systemDefault());
        boolean today = at.toLocalDate().equals(LocalDate.now());
        return at.format(DateTimeFormatter.ofPattern(today ? "'à' HH:mm" : "'le' d MMM", Format.FR));
    }

    private static String updated(JSONObject data) {
        long at = data == null ? 0 : data.optLong("at");
        return at == 0 ? "" : when(Instant.ofEpochMilli(at)).replaceFirst("^(à|le) ", "");
    }
}
