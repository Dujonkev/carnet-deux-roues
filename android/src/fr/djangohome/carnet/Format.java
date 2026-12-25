package fr.djangohome.carnet;

import org.json.JSONObject;

import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Currency;
import java.util.Locale;

/** Nombres, dates et phrases, communs à l'appli et aux widgets. */
final class Format {

    static final Locale FR = Locale.FRANCE;

    private Format() { }

    static double number(JSONObject o, String key) { return o == null || o.isNull(key) ? Double.NaN : o.optDouble(key, Double.NaN); }

    static String text(JSONObject o, String key) { return o == null || o.isNull(key) ? "" : o.optString(key); }

    static String km(double v) {
        return Double.isNaN(v) ? "—" : String.format(FR, v != Math.rint(v) && Math.abs(v) < 100 ? "%,.1f km" : "%,.0f km", v);
    }

    static String bar(double v) { return Double.isNaN(v) ? "—" : String.format(FR, "%.2f", v); }

    static String money(double v, String currency) {
        if (Double.isNaN(v)) return "—";
        String sign = currency;
        try { sign = Currency.getInstance(currency).getSymbol(FR); } catch (Exception ignored) { }
        return String.format(FR, v == Math.rint(v) ? "%,.0f %s" : "%,.2f %s", v, sign);
    }

    static String ago(String iso) {
        try { return ago(OffsetDateTime.parse(iso).toInstant()); } catch (Exception e) { return ""; }
    }

    static String ago(Instant t) {
        long m = Math.max(0, Duration.between(t, Instant.now()).toMinutes());
        if (m < 1) return "à l'instant";
        if (m < 60) return "il y a " + m + " min";
        return m < 1440 ? "il y a " + m / 60 + " h" : "il y a " + m / 1440 + " j";
    }

    static String day(String iso) {
        try { return LocalDate.parse(iso).format(DateTimeFormatter.ofPattern("d MMM yyyy", FR)); } catch (Exception e) { return iso; }
    }

    /** « reste 250 km · reste 12 j », ou « dépassé de… ». */
    static String remaining(JSONObject due) {
        StringBuilder out = new StringBuilder();
        add(out, number(due, "remaining_km"), " km");
        add(out, number(due, "remaining_days"), " j");
        return out.toString();
    }

    private static void add(StringBuilder out, double left, String unit) {
        if (Double.isNaN(left)) return;
        if (out.length() > 0) out.append(" · ");
        out.append(left < 0 ? "dépassé de " : "reste ").append(String.format(FR, "%,.0f", Math.abs(left))).append(unit);
    }

    static String tyre(String status, JSONObject tyre) {
        switch (status) {
            case "ok": return "Bon";
            case "low": return "Trop bas";
            case "high": return "Trop haut";
            case "leak": return "Fuite lente ? −" + bar(number(tyre, "loss_per_week")) + " bar par semaine";
            default: return Double.isNaN(number(tyre, "pressure")) ? "Pas encore mesuré" : "";
        }
    }

    static boolean bad(String status) { return "low".equals(status) || "high".equals(status) || "leak".equals(status); }

    static String place(String state) {
        return state.isEmpty() ? "Position inconnue" : "home".equals(state) ? "Maison" : "not_home".equals(state) ? "Absent" : state;
    }
}
