"""Department room inventory, kept separate from registration and seat budgets."""

import io
import json
import re
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ValidationError

DATA = Path(__file__).with_name("room_templates")
BUILDINGS = {
    "BECHTEL ENGINEERING BUILDING": "BECHTA",
    "BECHT": "BECHTA",
    "CCC SCIENCE RESEARCH BLG.(SRB)": "SRB",
    "DAR ALHANDASAH SHAIR&P ARCH B.": "ARCH",
    "MUNIB &ANGELA MASRI COMPLEX": "MAMC",
    "RAY IRANI OXY ENG'G COMPLEX": "IOEC",
    "RAYMOND GHOSN BUILDING": "RGB",
}


def identity(name):
    name = " ".join(str(name).upper().split())
    for building, code in BUILDINGS.items():
        if name.startswith(building + " "):
            name = code + name[len(building):]
            break
    # RESIS labels Masri's room 207 as M207.
    name = re.sub(r"^MAMC M(?=\d)", "MAMC ", name)
    return re.sub(r"[\s-]", "", name)


def inventory():
    return json.loads((DATA / "eece-rooms.json").read_text(encoding="utf-8"))["rooms"]


def match_rows(rows, term):
    """Use the exact room labels in this semester's RESIS meetings."""
    from .models import Meeting

    names = set(term.sections.exclude(room="").values_list("room", flat=True))
    names.update(Meeting.objects.filter(section__term=term).exclude(room="").values_list(
        "room", flat=True
    ))
    labels = {}
    for name in sorted(names):
        labels.setdefault(identity(name), []).append(name)
    result = []
    for row in rows:
        for name in labels.get(identity(row["room"]), [row["room"]]):
            result.append({**row, "room": name})
    return result


def template_rows(term):
    """Saved edits win over defaults; never replace a department correction."""
    saved = list(term.setup_rooms.values("room", "capacity", "status"))
    known = {identity(row["room"]) for row in saved}
    defaults = [row for row in inventory() if identity(row["room"]) not in known]
    return saved + match_rows(defaults, term)


def import_rows(raw, term):
    """Read the department's Building/Room/Room type/Capacity/Notes workbook."""
    from openpyxl import load_workbook

    try:
        with ZipFile(io.BytesIO(raw)) as archive:
            if sum(info.file_size for info in archive.infolist()) > 10 * 1024 * 1024:
                raise ValidationError("The room workbook is too large when expanded.")
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False)
        try:
            if len(book.worksheets) != 1:
                raise ValidationError("Use one worksheet for the room list.")
            sheet = book.worksheets[0]
            if sheet.max_row > 10002 or sheet.max_column > 10:
                raise ValidationError("The room workbook has too many rows or columns.")
            values = iter(sheet.values)
            headers = None
            for _ in range(5):
                candidate = next(values, ())
                normalized = [str(v or "").strip().lower() for v in candidate]
                if normalized[:4] == ["building", "room", "room type", "capacity"]:
                    headers = normalized
                    break
            if headers is None:
                raise ValidationError("Keep the Building, Room, Room type and Capacity columns.")
            rows = []
            seen = set()
            for line, cells in enumerate(values, 1):
                if not any(v is not None for v in cells):
                    continue
                if any(isinstance(v, str) and v.startswith("=") for v in cells):
                    raise ValidationError("Use room values, not spreadsheet formulas.")
                data = dict(zip(headers, cells, strict=True))
                building = str(data.get("building") or "").strip()
                number = str(data.get("room") or "").strip()
                if not building or not number:
                    raise ValidationError(f"Room row {line}: building and room are required.")
                name = f"{building} {number}"
                key = identity(name)
                if key in seen:
                    raise ValidationError(f"Duplicate room: {name}.")
                seen.add(key)
                capacity = str(data.get("capacity", "")).strip()
                notes = str(data.get("notes") or "").strip()
                uncertain = capacity.endswith("?") or bool(notes)
                if capacity.endswith("?"):
                    notes = notes or f"Capacity marked {capacity} in the room list."
                    capacity = capacity[:-1]
                if not capacity.isdecimal() or not 0 <= int(capacity) <= 32000:
                    raise ValidationError(f"{name}: enter a whole-number capacity.")
                status = str(data.get("status") or "").strip().lower()
                if status and status not in {"confirmed", "uncertain"}:
                    raise ValidationError(f"{name}: status must be confirmed or uncertain.")
                rows.append({"room": name, "capacity": capacity,
                             "status": status or ("uncertain" if uncertain else "confirmed"),
                             "notes": notes})
        finally:
            book.close()
    except (BadZipFile, OSError, ValueError, KeyError) as exc:
        raise ValidationError("Use the department room Excel template.") from exc
    return match_rows(rows, term)
