import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'device_context_service.dart';

class ApiException implements Exception {
  final int statusCode;
  final String message;

  const ApiException(this.statusCode, this.message);

  @override
  String toString() => message;
}

class ApiService {
  ApiService({this.client, String? baseUrl})
    : _baseUrl = baseUrl ?? ApiService.baseUrl;

  static const String baseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: '',
  );
  static const Duration _requestTimeout = Duration(seconds: 30);
  final http.Client? client;
  final String _baseUrl;

  Uri _endpoint(String path) {
    if (_baseUrl.trim().isEmpty) {
      throw const ApiException(
        0,
        'API address is not configured. Run the app with '
        '--dart-define=API_BASE_URL=https://your-api.example.com.',
      );
    }

    final normalizedBaseUrl = _baseUrl.endsWith('/') ? _baseUrl : '$_baseUrl/';
    final baseUri = Uri.tryParse(normalizedBaseUrl);
    if (baseUri == null ||
        (baseUri.scheme != 'http' && baseUri.scheme != 'https') ||
        baseUri.host.isEmpty) {
      throw const ApiException(
        0,
        'API address is invalid. Configure API_BASE_URL with a valid '
        'HTTP or HTTPS URL.',
      );
    }

    return baseUri.resolve(path);
  }

  Future<http.Response> _postJson(
    String path,
    Map<String, dynamic> body,
  ) async {
    try {
      final request =
          client?.post(
            _endpoint(path),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode(body),
          ) ??
          http.post(
            _endpoint(path),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode(body),
          );
      return await request.timeout(_requestTimeout);
    } on TimeoutException {
      throw const ApiException(
        0,
        'The server took too long to respond. Please try again.',
      );
    } on http.ClientException {
      throw const ApiException(
        0,
        'Unable to connect to the server. Check your connection and try again.',
      );
    }
  }

  String _readResponseString(String responseBody, String key) {
    try {
      final data = jsonDecode(responseBody);
      if (data is Map<String, dynamic> && data[key] is String) {
        return data[key] as String;
      }
    } on FormatException {
      // Do not expose response contents, which may contain personal data.
    }

    throw Exception(
      'The server returned an invalid response. Please try again.',
    );
  }

  /// The backend returns 503 both when the AI provider is rate limited and
  /// when authentication is disabled or misconfigured. These need different
  /// user messages, so inspect the response body to tell them apart without
  /// exposing its contents to the user.
  String _messageFor503(http.Response response) {
    try {
      final data = jsonDecode(response.body);
      if (data is Map<String, dynamic>) {
        final detail = data['detail'];
        if (detail is String &&
            detail.toLowerCase().contains('authentication')) {
          return 'The EchoAgent backend is not configured for sign-in. '
              'Contact the person running the backend before trying again.';
        }
      }
    } on FormatException {
      // Unreadable body: fall back to the generic busy message.
    }
    return 'The AI message provider is temporarily busy. Please wait a '
        'minute and try again.';
  }

  // ==========================================================
  // Developer Chat API
  // ==========================================================

  Future<String> sendMessage(String message) async {
    final response = await _postJson('chat', {'message': message});

    if (response.statusCode == 200) {
      return _readResponseString(response.body, 'reply');
    }

    if (response.statusCode == 503) {
      throw ApiException(response.statusCode, _messageFor503(response));
    }

    throw ApiException(
      response.statusCode,
      response.statusCode == 429
          ? 'The AI message provider is temporarily busy. Please wait a '
                'minute and try again.'
          : 'Failed to get response (status: ${response.statusCode}). '
                'Please try again.',
    );
  }

  // ==========================================================
  // EchoAgent Communication API
  // ==========================================================

  Future<String> generateMessage({
    required String mode,
    required String audience,
    required String language,
    required List contacts,
    required List memories,

    // --------------------------------------------------------
    // Broadcast Audience
    // --------------------------------------------------------
    String? broadcastAudience,

    // --------------------------------------------------------
    // Device Context
    // --------------------------------------------------------
    DeviceContext? deviceContext,
  }) async {
    // ========================================================
    // Convert ContactMemory objects into JSON
    // ========================================================

    final memoryData = memories.map((memory) => memory.toJson()).toList();

    // ========================================================
    // Device Context
    // ========================================================

    Map<String, dynamic>? deviceContextData;

    if (deviceContext != null) {
      deviceContextData = {
        // ----------------------------------------------------
        // Battery
        // ----------------------------------------------------
        "batteryPercentage": deviceContext.batteryPercentage,

        "batteryStatus": deviceContext.batteryStatus,

        // ----------------------------------------------------
        // Location
        // ----------------------------------------------------
        "latitude": deviceContext.latitude,

        "longitude": deviceContext.longitude,

        // ----------------------------------------------------
        // GPS Accuracy
        // ----------------------------------------------------
        "accuracyInMeters": deviceContext.accuracyInMeters,

        // ----------------------------------------------------
        // Google Maps
        // ----------------------------------------------------
        "mapsLink": deviceContext.mapsLink,

        // ----------------------------------------------------
        // Date & Time
        // ----------------------------------------------------
        "currentDate": deviceContext.formattedDate,

        "currentTime": deviceContext.formattedTime,
      };
    }

    // ========================================================
    // Request Body
    // ========================================================

    final requestBody = {
      "mode": mode,

      "audience": audience,

      "language": language,

      "contacts": contacts,

      "memories": memoryData,

      // ------------------------------------------------------
      // Broadcast Audience
      //
      // For normal modes this will be null.
      // For Broadcast:
      // Personal / Friends / Professional
      // ------------------------------------------------------
      "broadcastAudience": broadcastAudience,

      "deviceContext": deviceContextData,
    };

    // ========================================================
    // Backend Request
    // ========================================================

    final response = await _postJson('generate-message', requestBody);

    // ========================================================
    // Response
    // ========================================================

    if (response.statusCode == 200) {
      return _readResponseString(response.body, 'message');
    }

    if (response.statusCode == 503) {
      throw ApiException(response.statusCode, _messageFor503(response));
    }

    throw ApiException(
      response.statusCode,
      response.statusCode == 429
          ? 'The AI message provider is temporarily busy. Please wait a '
                'minute and try again.'
          : 'Failed to generate message. Please try again.',
    );
  }
}
