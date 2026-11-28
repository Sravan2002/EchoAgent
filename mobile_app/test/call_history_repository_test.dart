import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:mobile_app/models/call_transcript.dart';
import 'package:mobile_app/services/call_history_service.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('local history compatibility', () {
    test('loads legacy records and defaults their origin to manual', () async {
      SharedPreferences.setMockInitialValues({
        CallHistoryService.storageKey: jsonEncode([
          {
            'id': 'old-entry',
            'createdAt': '2025-03-01T10:00:00.000',
            'contactName': 'Riley',
            'phoneNumber': null,
            'transcript': 'Manually saved legacy transcript',
          },
        ]),
      });

      final service = CallHistoryService();
      final transcripts = await service.loadTranscripts();

      expect(service.usesRemoteRepository, isFalse);
      expect(transcripts.single.contactName, 'Riley');
      expect(transcripts.single.source, 'manual');
      expect(transcripts.single.status, 'manual_entry');
    });
  });

  group('HTTP call history repository', () {
    late _FakeHttpClient client;
    late HttpCallHistoryRepository repository;

    setUp(() {
      client = _FakeHttpClient();
      repository = HttpCallHistoryRepository(
        authenticatedClient: client,
        baseUri: Uri.parse('https://history.example.test'),
      );
    });

    test('maps server sessions and richer segment metadata', () async {
      client.respondWith(
        'GET',
        '/api/call-sessions',
        http.Response(
          '{"sessions":[{"id":"server-1","created_at":"2025-04-02T09:30:00Z",'
          '"caller_name":"Sam","phone_number":"555-0144","status":"complete",'
          '"source":"bluetooth_hfp","summary":"Greeting","intent":"check_in",'
          '"urgency":"low","extracted_details":{"topic":"visit"},'
          '"mode_classification":"personal",'
          '"transcript_segments":[{"id":"seg-1","text":"Hello",'
          '"speaker":"agent","start_ms":1500,"end_ms":1900,"confidence":0.97},'
          '{"id":"seg-2","text":"Hi","speaker":"caller","start_ms":2000,'
          '"end_ms":2300,"confidence":0.9}]}]}',
          200,
        ),
      );

      final sessions = await repository.listSessions();

      expect(client.requests.single.url.path, '/api/call-sessions');
      expect(sessions.single.id, 'server-1');
      expect(sessions.single.source, 'bluetooth_hfp');
      expect(sessions.single.status, 'complete');
      expect(sessions.single.transcript, 'Hello\nHi');
      expect(sessions.single.segments.first.startSeconds, 1.5);
      expect(sessions.single.segments.first.id, 'seg-1');
      expect(sessions.single.segments.first.confidence, 0.97);
      expect(sessions.single.segments.last.speaker, 'caller');
      expect(sessions.single.contactName, 'Sam');
      expect(sessions.single.summary, 'Greeting');
      expect(sessions.single.intent, 'check_in');
      expect(sessions.single.urgency, 'low');
      expect(sessions.single.extractedDetails, {'topic': 'visit'});
      expect(sessions.single.modeClassification, 'personal');
    });

    test(
      'maps detail, posts records and deletes by encoded session id',
      () async {
        client.respondWith(
          'GET',
          '/api/call-sessions/id-1',
          http.Response(
            '{"session":{"id":"id-1","createdAt":"2025-05-01T00:00:00Z",'
            '"transcript":"Server transcript"}}',
            200,
          ),
        );
        final detail = await repository.getSession('id-1');
        expect(detail.transcript, 'Server transcript');

        client.respondWith(
          'POST',
          '/api/call-sessions',
          http.Response(
            '{"id":"created-1","created_at":"2025-05-02T00:00:00Z",'
            '"source":"recorded_audio","status":"processed",'
            '"transcript_segments":[{"id":"new-seg","start_ms":0,"end_ms":600,'
            '"text":"Hello","speaker":"caller","confidence":0.99}]}',
            201,
          ),
        );
        final created = await repository.createSession(
          CallTranscript(
            id: 'local-id',
            createdAt: DateTime.utc(2025, 5, 2),
            transcript: 'Hello',
            source: 'recorded_audio',
            status: 'processing',
            segments: [
              TranscriptSegment(
                id: 'new-seg',
                startMs: 0,
                endMs: 600,
                text: 'Hello',
                speaker: 'caller',
                confidence: 0.99,
              ),
            ],
          ),
        );
        expect(created.id, 'created-1');
        expect(created.source, 'recorded_audio');
        final postRequest = client.requests.last;
        expect(postRequest.method, 'POST');
        final posted = jsonDecode(postRequest.body) as Map<String, dynamic>;
        expect(posted['source'], 'recorded_audio');
        expect(posted['status'], 'processing');
        expect(posted['caller_name'], isNull);
        expect(posted['transcript_segments'], [
          {
            'id': 'new-seg',
            'start_ms': 0,
            'end_ms': 600,
            'text': 'Hello',
            'speaker': 'caller',
            'confidence': 0.99,
          },
        ]);
        expect(posted.containsKey('transcript'), isFalse);

        final requestCount = client.requests.length;
        await expectLater(
          repository.createSession(
            CallTranscript(
              id: 'manual-id',
              createdAt: DateTime.utc(2025, 5, 2),
              transcript: 'Manual text',
            ),
          ),
          throwsA(isA<CallHistoryRepositoryException>()),
        );
        await expectLater(
          repository.createSession(
            CallTranscript(
              id: 'mislabeled-manual',
              createdAt: DateTime.utc(2025, 5, 2),
              transcript: 'Typed manually',
              source: 'recorded_audio',
            ),
          ),
          throwsA(isA<CallHistoryRepositoryException>()),
        );
        expect(client.requests, hasLength(requestCount));

        client.respondWith(
          'DELETE',
          '/api/call-sessions/id%2Fwith%20space',
          http.Response('', 204),
        );
        await repository.deleteSession('id/with space');
        expect(client.requests.last.method, 'DELETE');
      },
    );

    test('remote mode is opt-in and uses the injected repository', () async {
      SharedPreferences.setMockInitialValues({});
      final fakeRepository = _FakeRepository();
      final service = CallHistoryService(remoteRepository: fakeRepository);
      final results = await service.loadTranscripts();

      expect(service.usesRemoteRepository, isTrue);
      expect(results.single.id, 'remote');
    });

    test('manual save stays local when remote repository is enabled', () async {
      SharedPreferences.setMockInitialValues({});
      final fakeRepository = _FakeRepository();
      final service = CallHistoryService(remoteRepository: fakeRepository);

      await service.saveTranscript(
        CallTranscript(
          id: 'manual-local',
          createdAt: DateTime.utc(2025, 7, 1),
          transcript: 'Pasted by user',
        ),
      );

      expect(fakeRepository.created, isEmpty);
      final loaded = await service.loadTranscripts();
      expect(loaded.map((item) => item.id), ['manual-local', 'remote']);
      expect(loaded.first.source, 'manual');
      expect(loaded.first.status, 'manual_entry');

      await service.deleteTranscript('manual-local');
      expect(fakeRepository.deleted, isEmpty);
      expect((await service.loadTranscripts()).map((item) => item.id), [
        'remote',
      ]);
    });

    test('parses old local segment time fields as milliseconds', () {
      final transcript = CallTranscript.fromJson({
        'id': 'legacy-segments',
        'createdAt': '2025-06-01T00:00:00Z',
        'transcript': 'Older segment',
        'segments': [
          {'text': 'Older segment', 'start_seconds': 1.25, 'end_seconds': 2},
        ],
      });

      expect(transcript.segments.single.startMs, 1250);
      expect(transcript.segments.single.endMs, 2000);
    });
  });
}

