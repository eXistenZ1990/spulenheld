"""Print time and service reminders shared by the overview and printer log."""

from collections import Counter
from datetime import date

from sqlalchemy import Row, select

from . import models as m


def ordered_services():
    row = m.PrinterService
    return select(row).order_by(
        row.performed.desc(), row.hours.desc().nulls_last(), row.id.desc()
    )


def maintenance(db, pid_filter=None):
    now = m.utcnow()
    devices = select(m.Printer).order_by(m.Printer.id)
    jobs = select(m.Job.printer_id, m.Job.started, m.Job.ended)
    services = ordered_services().with_only_columns(
        m.PrinterService.printer_id,
        m.PrinterService.performed,
        m.PrinterService.hours,
        m.PrinterService.confirmed_at,
    )
    if pid_filter is not None:
        devices = devices.where(m.Printer.id == pid_filter)
        jobs = jobs.where(m.Job.printer_id == pid_filter)
        services = services.where(m.PrinterService.printer_id == pid_filter)
    printers = {p.id: p for p in db.scalars(devices)}
    latest: dict[int, Row] = {}
    for entry in db.execute(services):
        latest.setdefault(entry.printer_id, entry)
    first = {p.id: p.registered_at for p in printers.values()}
    lifetime: Counter[int] = Counter()
    after_service: Counter[int] = Counter()
    for pid, start, end in db.execute(jobs):
        p = printers[pid]
        first[pid] = min(first[pid], start)
        if not end:
            continue
        end = min(now, end)
        # A reading already includes all printing up to the moment it was entered.
        lifetime[pid] += max(0, (end - max(start, p.meter_at or start)).total_seconds())
        service = latest.get(pid)
        if service and service.confirmed_at:
            after_service[pid] += max(
                0, (end - max(start, service.confirmed_at)).total_seconds()
            )
    result = []
    for p in printers.values():
        total = (p.meter_hours or 0) + lifetime[p.id] / 3600
        service = latest.get(p.id)
        hours = int(total)
        days = (now - first[p.id]).days
        if service:
            days = max(0, (date.today() - service.performed).days)
            if service.confirmed_at:
                hours = int(after_service[p.id] / 3600)
            else:
                hours = max(0, int(round(total - service.hours, 8)))
        elif p.purchased:
            days = max(0, (date.today() - p.purchased).days)
        result.append(
            {
                "id": p.id,
                "name": p.name,
                "days": days,
                "hours": hours,
                "total_hours": round(total, 2),
                "day_limit": p.service_days,
                "hour_limit": p.service_hours,
                "serviced": service is not None,
                "due": days >= p.service_days or hours >= p.service_hours,
            }
        )
    return result
