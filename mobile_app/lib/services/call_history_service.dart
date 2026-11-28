import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../models/call_transcript.dart';

abstract interface class CallHistoryRepository {
  Future<List<CallTranscript>> listSessions();

  Future<CallTranscript> getSession(String id);

  Future<CallTranscript> createSession(CallTranscript transcript);

  Future<void> deleteSession(String id);
}

/// REST history access using a caller-supplied, authentication-configured client.
///
/// This class does not create a client or provide credentials.
class HttpCallHistoryRepository implements CallHistoryRepository {
  HttpCallHistoryRepository({
    required http.Client authenticatedClient,
    required Uri baseUri,
  }) : _client = authenticatedClient,
       _collectionUri = baseUri.resolve('/api/call-sessions');

  final http.Client _client;
  final Uri _collectionUri;

  @override
  Future<List<CallTranscript>> listSessions() async {
    final response = await _client.get(_collectionUri);
    _checkResponse(response, const [200]);
    final decoded = _decodeResponse(response);
    final sessions = _unwrapList(decoded);
    final transcripts = sessions
        .map(
          (session) => CallTranscript.fromJson(
            _asJsonObject(session),
            defaultSource: 'server',
          ),
        )
        .toList();
    transcripts.sort((a, b) => b.createdAt.compareTo(a.createdAt));
    return transcripts;
  }

  @override
  Future<CallTranscript> getSession(String id) async {
    final response = await _client.get(_sessionUri(id));
    _checkResponse(response, const [200]);
    return _parseSession(_decodeResponse(response));
  }

  @override
  Future<CallTranscript> createSession(CallTranscript transcript) async {
    if (transcript.isManualEntry || !transcript.isSupportedBackendSource) {
      throw const CallHistoryRepositoryException(
        'Only recorded_audio, in_app_microphone, or bluetooth_hfp sessions '
        'can be sent to the call history API.',
      );
    }
    final response = await _client.post(
      _collectionUri,
      headers: const {'content-type': 'application/json'},
      body: jsonEncode(transcript.toApiJson()),
    );
    _checkResponse(response, const [200, 201]);
    if (response.body.trim().isEmpty) return transcript;
    return _parseSession(
      _decodeResponse(response),
      defaultSource: transcript.source!,
    );
  }

  @override
  Future<void> deleteSession(String id) async {
    final response = await _client.delete(_sessionUri(id));
    _checkResponse(response, const [200, 202, 204]);
  }

  Uri _sessionUri(String id) => _collectionUri.replace(
    path: '${_collectionUri.path}/${Uri.encodeComponent(id)}',
  );

  CallTranscript _parseSession(
    Object? decoded, {
    String defaultSource = 'server',
  }) {
    var session = decoded;
    if (session is Map) {
      final sessionMap = session;
      for (final key in const ['session', 'call_session', 'data']) {
        final wrapped = sessionMap[key];
        if (wrapped is Map) {
          session = wrapped;
          break;
        }
      }
    }
    return CallTranscript.fromJson(
      _asJsonObject(session),
      defaultSource: defaultSource,
    );
  }

  List<Object?> _unwrapList(Object? decoded) {
    if (decoded is List) return decoded.cast<Object?>();
    if (decoded is Map) {
      for (final key in const ['sessions', 'items', 'data']) {
        final items = decoded[key];
        if (items is List) return items.cast<Object?>();
      }
    }
    throw const FormatException('Call history response must contain a list.');
  }

  Map<String, dynamic> _asJsonObject(Object? value) {
    if (value is! Map) {
      throw const FormatException('Call history session must be an object.');
    }
    return Map<String, dynamic>.from(value);
  }

  Object? _decodeResponse(http.Response response) {
    try {
      return jsonDecode(response.body);
    } on FormatException catch (error) {
      throw CallHistoryRepositoryException(
        'The call history server returned invalid JSON: ${error.message}',
      );
    }
  }

  void _checkResponse(http.Response response, List<int> acceptedStatuses) {
    if (acceptedStatuses.contains(response.statusCode)) return;
    throw CallHistoryRepositoryException(
      'Call history request failed (${response.statusCode}).',
    );
  }
}

class CallHistoryService {
  static const String storageKey = 'echoagent_call_transcripts';

  CallHistoryService({this.remoteRepository});

  final CallHistoryRepository? remoteRepository;

  bool get usesRemoteRepository => remoteRepository != null;