class _FakeHttpClient extends http.BaseClient {
  final List<_CapturedRequest> requests = [];
  final Map<String, http.Response> _responses = {};

  void respondWith(String method, String path, http.Response response) {
    _responses['$method $path'] = response;
  }

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    final body = request is http.Request ? request.body : '';
    requests.add(
      _CapturedRequest(method: request.method, url: request.url, body: body),
    );
    final response = _responses['${request.method} ${request.url.path}'];
    if (response == null) {
      return http.StreamedResponse(const Stream.empty(), 404);
    }
    return http.StreamedResponse(
      Stream.value(utf8.encode(response.body)),
      response.statusCode,
      headers: response.headers,
    );
  }
}

class _CapturedRequest {
  const _CapturedRequest({
    required this.method,
    required this.url,
    required this.body,
  });

  final String method;
  final Uri url;
  final String body;
}

class _FakeRepository implements CallHistoryRepository {
  final List<CallTranscript> created = [];
  final List<String> deleted = [];

  @override
  Future<CallTranscript> createSession(CallTranscript transcript) async =>
      (created..add(transcript)).last;

  @override
  Future<void> deleteSession(String id) async {
    deleted.add(id);
  }

  @override
  Future<CallTranscript> getSession(String id) async => CallTranscript(
    id: id,
    createdAt: DateTime.utc(2025),
    transcript: 'remote',
    source: 'recorded_audio',
    status: 'complete',
  );

  @override
  Future<List<CallTranscript>> listSessions() async => [
    await getSession('remote'),
  ];
}
