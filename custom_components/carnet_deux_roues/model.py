"""Kilomètres, échéances et dépenses. Ce module ne dépend pas de Home Assistant."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Any
from uuid import uuid4

HISTORY_DAYS = 400
LOG_SIZE = 200
# Au-delà, entre deux relevés, c'est une erreur du capteur et pas un trajet.
MAX_JUMP = 300.0
AVERAGE_DAYS = 30
# En dessous, un coût au kilomètre n'a pas de sens.
MIN_COST_KM = 100

# Pneus, en bars. Écarts tolérés autour de la pression visée : un pneu qui roule chauffe et monte.
TYRE_LOW = 0.85
TYRE_HIGH = 1.25
TYRE_HISTORY_DAYS = 21
# Une hausse plus forte entre deux jours, à température égale, est un regonflage.
TYRE_REFILL = 0.15
# Perte par semaine qui fait penser à une fuite lente.
TYRE_LEAK = 0.1
ATMOSPHERE = 1.013


class Status(StrEnum):
    """État d'une échéance."""

    OK = "ok"
    SOON = "soon"
    OVERDUE = "overdue"


def add_months(day: date, months: int) -> date:
    """Même jour, des mois plus tard (31 janvier + 1 mois = 28 ou 29 février)."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


@dataclass
class Reminder:
    """Une échéance, au kilomètre, à la date, ou les deux."""

    every_km: float = 0
    every_months: int = 0
    last_km: float = 0
    last_date: date = field(default_factory=date.today)
    warn_km: float = 300
    warn_days: int = 30

    @property
    def due_km(self) -> float | None:
        """Kilométrage de l'échéance."""
        return self.last_km + self.every_km if self.every_km else None

    @property
    def due_date(self) -> date | None:
        """Date de l'échéance."""
        return add_months(self.last_date, self.every_months) if self.every_months else None

    def remaining_km(self, odometer: float) -> float | None:
        """Kilomètres restants, négatif si dépassé."""
        return None if self.due_km is None else round(self.due_km - odometer, 1)

    def remaining_days(self, today: date) -> int | None:
        """Jours restants, négatif si dépassé."""
        return None if self.due_date is None else (self.due_date - today).days

    def expected(self, odometer: float, today: date, per_day: float | None) -> date | None:
        """Date probable : la première des deux limites, au rythme actuel."""
        dates = [self.due_date] if self.due_date else []
        left = self.remaining_km(odometer)
        if left is not None and left <= 0:
            dates.append(today)
        elif left is not None and per_day:
            days = left / per_day
            if days < 3650:
                dates.append(today + timedelta(days=round(days)))
        return min(dates, default=None)

    def status(self, odometer: float, today: date) -> Status:
        """À jour, bientôt ou dépassé."""
        km, days = self.remaining_km(odometer), self.remaining_days(today)
        if (km is not None and km <= 0) or (days is not None and days < 0):
            return Status.OVERDUE
        if (km is not None and km <= self.warn_km) or (days is not None and days <= self.warn_days):
            return Status.SOON
        return Status.OK

    def wear(self, odometer: float, today: date) -> int:
        """Part déjà consommée, en pourcentage."""
        shares = [0.0]
        if self.every_km:
            shares.append((odometer - self.last_km) / self.every_km)
        if self.due_date:
            total = (self.due_date - self.last_date).days
            shares.append((today - self.last_date).days / total)
        return max(0, min(100, round(max(shares) * 100)))


class TyreStatus(StrEnum):
    """État d'un pneu."""

    OK = "ok"
    LOW = "low"
    HIGH = "high"
    LEAK = "leak"


def at_20_degrees(pressure: float, temperature: float | None) -> float:
    """Pression qu'aurait le pneu à 20 °C : sans ça, un matin froid ressemble à une fuite."""
    if temperature is None:
        return pressure
    return (pressure + ATMOSPHERE) * 293.15 / (temperature + 273.15) - ATMOSPHERE


@dataclass
class Tyre:
    """Dernière pression connue d'une roue, et son évolution."""

    pressure: float | None = None
    temperature: float | None = None
    battery: float | None = None
    measured: str | None = None
    # Dernière mesure de chaque jour, ramenée à 20 °C.
    days: dict[str, float] = field(default_factory=dict)

    def read(
        self,
        pressure: float,
        when: datetime,
        temperature: float | None = None,
        battery: float | None = None,
    ) -> bool:
        """Garde une mesure. Faux si c'est la même qu'avant (redémarrage) ou une plus ancienne."""
        pressure = round(pressure, 2)
        if self.measured and (
            (pressure, temperature) == (self.pressure, self.temperature)
            or when <= datetime.fromisoformat(self.measured)
        ):
            return False
        self.pressure, self.temperature, self.measured = pressure, temperature, when.isoformat()
        if battery is not None:
            self.battery = battery
        day, level = when.date(), round(at_20_degrees(pressure, temperature), 3)
        if self.days:
            last = max(self.days)
            change, gap = level - self.days[last], (day - date.fromisoformat(last)).days
            # Regonflé, ou dégonflé exprès d'un jour à l'autre : la courbe repart de là.
            if change > TYRE_REFILL or (change < -TYRE_REFILL and gap <= 2):
                self.days = {}
        self.days[day.isoformat()] = level
        limit = (day - timedelta(days=TYRE_HISTORY_DAYS)).isoformat()
        self.days = {key: value for key, value in self.days.items() if key >= limit}
        return True

    @property
    def loss_per_week(self) -> float | None:
        """Bars perdus par semaine, à température égale. Il faut trois mesures sur cinq jours."""
        points = [(date.fromisoformat(day).toordinal(), bar) for day, bar in self.days.items()]
        if len(points) < 3 or max(points)[0] - min(points)[0] < 5:
            return None
        middle = sum(x for x, _ in points) / len(points)
        mean = sum(y for _, y in points) / len(points)
        slope = sum((x - middle) * (y - mean) for x, y in points) / sum(
            (x - middle) ** 2 for x, _ in points
        )
        return max(0.0, round(-slope * 7, 2))

    def status(self, target: float | None) -> TyreStatus | None:
        """Bon, trop bas, trop haut ou fuite lente. Sans pression visée, seule la fuite se voit."""
        if self.pressure is None:
            return None
        if target and self.pressure < target * TYRE_LOW:
            return TyreStatus.LOW
        if target and self.pressure > target * TYRE_HIGH:
            return TyreStatus.HIGH
        if (self.loss_per_week or 0) >= TYRE_LEAK:
            return TyreStatus.LEAK
        return TyreStatus.OK if target else None


