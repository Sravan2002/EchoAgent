import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile_app/services/api_service.dart';

void main() {
  group('ApiService', () {
    const apiBaseUrl = 'https://api.example.test';

    test('sends chat requests and returns the reply', () async {
      final service = ApiService(
        baseUrl: apiBaseUrl,
        client: MockClient((request) async {
          expect(request.method, 'POST');
          expect(request.url.path, Uri.parse(apiBaseUrl).resolve('chat').path);
          expect(jsonDecode(request.body), {'message': 'hello'});
          return http.Response(jsonEncode({'reply': 'Hi there'}), 200);
        }),
      );

      expect(await service.sendMessage('hello'), 'Hi there');
    });

    test(
      'preserves the message-generation request and response shape',
      () async {
        final service = ApiService(
          baseUrl: apiBaseUrl,
          client: MockClient((request) async {
            expect(
              request.url.path,
              Uri.parse(apiBaseUrl).resolve('generate-message').path,
            );
            expect(jsonDecode(request.body), {
              'mode': 'busy',
              'audience': 'friends',
              'language': 'en',
              'contacts': [
                {'name': 'Alex'},
              ],
              'memories': [],
              'broadcastAudience': null,
              'deviceContext': null,
            });
            return http.Response(jsonEncode({'message': 'I am busy'}), 200);
          }),
        );

        expect(
          await service.generateMessage(
            mode: 'busy',
            audience: 'friends',
            language: 'en',
            contacts: [
              {'name': 'Alex'},
            ],
            memories: [],
          ),
          'I am busy',
        );
      },
    );

    test('does not expose response bodies in HTTP errors', () async {
      const privateResponse = 'private-provider-response';
      final service = ApiService(
        baseUrl: apiBaseUrl,
        client: MockClient((_) async => http.Response(privateResponse, 500)),
      );

      await expectLater(
        service.sendMessage('hello'),
        throwsA(
          isA<Exception>().having(
            (error) => error.toString(),
            'message',
            allOf(contains('500'), isNot(contains(privateResponse))),
          ),
        ),
      );
    });

    test('does not expose malformed response bodies', () async {
      const privateResponse = 'private-provider-response';
      final service = ApiService(
        baseUrl: apiBaseUrl,
        client: MockClient((_) async => http.Response(privateResponse, 200)),
      );

      await expectLater(
        service.sendMessage('hello'),
        throwsA(
          isA<Exception>().having(
            (error) => error.toString(),
            'message',
            isNot(contains(privateResponse)),
          ),
        ),
      );
    });

    test('maps connection failures to a safe message', () async {
      final service = ApiService(
        baseUrl: apiBaseUrl,
        client: MockClient(
          (_) async =>
              throw http.ClientException('request context must not be shown'),
        ),
      );

      await expectLater(
        service.sendMessage('hello'),
        throwsA(
          isA<ApiException>().having(
            (error) => error.message,
            'message',
            allOf(
              contains('Unable to connect'),
              isNot(contains('request context must not be shown')),
            ),
          ),
        ),
      );
    });

    test('reports missing API configuration without making a request', () {
      final service = ApiService(baseUrl: '');

      expect(
        service.sendMessage('hello'),
        throwsA(
          isA<ApiException>().having(
            (error) => error.message,
            'message',
            contains('--dart-define=API_BASE_URL='),
          ),
        ),
      );
    });
  });
}
