import 'package:flutter/foundation.dart';

import '../services/api_service.dart';

class ChatProvider extends ChangeNotifier {
  ChatProvider({ApiService? apiService})
    : _apiService = apiService ?? ApiService();

  final ApiService _apiService;

  bool _isLoading = false;
  String? _error;
  String? _response;

  bool get isLoading => _isLoading;
  String? get error => _error;
  String? get response => _response;

  Future<String?> sendMessage(String message) async {
    final trimmed = message.trim();
    if (trimmed.isEmpty || _isLoading) {
      return _response;
    }

    _isLoading = true;
    _error = null;
    notifyListeners();

    try {
      _response = await _apiService.sendMessage(trimmed);
      return _response;
    } catch (error) {
      _error = error.toString();
      rethrow;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }
}
