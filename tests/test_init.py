"""Config flow, sensor, snapshot proxy view, and printer control actions against a mocked Plastic Slinger service."""

import pytest

from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.plastic_slinger.const import CONF_SCAN_INTERVAL, CONF_VERIFY_SSL, DOMAIN

from .conftest import (
    API_KEY,
    DEFAULT_STATUS_COLORS,
    URL,
    mock_service,
    notification_item,
    printer_tile,
    to_make_row,
)

PRINTERS = [
    printer_tile(3, "PrinterA", status="printing", progress=48, remaining_seconds=1800, can_dismiss=False),
    printer_tile(5, "PrinterB", status="complete", progress=100, remaining_seconds=0, can_dismiss=True, is_powered_off=True),
]

NOTIFICATIONS = [
    notification_item(11, "Spaghetti failure detected on PrinterA", severity="critical", event_type="SpaghettiWarning"),
    notification_item(12, "Print paused on PrinterB", severity="warning", event_type="PrintPaused", printer_id=5, printer_name="PrinterB"),
]


async def _setup(hass: HomeAssistant, aioclient_mock, printers=PRINTERS, notifications=NOTIFICATIONS) -> MockConfigEntry:
    mock_service(aioclient_mock, printers, notifications=notifications)
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=URL, data={CONF_URL: URL, CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow_creates_entry(hass: HomeAssistant, aioclient_mock) -> None:
    mock_service(aioclient_mock, PRINTERS)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: URL + "/", CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_URL] == URL
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == f"Bearer {API_KEY}"


async def test_config_flow_reports_bad_key_and_unreachable(hass: HomeAssistant, aioclient_mock) -> None:
    mock_service(aioclient_mock, PRINTERS, status=401)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: URL, CONF_API_KEY: "ps_bad", CONF_VERIFY_SSL: True}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    mock_service(aioclient_mock, PRINTERS, status=500)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: URL, CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True}
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_sensor_attributes_and_unrecorded_keys(hass: HomeAssistant, aioclient_mock) -> None:
    await _setup(hass, aioclient_mock)

    state = hass.states.get("sensor.plastic_slinger_active_prints")
    assert state is not None
    assert state.state == "2"
    assert state.attributes["printing_count"] == 1
    assert state.attributes["complete_count"] == 1
    assert state.attributes["status_colors"] == DEFAULT_STATUS_COLORS
    assert [p["id"] for p in state.attributes["printers"]] == [3, 5]

    entity = hass.data["entity_components"]["sensor"].get_entity("sensor.plastic_slinger_active_prints")
    assert "printers" in entity._unrecorded_attributes
    assert "status_colors" in entity._unrecorded_attributes


async def test_dismiss_print_removes_printer_immediately(hass: HomeAssistant, aioclient_mock) -> None:
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(f"{URL}/api/v1/glance/5/dismiss", json={"printer_id": 5, "dismissed": True})

    response = await hass.services.async_call(
        DOMAIN, "dismiss_print", {"printer_id": 5}, blocking=True, return_response=True
    )
    assert response == {"printer_id": 5, "dismissed": True}

    state = hass.states.get("sensor.plastic_slinger_active_prints")
    assert state.state == "1"
    assert [p["id"] for p in state.attributes["printers"]] == [3]
    assert state.attributes["complete_count"] == 0


async def test_dismiss_print_reports_unknown_printer(hass: HomeAssistant, aioclient_mock) -> None:
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(f"{URL}/api/v1/glance/999/dismiss", status=404)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "dismiss_print", {"printer_id": 999}, blocking=True)