  Future<List<CallTranscript>> loadTranscripts() async {
    final remoteRepository = this.remoteRepository;
    if (remoteRepository != null) {
      final localManual = (await _loadLocalTranscripts())
          .where((transcript) => transcript.isManualEntry)
          .toList();
      final sessions = await remoteRepository.listSessions();
      final byId = <String, CallTranscript>{
        for (final transcript in localManual) transcript.id: transcript,
        for (final transcript in sessions) transcript.id: transcript,
      };
      final transcripts = byId.values.toList();
      _sortNewestFirst(transcripts);
      return transcripts;
    }

    return _loadLocalTranscripts();
  }

  Future<List<CallTranscript>> _loadLocalTranscripts() async {
    final prefs = await SharedPreferences.getInstance();
    final storedData = prefs.getString(storageKey);

    if (storedData == null) {
      return [];
    }
    if (storedData.isEmpty) {
      throw const CallHistoryFormatException(
        'Saved transcript history is empty but not valid JSON. '
        'The stored data was left unchanged.',
      );
    }

    try {
      final decoded = jsonDecode(storedData);
      if (decoded is! List) {
        throw const FormatException('History data must be a list.');
      }

      final transcripts = decoded.map((item) {
        if (item is! Map) {
          throw const FormatException('Each history entry must be an object.');
        }
        return CallTranscript.fromJson(Map<String, dynamic>.from(item));
      }).toList();
      _sortNewestFirst(transcripts);
      return transcripts;
    } on FormatException catch (error) {
      throw CallHistoryFormatException(
        'Saved transcript history could not be read. The stored data was '
        'left unchanged. ${error.message}',
      );
    } catch (error) {
      throw CallHistoryFormatException(
        'Saved transcript history could not be read. The stored data was '
        'left unchanged. $error',
      );
    }
  }

  Future<void> saveTranscript(CallTranscript transcript) async {
    final remoteRepository = this.remoteRepository;
    if (remoteRepository != null && !transcript.isManualEntry) {
      if (!transcript.isSupportedBackendSource) {
        throw const CallHistoryRepositoryException(
          'This call source is not supported by the history API.',
        );
      }
      await remoteRepository.createSession(transcript);
      return;
    }

    final transcripts = await _loadLocalTranscripts();
    final index = transcripts.indexWhere((item) => item.id == transcript.id);

    if (index == -1) {
      transcripts.add(transcript);
    } else {
      transcripts[index] = transcript;
    }
    await _saveAll(transcripts);
  }

  Future<void> deleteTranscript(String id) async {
    final remoteRepository = this.remoteRepository;
    if (remoteRepository != null) {
      final local = await _loadLocalTranscripts();
      final localMatches = local.where((item) => item.id == id).toList();
      if (localMatches.isNotEmpty && localMatches.first.isManualEntry) {
        local.removeWhere((item) => item.id == id);
        await _saveAll(local);
        return;
      }
      await remoteRepository.deleteSession(id);
      return;
    }

    final transcripts = await loadTranscripts();
    transcripts.removeWhere((item) => item.id == id);
    await _saveAll(transcripts);
  }

  Future<void> clearHistory() async {
    final remoteRepository = this.remoteRepository;
    if (remoteRepository != null) {
      final transcripts = await remoteRepository.listSessions();
      for (final transcript in transcripts) {
        await remoteRepository.deleteSession(transcript.id);
      }
      final localManual = (await _loadLocalTranscripts())
          .where((transcript) => transcript.isManualEntry)
          .toList();
      await _saveAll(localManual);
      return;
    }

    await _saveAll([]);
  }

  Future<void> _saveAll(List<CallTranscript> transcripts) async {
    final prefs = await SharedPreferences.getInstance();
    _sortNewestFirst(transcripts);
    final saved = await prefs.setString(
      storageKey,
      jsonEncode(transcripts.map((item) => item.toJson()).toList()),
    );
    if (!saved) {
      throw StateError('Transcript history could not be saved.');
    }
  }

  void _sortNewestFirst(List<CallTranscript> transcripts) {
    transcripts.sort((a, b) => b.createdAt.compareTo(a.createdAt));
  }
}

class CallHistoryFormatException implements Exception {
  const CallHistoryFormatException(this.message);

  final String message;

  @override
  String toString() => message;
}

class CallHistoryRepositoryException implements Exception {
  const CallHistoryRepositoryException(this.message);

  final String message;

  @override
  String toString() => message;
}
