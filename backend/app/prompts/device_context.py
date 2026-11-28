from app.models.message_request import DeviceContext


def format_device_context(
    device_context: DeviceContext | None,
) -> str:
    if device_context is None:
        return "Device context is not available."

    lines: list[str] = []

    if device_context.batteryPercentage is not None:
        lines.extend(
            [
                "Battery Percentage:",
                f"{device_context.batteryPercentage}%",
            ]
        )

    if device_context.batteryStatus:
        lines.extend(
            [
                "Battery Status:",
                device_context.batteryStatus,
            ]
        )

    if device_context.mapsLink:
        lines.extend(
            [
                "Google Maps Location:",
                device_context.mapsLink,
            ]
        )
    elif (
        device_context.latitude is not None
        and device_context.longitude is not None
    ):
        lines.extend(
            [
                "Current Location:",
                f"Latitude: {device_context.latitude}",
                f"Longitude: {device_context.longitude}",
            ]
        )
    else:
        lines.extend(
            [
                "Current Location:",
                "Unavailable",
            ]
        )

    if device_context.accuracyInMeters is not None:
        lines.extend(
            [
                "Location Accuracy:",
                f"{device_context.accuracyInMeters} meters",
            ]
        )

    if device_context.currentDate:
        lines.extend(
            [
                "Current Date:",
                device_context.currentDate,
            ]
        )

    if device_context.currentTime:
        lines.extend(
            [
                "Current Time:",
                device_context.currentTime,
            ]
        )

    return "\n".join(lines)
