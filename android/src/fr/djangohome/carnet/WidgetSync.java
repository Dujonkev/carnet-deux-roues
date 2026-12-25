package fr.djangohome.carnet;

import android.app.job.JobParameters;
import android.app.job.JobService;

/** Relit les carnets pour les widgets, sans ouvrir l'appli. */
public class WidgetSync extends JobService {

    @Override
    public boolean onStartJob(JobParameters params) {
        if (!Widgets.present(this) || !Api.configured(this)) return false;
        new Thread(() -> {
            // Hors ligne, les dernières données restent, avec leur heure.
            try { Api.refresh(this); } catch (Exception ignored) { }
            Widgets.update(this);
            jobFinished(params, false);
        }, "widget-sync").start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) { return false; }
}
