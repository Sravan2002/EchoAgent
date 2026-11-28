import 'dart:async';

import 'package:battery_plus/battery_plus.dart';
import 'package:flutter/services.dart';
import 'package:geolocator/geolocator.dart';

class DeviceContext {
  final int? batteryPercentage;
  final String batteryStatus;

  final double? latitude;
  final double? longitude;
  final double? accuracyInMeters;

  final DateTime currentTime;
  final String? locationWarning;

  DeviceContext({
    this.batteryPercentage,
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

class LocationFix {
  const LocationFix({
    required this.latitude,
    required this.longitude,
    this.accuracyInMeters,
  });

  final double latitude;
  final double longitude;
  final double? accuracyInMeters;
}

abstract class LocationSource {
  Future<bool> isServiceEnabled();
  Future<LocationPermission> checkPermission();
  Future<LocationPermission> requestPermission();
  Future<LocationFix> getCurrentLocation(Duration timeLimit);
}

class GeolocatorLocationSource implements LocationSource {
  const GeolocatorLocationSource();

  @override
  Future<bool> isServiceEnabled() => Geolocator.isLocationServiceEnabled();

  @override
  Future<LocationPermission> checkPermission() => Geolocator.checkPermission();

  @override
  Future<LocationPermission> requestPermission() =>
      Geolocator.requestPermission();

  @override
  Future<LocationFix> getCurrentLocation(Duration timeLimit) async {
    final position = await Geolocator.getCurrentPosition(
      locationSettings: LocationSettings(
        accuracy: LocationAccuracy.high,
        timeLimit: timeLimit,
      ),
    );
    return LocationFix(
      latitude: position.latitude,
      longitude: position.longitude,
      accuracyInMeters: position.accuracy,
    );
  }
}

class DeviceContextService {
  DeviceContextService({
    Future<int> Function()? batteryLevelReader,
    Future<BatteryState> Function()? batteryStateReader,
    LocationSource? locationSource,
    this.locationTimeout = defaultLocationTimeout,
  }) : _batteryLevelReader = batteryLevelReader,
       _batteryStateReader = batteryStateReader,
       _locationSource = locationSource ?? const GeolocatorLocationSource();

  // Upper bound for the whole location lookup (service check, permission
  // prompt and GPS fix) so urgent messages are never held up by a slow GPS.
  static const Duration defaultLocationTimeout = Duration(seconds: 8);

  final Duration locationTimeout;
  final LocationSource _locationSource;
  final Future<int> Function()? _batteryLevelReader;
  final Future<BatteryState> Function()? _batteryStateReader;
  Battery? _battery;

  Battery get _platformBattery => _battery ??= Battery();

  // ==========================================================
  // Get Device Context
  // ==========================================================

  // Battery and location are read concurrently. This never throws: anything
  // that cannot be read is left empty and described in the warning.
  Future<DeviceContext> getDeviceContext() async {
    final batteryFuture = _readBattery();
    final locationFuture = _readLocation();

    final battery = await batteryFuture;
    final location = await locationFuture;

    return DeviceContext(
      batteryPercentage: battery.$1,
      batteryStatus: battery.$2,
      latitude: location.fix?.latitude,
      longitude: location.fix?.longitude,
      accuracyInMeters: location.fix?.accuracyInMeters,
      currentTime: DateTime.now(),
      locationWarning: location.warning,
    );
  }

  Future<(int?, String)> _readBattery() async {
    try {
      final level =
          await (_batteryLevelReader ?? () => _platformBattery.batteryLevel)();
      final state =
          await (_batteryStateReader ?? () => _platformBattery.batteryState)();

      final status = switch (state) {
        BatteryState.charging => "Charging",
        BatteryState.full => "Fully Charged",
        BatteryState.discharging => "Not Charging",
        BatteryState.connectedNotCharging => "Connected but Not Charging",
        BatteryState.unknown => "Unknown",
      };
      return (level, status);
    } catch (_) {
      return (null, "Unknown");
    }
  }

  Future<({LocationFix? fix, String? warning})> _readLocation() async {
    try {
      final fix = await _lookUpLocation().timeout(locationTimeout);
      return (fix: fix, warning: null);
    } on TimeoutException {
      return (fix: null, warning: "Location could not be determined in time.");
    } on _LocationUnavailable catch (error) {
      return (fix: null, warning: error.message);
    } on LocationServiceDisabledException {
      return (fix: null, warning: "Location services are disabled.");
    } on PermissionDeniedException {
      return (fix: null, warning: "Location permission was denied.");
    } on PlatformException catch (error) {
      return (
        fix: null,
        warning: "Location is unavailable: ${error.message ?? error.code}.",
      );
    } catch (_) {
      return (fix: null, warning: "Location is unavailable.");
    }
  }

  Future<LocationFix> _lookUpLocation() async {
    if (!await _locationSource.isServiceEnabled()) {
      throw const _LocationUnavailable("Location services are disabled.");
    }

    var permission = await _locationSource.checkPermission();

    if (permission == LocationPermission.denied) {
      permission = await _locationSource.requestPermission();
    }

    if (permission == LocationPermission.denied) {
      throw const _LocationUnavailable("Location permission was denied.");
    }
    if (permission == LocationPermission.deniedForever) {
      throw const _LocationUnavailable(
        "Location permission is disabled for EchoAgent.",
      );
    }

    return _locationSource.getCurrentLocation(locationTimeout);
  }
}

class _LocationUnavailable implements Exception {
  const _LocationUnavailable(this.message);

  final String message;
}
