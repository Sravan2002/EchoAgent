import 'dart:async';

import 'package:battery_plus/battery_plus.dart';
import 'package:flutter/services.dart';
import 'package:geolocator/geolocator.dart';

class DeviceContext {
  final int batteryPercentage;
  final String batteryStatus;

  final double? latitude;
  final double? longitude;
  final double? accuracyInMeters;

  final DateTime currentTime;
  final String? locationWarning;

  DeviceContext({
    required this.batteryPercentage,
    required this.batteryStatus,
    this.latitude,
    this.longitude,
    this.accuracyInMeters,
    required this.currentTime,
    this.locationWarning,
  });

  // ==========================================================
  // Google Maps Location Link
  // ==========================================================
  //
  // IMPORTANT:
  // Using /maps?q= avoids '&query=' in the SMS body.
  // This prevents the Samsung Messages app from truncating
  // the SMS after "?api=1".
  //
  // ==========================================================

  String get mapsLink {
    if (latitude == null || longitude == null) {
      return "";
    }

    return "https://www.google.com/maps"
        "?q=$latitude,$longitude";
  }

  bool get hasLocation => latitude != null && longitude != null;

  // ==========================================================
  // Formatted Time
  // ==========================================================

  String get formattedTime {
    final hour = currentTime.hour.toString().padLeft(2, '0');

    final minute = currentTime.minute.toString().padLeft(2, '0');

    final second = currentTime.second.toString().padLeft(2, '0');

    return "$hour:$minute:$second";
  }

  // ==========================================================
  // Formatted Date
  // ==========================================================

  String get formattedDate {
    final day = currentTime.day.toString().padLeft(2, '0');

    final month = currentTime.month.toString().padLeft(2, '0');

    final year = currentTime.year;

    return "$day-$month-$year";
  }
}

// ==========================================================
// Device Context Service
// ==========================================================

class DeviceContextService {
  final Battery _battery = Battery();

  // ==========================================================
  // Get Device Context
  // ==========================================================

  Future<DeviceContext> getDeviceContext() async {
    // ========================================================
    // BATTERY
    // ========================================================

    final batteryPercentage = await _battery.batteryLevel;

    final batteryState = await _battery.batteryState;

    String batteryStatus;

    switch (batteryState) {
      case BatteryState.charging:
        batteryStatus = "Charging";
        break;

      case BatteryState.full:
        batteryStatus = "Fully Charged";
        break;

      case BatteryState.discharging:
        batteryStatus = "Not Charging";
        break;

      case BatteryState.connectedNotCharging:
        batteryStatus = "Connected but Not Charging";
        break;

      case BatteryState.unknown:
        batteryStatus = "Unknown";
        break;
    }

    double? latitude;
    double? longitude;
    double? accuracyInMeters;
    String? locationWarning;

    try {
      final serviceEnabled = await Geolocator.isLocationServiceEnabled();

      if (!serviceEnabled) {
        locationWarning = "Location services are disabled.";
      } else {
        var permission = await Geolocator.checkPermission();

        if (permission == LocationPermission.denied) {
          permission = await Geolocator.requestPermission();
        }

        if (permission == LocationPermission.denied) {
          locationWarning = "Location permission was denied.";
        } else if (permission == LocationPermission.deniedForever) {
          locationWarning = "Location permission is disabled for EchoAgent.";
        } else {
          final position = await Geolocator.getCurrentPosition(
            locationSettings: const LocationSettings(
              accuracy: LocationAccuracy.high,
              timeLimit: Duration(seconds: 20),
            ),
          );

          latitude = position.latitude;
          longitude = position.longitude;
          accuracyInMeters = position.accuracy;
        }
      }
    } on TimeoutException {
      locationWarning = "Location could not be determined in time.";
    } on LocationServiceDisabledException {
      locationWarning = "Location services are disabled.";
    } on PermissionDeniedException {
      locationWarning = "Location permission was denied.";
    } on PlatformException catch (error) {
      locationWarning =
          "Location is unavailable: ${error.message ?? error.code}.";
    }

    // ========================================================
    // CURRENT TIME
    // ========================================================

    final currentTime = DateTime.now();

    // ========================================================
    // CREATE DEVICE CONTEXT
    // ========================================================

    final deviceContext = DeviceContext(
      batteryPercentage: batteryPercentage,
      batteryStatus: batteryStatus,
      latitude: latitude,
      longitude: longitude,
      accuracyInMeters: accuracyInMeters,
      currentTime: currentTime,
      locationWarning: locationWarning,
    );

    // ========================================================
    return deviceContext;
  }
}