async def test_printer_control_services_call_api_and_refresh(hass: HomeAssistant, aioclient_mock) -> None:
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(f"{URL}/api/v1/printers/3/pause", json={"printer_id": 3, "action": "pause", "success": True})
    aioclient_mock.post(f"{URL}/api/v1/printers/3/resume", json={"printer_id": 3, "action": "resume", "success": True})
    aioclient_mock.post(f"{URL}/api/v1/printers/3/cancel", json={"printer_id": 3, "action": "cancel", "success": True})
    aioclient_mock.post(f"{URL}/api/v1/printers/3/light", json={"printer_id": 3, "action": "light", "success": True, "chamber_light_on": True})
    aioclient_mock.post(f"{URL}/api/v1/printers/3/auto-unload", json={"printer_id": 3, "action": "auto_unload", "success": True, "auto_unload_mode": "once"})
    aioclient_mock.post(f"{URL}/api/v1/printers/3/skip-parts", json={"printer_id": 3, "action": "skip_parts", "success": True})

    res_pause = await hass.services.async_call(
        DOMAIN, "pause_print", {"printer_id": 3}, blocking=True, return_response=True
    )
    assert res_pause["success"] is True

    res_resume = await hass.services.async_call(
        DOMAIN, "resume_print", {"printer_id": 3}, blocking=True, return_response=True
    )
    assert res_resume["success"] is True

    res_light = await hass.services.async_call(
        DOMAIN, "set_light", {"printer_id": 3, "on": True}, blocking=True, return_response=True
    )
    assert res_light["chamber_light_on"] is True

    res_unload = await hass.services.async_call(
        DOMAIN, "set_auto_unload", {"printer_id": 3, "mode": "once"}, blocking=True, return_response=True
    )
    assert res_unload["auto_unload_mode"] == "once"

    res_skip = await hass.services.async_call(
        DOMAIN, "skip_parts", {"printer_id": 3, "names": ["Part_1"]}, blocking=True, return_response=True
    )
    assert res_skip["success"] is True

    res_cancel = await hass.services.async_call(
        DOMAIN, "cancel_print", {"printer_id": 3}, blocking=True, return_response=True
    )
    assert res_cancel["success"] is True


async def test_snapshot_proxy_view_serves_jpeg(hass: HomeAssistant, aioclient_mock, hass_client) -> None:
    await _setup(hass, aioclient_mock)
    jpeg_bytes = b"\xff\xd8\x42\x99\xff\xd9"
    aioclient_mock.get(f"{URL}/api/v1/printers/3/snapshot", content=jpeg_bytes, headers={"Content-Type": "image/jpeg"})

    client = await hass_client()
    resp = await client.get("/api/plastic_slinger/snapshot/3")
    assert resp.status == 200
    assert resp.headers.get("Content-Type") == "image/jpeg"
    assert await resp.read() == jpeg_bytes


