from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import Air352ApiError, Air352AuthError, Air352ConnectionError
from .const import DEVICE_TYPE_HUMIDIFIER, DOMAIN, HUMIDIFIER_WORK_MODES, MANUFACTURER
from .coordinator import Air352Coordinator

PARALLEL_UPDATES = 1

WORK_MODE = "WorkMode"
# Standby is a reported state. The power switch controls turning the device off.
SELECTABLE_MODES = {mode: code for code, mode in HUMIDIFIER_WORK_MODES.items() if code != 0}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: Air352Coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        Air352HumidifierMode(coordinator, device)
        for device in coordinator.devices
        if device.get("categoryKey") == DEVICE_TYPE_HUMIDIFIER
        and WORK_MODE in (coordinator.data or {}).get(device["iotId"], {})
    ])


class Air352HumidifierMode(CoordinatorEntity[Air352Coordinator], SelectEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "humidifier_mode"
    _attr_icon = "mdi:air-humidifier"
    _attr_options = list(SELECTABLE_MODES)

    def __init__(self, coordinator: Air352Coordinator, device: dict) -> None:
        super().__init__(coordinator)
        self._iot_id = device["iotId"]
        self._attr_unique_id = f"{self._iot_id}_humidifier_mode"
        info = coordinator.device_infos.get(self._iot_id, {})
        self._attr_device_info = {
            "identifiers": {(DOMAIN, self._iot_id)},
            "name": device.get("productName", "352 Device"),
            "manufacturer": MANUFACTURER,
            "model": info.get("firmwareVersion", device.get("productModel", "")),
        }

    @property
    def available(self) -> bool:
        return super().available and WORK_MODE in self._device_properties

    @property
    def _device_properties(self) -> dict:
        return (self.coordinator.data or {}).get(self._iot_id, {})

    @property
    def current_option(self) -> str | None:
        prop = self._device_properties.get(WORK_MODE)
        value = prop.get("value") if isinstance(prop, dict) else prop
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        mode = HUMIDIFIER_WORK_MODES.get(value)
        return mode if mode in SELECTABLE_MODES else None

    async def async_select_option(self, option: str) -> None:
        try:
            await self.coordinator.api.set_device_properties(
                self._iot_id, {WORK_MODE: SELECTABLE_MODES[option]}
            )
        except (Air352ApiError, Air352AuthError, Air352ConnectionError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="humidifier_mode_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        await self.coordinator.async_request_refresh()
