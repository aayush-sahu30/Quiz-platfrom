"""CSV export of final results: the backup if anything goes wrong on the day."""
import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from .. import db
from ..auth.admin import require_admin
from ..rooms.manager import manager

router = APIRouter()


def _safe(text: str) -> str:
    """Stops spreadsheet formula injection from student-typed names."""
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


@router.get("/api/admin/export/{code}.csv", dependencies=[Depends(require_admin)])
async def export_csv(code: str):
    room = manager.get_by_code(code)
    if not room:
        raise HTTPException(404, "Room not found")
    rows = await db.pool.fetch(
        """SELECT roll_no, name, score, total_time_ms FROM participant
           WHERE room_id = $1 ORDER BY score DESC, total_time_ms ASC, id ASC""",
        room.id,
    )
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["rank", "roll_no", "name", "score", "total_time_ms"])
    for i, r in enumerate(rows, 1):
        writer.writerow([i, _safe(r["roll_no"]), _safe(r["name"]), r["score"], r["total_time_ms"]])
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="results-{room.code}.csv"'})