async def test_rejected_key_starts_reauth(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    mock_service(aioclient_mock, PRINTERS, status=401)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    flows = [f for f in hass.config_entries.flow.async_progress() if f["context"]["source"] == config_entries.SOURCE_REAUTH]
    assert len(flows) == 1

    mock_service(aioclient_mock, PRINTERS)
    result = await hass.config_entries.flow.async_configure(flows[0]["flow_id"], {CONF_API_KEY: "ps_new"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == "ps_new"


async def test_options_set_polling_interval_in_place(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_SCAN_INTERVAL: 15})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data is coordinator
    assert coordinator.update_interval.total_seconds() == 15


async def test_brief_outage_keeps_last_data_then_goes_unavailable(hass: HomeAssistant, aioclient_mock, freezer) -> None:
    entry = await _setup(hass, aioclient_mock)
    mock_service(aioclient_mock, PRINTERS, status=503)

    freezer.tick(30)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get("sensor.plastic_slinger_active_prints")
    assert state.state == "2"

    freezer.tick(200)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.plastic_slinger_active_prints").state == "unavailable"


async def test_notifications_sensor_and_dismiss_actions(hass: HomeAssistant, aioclient_mock) -> None:
    await _setup(hass, aioclient_mock)

    notif_state = hass.states.get("sensor.plastic_slinger_notifications")
    assert notif_state is not None
    assert notif_state.state == "2"
    assert notif_state.attributes["active_count"] == 2
    assert notif_state.attributes["critical_count"] == 1
    assert notif_state.attributes["warning_count"] == 1
    assert notif_state.attributes["status_colors"] == DEFAULT_STATUS_COLORS
    assert [n["id"] for n in notif_state.attributes["notifications"]] == [11, 12]

    notif_entity = hass.data["entity_components"]["sensor"].get_entity("sensor.plastic_slinger_notifications")
    assert "notifications" in notif_entity._unrecorded_attributes
    assert "status_colors" in notif_entity._unrecorded_attributes

    aioclient_mock.post(f"{URL}/api/v1/notifications/11/dismiss", json={"ok": True, "id": 11, "dismissed": True})
    res_dismiss = await hass.services.async_call(
        DOMAIN, "dismiss_notification", {"notification_id": 11}, blocking=True, return_response=True
    )
    assert res_dismiss == {"notification_id": 11, "dismissed": True}

    notif_state = hass.states.get("sensor.plastic_slinger_notifications")
    assert notif_state.state == "1"
    assert notif_state.attributes["critical_count"] == 0
    assert notif_state.attributes["warning_count"] == 1
    assert [n["id"] for n in notif_state.attributes["notifications"]] == [12]

    aioclient_mock.post(f"{URL}/api/v1/notifications/dismiss-all", json={"ok": True, "dismissed_count": 1})
    res_all = await hass.services.async_call(
        DOMAIN, "dismiss_all_notifications", {}, blocking=True, return_response=True
    )
    assert res_all == {"ok": True, "dismissed_count": 1}

    notif_state = hass.states.get("sensor.plastic_slinger_notifications")
    assert notif_state.state == "0"
    assert notif_state.attributes["notifications"] == []


async def test_notification_image_proxy_view_serves_jpeg(hass: HomeAssistant, aioclient_mock, hass_client) -> None:
    await _setup(hass, aioclient_mock)
    jpeg_bytes = b"\xff\xd8\x11\x22\xff\xd9"
    aioclient_mock.get(
        f"{URL}/api/v1/notifications/11/image",
        content=jpeg_bytes,
        headers={"Content-Type": "image/jpeg"},
    )

    client = await hass_client()
    resp = await client.get("/api/plastic_slinger/notification_image/11")
    assert resp.status == 200
    assert resp.headers.get("Content-Type") == "image/jpeg"
    assert await resp.read() == jpeg_bytes


async def test_busy_printer_and_status_colors_preserved_across_dismiss(hass: HomeAssistant, aioclient_mock) -> None:
    custom_colors = {
        "printing": "#3ab0c7",
        "complete": "#22c55e",
        "paused": "#eab308",
        "busy": "#eab308",
        "failed": "#ef4444",
    }
    printers = [
        printer_tile(4, "PrinterC", status="busy", progress=0, remaining_seconds=None, can_dismiss=False),
        printer_tile(5, "PrinterB", status="complete", progress=100, remaining_seconds=0, can_dismiss=True),
    ]
    mock_service(aioclient_mock, printers, status_colors=custom_colors)
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=URL, data={CONF_URL: URL, CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.plastic_slinger_active_prints")
    assert state is not None
    assert state.state == "2"
    assert state.attributes["busy_count"] == 1
    assert state.attributes["status_colors"] == custom_colors
    assert state.attributes["status_colors"]["busy"] == "#eab308"
    assert [p["status"] for p in state.attributes["printers"]] == ["busy", "complete"]

    aioclient_mock.post(f"{URL}/api/v1/glance/5/dismiss", json={"printer_id": 5, "dismissed": True})
    await hass.services.async_call(DOMAIN, "dismiss_print", {"printer_id": 5}, blocking=True)

    state = hass.states.get("sensor.plastic_slinger_active_prints")
    assert state.state == "1"
    assert state.attributes["busy_count"] == 1
    assert state.attributes["complete_count"] == 0
    assert [p["id"] for p in state.attributes["printers"]] == [4]


async def test_to_make_sensor_and_printer_to_make_metadata(hass: HomeAssistant, aioclient_mock) -> None:
    printer_a = printer_tile(3, "PrinterA", status="printing", progress=48, remaining_seconds=1800)
    printer_a["to_make"] = {
        "row_key": "row-1",
        "listing_id": "5001",
        "title": "Wave Stand | Extra Keywords",
        "short_title": "Wave Stand",
        "part_id": 10,
        "part_name": "Base",
        "is_multi_part": True,
        "units_per_print": 1,
        "receipt_id": "9001",
        "transaction_id": "9101",
        "buyer_name": "Buyer One",
        "ship_by_ts": 1762400000,
        "variations": [],
        "personalizations": [],
        "resolved_colors": [{"hex": ["#B87333"], "metallic": True}],
    }
    rows = [
        to_make_row(
            key="row-1",
            short_title="Wave Stand",
            effective_left=2,
            printing_units=1,
            still_needed_units=1,
            active_prints=[
                {
                    "run_id": 7,
                    "printer_id": 3,
                    "printer_name": "PrinterA",
                    "machine_type": "CoreXY",
                    "part_id": 10,
                    "part_name": "Base",
                    "file_name": "Wave.gcode",
                    "status": "printing",
                    "progress_percent": 48,
                    "remaining_seconds": 1800,
                    "sub_text": "30m left",
                    "units_per_print": 1,
                    "receipt_id": "9001",
                    "transaction_id": "9101",
                    "buyer_name": "Buyer One",
                }
            ],
        ),
        to_make_row(
            key="row-2",
            short_title="Card Holder",
            shop_id="1002",
            shop_name="Second Shop",
            listing_id="5002",
            effective_left=3,
            printing_units=0,
            still_needed_units=3,
            active_prints=[],
        ),
    ]
    mock_service(aioclient_mock, [printer_a], to_make_rows=rows)
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=URL, data={CONF_URL: URL, CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    to_make_state = hass.states.get("sensor.plastic_slinger_to_make")
    assert to_make_state is not None
    assert to_make_state.state == "5"
    assert to_make_state.attributes["total_rows"] == 2
    assert to_make_state.attributes["total_units_left"] == 5
    assert to_make_state.attributes["printing_units"] == 1
    assert to_make_state.attributes["still_needed_units"] == 4
    assert to_make_state.attributes["printing_rows"] == 1
    assert to_make_state.attributes["needs_print_rows"] == 2
    assert to_make_state.attributes["connection"] == "Connected"
    assert to_make_state.attributes["status_colors"] == DEFAULT_STATUS_COLORS
    assert [s["shop_name"] for s in to_make_state.attributes["shops"]] == ["Main Shop", "Second Shop"]
    assert [r["key"] for r in to_make_state.attributes["rows"]] == ["row-1", "row-2"]

    entity = hass.data["entity_components"]["sensor"].get_entity("sensor.plastic_slinger_to_make")
    assert "rows" in entity._unrecorded_attributes
    assert "shops" in entity._unrecorded_attributes
    assert "status_colors" in entity._unrecorded_attributes

    # Glance printer preserves attached to_make order metadata
    active_state = hass.states.get("sensor.plastic_slinger_active_prints")
    assert active_state.attributes["printers"][0]["to_make"]["short_title"] == "Wave Stand"
    assert active_state.attributes["printers"][0]["to_make"]["part_name"] == "Base"


async def test_to_make_sensor_degrades_gracefully_when_file_management_disabled(
    hass: HomeAssistant, aioclient_mock
) -> None:
    mock_service(aioclient_mock, PRINTERS, to_make_status=404)
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=URL, data={CONF_URL: URL, CONF_API_KEY: API_KEY, CONF_VERIFY_SSL: True}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    active_state = hass.states.get("sensor.plastic_slinger_active_prints")
    assert active_state is not None
    assert active_state.state == "2"

    to_make_state = hass.states.get("sensor.plastic_slinger_to_make")
    assert to_make_state is not None
    assert to_make_state.state == "0"
    assert to_make_state.attributes["connection"] == "Unavailable"
    assert to_make_state.attributes["rows"] == []
