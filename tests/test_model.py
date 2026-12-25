"""Compteur, échéances et dépenses."""

from datetime import date, timedelta

from custom_components.carnet_deux_roues.model import Logbook, Reminder, Status, add_months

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
