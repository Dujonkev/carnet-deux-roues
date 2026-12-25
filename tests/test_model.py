"""Compteur, échéances et dépenses."""

from datetime import UTC, date, datetime, timedelta

from custom_components.carnet_deux_roues.model import Logbook, Reminder, Status, Tyre, add_months

DAY = date(2026, 12, 25)


def test_add_months_end_of_month():
    """Le 31 n'existe pas partout."""
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2026, 12, 25), 12) == date(2027, 12, 25)


def test_total_and_daily_counters():
    """Un compteur journalier qui repart à zéro ne perd rien."""
    book = Logbook(odometer=1000)
    assert not book.read_source(12, DAY)
    assert book.read_source(20, DAY)
    assert book.odometer == 1008
    book.read_source(0, DAY)
    book.read_source(5, DAY + timedelta(days=1))
    assert book.odometer == 1013
    assert book.days == {"2026-12-25": 8, "2026-12-26": 5}


def test_absurd_jump_is_ignored():
    """Un traceur qui bondit de 5 000 km n'use pas les pneus."""
    book = Logbook(odometer=1000)
    book.read_source(10, DAY)
    book.read_source(5010, DAY)
    assert book.odometer == 1000
    book.read_source(5012, DAY)
    assert book.odometer == 1002


def test_reading_the_real_odometer():
    """Un relevé plus grand compte comme roulé, une correction vers le bas non."""
    book = Logbook(odometer=1000)
    book.set_odometer(1040, DAY)
    assert (book.odometer, book.month_km(DAY)) == (1040, 40)
    book.set_odometer(900, DAY)
    assert (book.odometer, book.month_km(DAY)) == (900, 40)


def test_reminder_first_limit_counts():
    """12 mois ou 5 000 km, au premier des deux."""
    item = Reminder(every_km=5000, every_months=12, last_km=1000, last_date=DAY)
    assert item.status(2000, DAY) is Status.OK
    assert item.status(5800, DAY) is Status.SOON
    assert item.status(6000, DAY) is Status.OVERDUE
    assert item.status(2000, DAY + timedelta(days=340)) is Status.SOON
    assert item.status(2000, DAY + timedelta(days=366)) is Status.OVERDUE
    assert item.wear(3500, DAY) == 50


def test_expected_date():
    """À 40 km par jour, 2 000 km font 50 jours."""
    item = Reminder(every_km=2000, every_months=12, last_km=0, last_date=DAY)
    assert item.expected(0, DAY, 40) == DAY + timedelta(days=50)
    assert item.expected(0, DAY, None) == date(2027, 12, 25)
    assert item.expected(2500, DAY, 40) == DAY


def test_average_needs_a_week():
    """Pas de moyenne sur deux jours."""
    book = Logbook()
    book.ride(70, DAY)
    assert book.per_day(DAY) is None
    assert book.per_day(DAY + timedelta(days=6)) == 10


def test_year_cost():
    """Seule l'année en cours compte."""
    book = Logbook(odometer=10)
    book.note(date(2025, 12, 31), "repair", "Pneu", 60)
    book.note(DAY, "repair", "Freins", 25.5)
    book.note(date(2026, 1, 2), "energy", "Recharge", 2)
    assert book.year_cost(DAY) == 27.5
    assert [line["text"] for line in book.log] == ["Freins", "Recharge", "Pneu"]


def _fill(tyre, values, start=1, step=2):
    for index, (pressure, temperature) in enumerate(values):
        when = datetime(2026, 12, start + index * step, 8, tzinfo=UTC)
        assert tyre.read(pressure, when, temperature)


def test_tyre_status() -> None:
    """Trop bas, bon, trop haut, et rien sans pression visée."""
    tyre = Tyre()
    assert tyre.status(2.5) is None
    for day, (pressure, status) in enumerate(((2.5, "ok"), (2.1, "low"), (3.2, "high")), 1):
        tyre.read(pressure, datetime(2026, 12, day, 8, tzinfo=UTC), 20)
        assert tyre.status(2.5) == status
        assert tyre.status(None) is None


def test_slow_leak_ignores_the_cold() -> None:
    """Une nuit froide fait baisser la pression sans fuite ; une vraie perte se voit."""
    cold = Tyre()
    _fill(cold, [(2.5, 20), (2.38, 10), (2.26, 0), (2.5, 20)])
    assert cold.loss_per_week < 0.05
    assert cold.status(2.5) == "ok"
    leak = Tyre()
    _fill(leak, [(2.5, 20), (2.45, 20), (2.4, 20), (2.35, 20)])
    assert 0.17 <= leak.loss_per_week <= 0.18
    assert leak.status(2.5) == "leak"
    # Regonflé : on repart de zéro.
    leak.read(2.6, datetime(2026, 12, 9, 8, tzinfo=UTC), 20)
    assert leak.loss_per_week is None
    # Un peu d'air retiré exprès n'est pas une fuite.
    leak.read(2.4, datetime(2026, 12, 10, 8, tzinfo=UTC), 20)
    assert len(leak.days) == 1


def test_tyre_keeps_the_date_of_an_old_reading() -> None:
    """La même mesure relue après un redémarrage garde sa date."""
    tyre = Tyre()
    first = datetime(2026, 12, 1, 8, tzinfo=UTC)
    assert tyre.read(2.5, first, 20, 90)
    assert not tyre.read(2.5, first + timedelta(days=3), 20, 90)
    assert not tyre.read(2.4, first - timedelta(days=1), 20)
    assert tyre.measured == first.isoformat()


def test_year_months_and_cost() -> None:
    """Totaux de l'année, douze mois, coût au kilomètre, ligne retirée."""
    book = Logbook()
    book.ride(200, date(2025, 12, 31))
    book.ride(80, date(2026, 1, 5))
    today = date(2026, 12, 25)
    book.note(today, "energy", "Recharge", 10)
    assert book.cost_per_km(today) is None
    book.ride(120, today)
    assert book.year_km(today) == 200
    assert book.cost_per_km(today) == 0.05
    months = book.months(today)
    assert list(months)[0] == "2026-01" and list(months)[-1] == "2026-12" and len(months) == 12
    assert months["2026-01"] == 80
    assert not book.remove_note("x")
    assert book.remove_note(book.log[0]["id"])
    assert book.year_cost(today) == 0
