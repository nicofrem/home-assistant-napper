"""Load the dashboard and render the counter in Home Assistant."""

import shutil
from pathlib import Path

import pytest
from homeassistant.components.lovelace.dashboard import LovelaceYAML
from homeassistant.helpers.template import Template


@pytest.mark.parametrize(
    ("asleep", "awake", "headline"),
    [
        ("42", "unknown", "Dormida hace 42 min"),
        ("unknown", "72", "Despierta hace 1 h 12 min"),
        ("unavailable", "unavailable", "Tiempo sin datos"),
    ],
)
async def test_dashboard_renders_selected_counter(
    hass, asleep, awake, headline
) -> None:
    source = Path(__file__).parents[1] / "dashboard" / "home-assistant-napper.yaml"
    shutil.copyfile(source, hass.config.path("home-assistant-napper.yaml"))
    dashboard = LovelaceYAML(
        hass, "home-assistant-napper", {"filename": "home-assistant-napper.yaml"}
    )
    content = await dashboard.async_load(force=True)
    counter, prediction = content["views"][0]["cards"]
    hass.states.async_set("sensor.bebe_tiempo_dormida", asleep)
    hass.states.async_set("sensor.bebe_tiempo_despierta", awake)

    rendered = Template(counter["content"], hass).async_render()

    assert str(rendered).strip() == f"## {headline}"
    assert prediction["entities"][0]["entity"] == "sensor.bebe_proxima_siesta"