@dataclass
class Logbook:
    """Compteur, kilomètres par jour et journal des dépenses."""

    odometer: float = 0
    source_value: float | None = None
    days: dict[str, float] = field(default_factory=dict)
    log: list[dict[str, Any]] = field(default_factory=list)

    def read_source(self, value: float, today: date) -> bool:
        """Ajoute la distance parcourue depuis le dernier relevé. Vrai si le compteur avance."""
        last, self.source_value = self.source_value, value
        if last is None:
            return False
        # Un compteur journalier repart de zéro : la nouvelle valeur est déjà la distance.
        delta = value - last if value >= last else value
        if not 0 < delta <= MAX_JUMP:
            return False
        self.ride(delta, today)
        return True

    def ride(self, distance: float, today: date) -> None:
        """Compte des kilomètres roulés aujourd'hui."""
        self.odometer = round(self.odometer + distance, 3)
        key = today.isoformat()
        self.days[key] = round(self.days.get(key, 0) + distance, 3)
        limit = (today - timedelta(days=HISTORY_DAYS)).isoformat()
        self.days = {day: km for day, km in self.days.items() if day >= limit}

    def set_odometer(self, value: float, today: date) -> None:
        """Relevé du vrai compteur : l'écart compte dans la journée s'il est plausible."""
        delta = value - self.odometer
        if self.odometer and 0 < delta <= MAX_JUMP:
            self.ride(delta, today)
        self.odometer = value

    def month_km(self, today: date) -> float:
        """Kilomètres du mois en cours."""
        month = today.isoformat()[:7]
        return round(sum(km for day, km in self.days.items() if day.startswith(month)), 1)

    def per_day(self, today: date) -> float | None:
        """Moyenne sur 30 jours, ou depuis le premier trajet. Il faut une semaine de recul."""
        if not self.days:
            return None
        span = min(AVERAGE_DAYS, (today - date.fromisoformat(min(self.days))).days + 1)
        if span < 7:
            return None
        start = (today - timedelta(days=span - 1)).isoformat()
        return round(sum(km for day, km in self.days.items() if day >= start) / span, 1)

    def note(self, day: date, kind: str, text: str, cost: float) -> None:
        """Ajoute une ligne au journal, la plus récente en premier."""
        self.log.append(
            {
                "id": uuid4().hex[:8],
                "date": day.isoformat(),
                "km": round(self.odometer),
                "kind": kind,
                "text": text,
                "cost": cost,
            }
        )
        self.log.sort(key=lambda line: line["date"], reverse=True)
        del self.log[LOG_SIZE:]

    def remove_note(self, note_id: str) -> bool:
        """Retire une ligne du journal. Faux si elle n'existe pas."""
        kept = [line for line in self.log if line["id"] != note_id]
        found = len(kept) < len(self.log)
        self.log = kept
        return found

    def year_km(self, today: date) -> float:
        """Kilomètres de l'année en cours."""
        year = str(today.year)
        return round(sum(km for day, km in self.days.items() if day.startswith(year)), 1)

    def months(self, today: date) -> dict[str, float]:
        """Kilomètres des douze derniers mois, du plus ancien au plus récent."""
        first = today.replace(day=1)
        totals = {add_months(first, back - 11).isoformat()[:7]: 0.0 for back in range(12)}
        for day, km in self.days.items():
            if day[:7] in totals:
                totals[day[:7]] += km
        return {month: round(km, 1) for month, km in totals.items()}

    def cost_per_km(self, today: date) -> float | None:
        """Dépenses de l'année divisées par ses kilomètres."""
        distance = self.year_km(today)
        return round(self.year_cost(today) / distance, 3) if distance >= MIN_COST_KM else None

    def year_cost(self, today: date) -> float:
        """Dépenses de l'année en cours."""
        year = str(today.year)
        return round(sum(line["cost"] for line in self.log if line["date"].startswith(year)), 2)

    def dump(self) -> dict[str, Any]:
        """Données à enregistrer."""
        return {
            "odometer": self.odometer,
            "source_value": self.source_value,
            "days": self.days,
            "log": self.log,
        }
