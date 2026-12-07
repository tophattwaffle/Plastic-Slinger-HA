"""Fixtures and a mocked Plastic Slinger service."""

import sys

import pytest

if sys.platform == "win32":
    import asyncio

    import pytest_socket
    from homeassistant import runner

    pytest_socket.disable_socket = lambda *args, **kwargs: None
    if hasattr(runner, "HassEventLoopPolicy"):
        runner.HassEventLoopPolicy._loop_factory = asyncio.SelectorEventLoop
    elif hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

URL = "http://plasticslinger.example.lan:6060"
API_KEY = "ps_testkey"

DEFAULT_STATUS_COLORS = {
    "printing": "#8b4ce8",
    "complete": "#1ca87a",
    "paused": "#f37920",
    "busy": "#f37920",
    "failed": "#e3342a",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load integrations from custom_components."""
    yield


def printer_tile(
    printer_id: int,
    name: str,
    status: str = "printing",
    progress: int = 50,
    remaining_seconds: int | None = 1800,
    can_dismiss: bool = False,
    is_powered_off: bool = False,
) -> dict:
    labels = {
        "printing": "PRINTING",
        "complete": "COMPLETE",
        "paused": "PAUSED",
        "busy": "BUSY",
        "failed": "FAILED",
    }
    return {
        "id": printer_id,
        "name": name,
        "machine_type": "CoreXY",
        "status": status,
        "status_label": labels.get(status, status.upper()),
        "progress_percent": progress,
        "remaining_seconds": remaining_seconds,
        "sub_text": "30m left" if status == "printing" else "Done 5m ago",
        "file_name": "Part.gcode",
        "is_powered_off": is_powered_off,
        "can_dismiss": can_dismiss,
        "ended_at_ts": 1762389280 if status in ("complete", "failed") else None,
        "camera_rotation": 0,
        "camera_flip_h": False,
        "camera_flip_v": False,
    }


def glance_payload(
    printers: list[dict],
    sort_mode: str = "Default",
    status_colors: dict | None = None,
) -> dict:
    return {
        "generated_at": 1762390000,
        "sort_mode": sort_mode,
        "status_colors": status_colors or DEFAULT_STATUS_COLORS,
        "active_count": len(printers),
        "printing_count": sum(1 for p in printers if p.get("status") == "printing"),
        "paused_count": sum(1 for p in printers if p.get("status") == "paused"),
        "busy_count": sum(1 for p in printers if p.get("status") == "busy"),
        "complete_count": sum(1 for p in printers if p.get("status") == "complete"),
        "failed_count": sum(1 for p in printers if p.get("status") == "failed"),
        "printers": printers,
    }


def notifications_payload(
    notifications: list[dict] | None = None,
    status_colors: dict | None = None,
) -> dict:
    items = notifications or []
    active = [n for n in items if not n.get("is_dismissed")]
    return {
        "active_count": len(active),
        "unread_count": len(active),
        "critical_count": sum(1 for n in active if str(n.get("severity", "")).lower() == "critical"),
        "warning_count": sum(1 for n in active if str(n.get("severity", "")).lower() == "warning"),
        "colors": status_colors or DEFAULT_STATUS_COLORS,
        "notifications": items,
    }


def notification_item(
    notification_id: int,
    title: str,
    message: str = "Alert details",
    severity: str = "warning",
    event_type: str = "PrintPaused",
    category: str = "Printers & prints",
    printer_id: int | None = 3,
    printer_name: str | None = "PrinterA",
    has_image: bool = True,
    occurrence_count: int = 1,
) -> dict:
    return {
        "id": notification_id,
        "event_type": event_type,
        "category": category,
        "severity": severity,
        "title": title,
        "message": message,
        "printer_id": printer_id,
        "printer_name": printer_name,
        "machine_type": "CoreXY",
        "printer_group": "Rack A",
        "file_name": "Part.gcode",
        "action_url": f"printers/{printer_id}" if printer_id else None,
        "has_image": has_image,
        "image_url": f"/api/v1/notifications/{notification_id}/image" if has_image else None,
        "is_dismissed": False,
        "auto_resolved": False,
        "occurrence_count": occurrence_count,
        "created_at_utc": "2026-11-11T21:15:00Z",
        "created_at_ts": 1762389280,
        "updated_at_utc": "2026-11-11T21:15:00Z",
        "updated_at_ts": 1762389280,
        "dismissed_at_utc": None,
    }


def to_make_row(
    key: str = "row-1",
    title: str = "Wave Stand | Extra Keywords",
    short_title: str = "Wave Stand",
    shop_id: str = "1001",
    shop_name: str = "Main Shop",
    listing_id: str = "5001",
    effective_left: int = 2,
    printing_units: int = 1,
    still_needed_units: int = 1,
    ship_by_ts: int | None = 1762400000,
    active_prints: list[dict] | None = None,
) -> dict:
    prints = active_prints if active_prints is not None else []
    has_active = len(prints) > 0
    return {
        "key": key,
        "shop_id": shop_id,
        "shop_name": shop_name,
        "listing_id": listing_id,
        "title": title,
        "short_title": short_title,
        "sku": "SKU-1",
        "image_url": "https://example.invalid/item.jpg",
        "quantity": effective_left,
        "made": 0,
        "left": effective_left,
        "pending_made_adds": 0,
        "effective_left": effective_left,
        "printing_units": printing_units,
        "still_needed_units": still_needed_units,
        "has_active_prints": has_active,
        "is_fully_printing": effective_left > 0 and still_needed_units == 0 and has_active,
        "ship_by_ts": ship_by_ts,
        "variations_text": "Color: Copper",
        "variations": [
            {
                "property": "Color",
                "value": "Copper",
                "css_class": "colored metal",
                "css_style": "--shine: 0.6;",
                "inner_html": "",
                "is_random": False,
                "colors": [{"hex": ["#B87333"], "metallic": True}],
            }
        ],
        "personalizations": [],
        "resolved_colors": [{"hex": ["#B87333"], "metallic": True}],
        "is_mapped": True,
        "has_custom_per_order_part": False,
        "needs_temp_file": False,
        "active_prints": prints,
        "file_sets": [],
        "parts": [],
        "items": [
            {
                "receipt_id": "9001",
                "transaction_id": "9101",
                "buyer_name": "Buyer One",
                "quantity": effective_left,
                "made_quantity": 0,
                "pending_made_add": 0,
                "effective_left": effective_left,
                "has_temporary_mapping": False,
                "ship_by_ts": ship_by_ts,
            }
        ],
    }


def to_make_payload(
    rows: list[dict] | None = None,
    status_colors: dict | None = None,
    connection: str = "Connected",
) -> dict:
    items = rows or []
    total_units = sum(int(r.get("effective_left", 0) or 0) for r in items)
    printing_units = sum(int(r.get("printing_units", 0) or 0) for r in items)
    still_needed_units = sum(int(r.get("still_needed_units", 0) or 0) for r in items)
    shops_map: dict[str, dict] = {}
    for r in items:
        sid = str(r.get("shop_id") or "")
        entry = shops_map.setdefault(
            sid,
            {"shop_id": sid, "shop_name": r.get("shop_name") or "", "row_count": 0, "units_left": 0},
        )
        entry["row_count"] += 1
        entry["units_left"] += int(r.get("effective_left", 0) or 0)
    return {
        "generated_at": 1762390000,
        "connection": connection,
        "updated_at_ts": 1762389980,
        "error": None,
        "theme": {"status_colors": status_colors or DEFAULT_STATUS_COLORS},
        "total_rows": len(items),
        "total_effective_left": total_units,
        "total_units_left": total_units,
        "printing_units": printing_units,
        "still_needed_units": still_needed_units,
        "printing_rows": sum(1 for r in items if r.get("has_active_prints")),
        "needs_print_rows": sum(1 for r in items if int(r.get("still_needed_units", 0) or 0) > 0),
        "shops": sorted(shops_map.values(), key=lambda s: str(s.get("shop_name", "")).lower()),
        "rows": items,
    }


def mock_service(
    aioclient_mock,
    printers: list[dict],
    status: int = 200,
    status_colors: dict | None = None,
    notifications: list[dict] | None = None,
    to_make_rows: list[dict] | None = None,
    to_make_status: int | None = None,
) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(
        f"{URL}/api/v1/glance",
        status=status,
        json=glance_payload(printers, status_colors=status_colors),
    )
    aioclient_mock.get(
        f"{URL}/api/v1/notifications?include_dismissed=false&limit=50",
        status=status if status == 401 else 200,
        json=notifications_payload(notifications, status_colors=status_colors),
    )
    eff_to_make_status = to_make_status if to_make_status is not None else (status if status == 401 else 200)
    aioclient_mock.get(
        f"{URL}/api/v1/to-make?compact=true",
        status=eff_to_make_status,
        json=to_make_payload(to_make_rows, status_colors=status_colors),
    )
