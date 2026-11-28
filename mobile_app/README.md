# EchoAgent mobile app

Flutter client for EchoAgent's communication-assistance modes, contact
personalization, and local call-history screens. This package is separate from
the backend; start and configure the backend separately for message generation.

## Start here

Install Flutter with Dart SDK 3.12.2 or newer in the compatible 3.x range
(`pubspec.yaml` specifies `^3.12.2`), and set up an Android emulator or device
using `flutter doctor`. From `mobile_app`, run:

```powershell
flutter pub get
flutter devices
flutter run --dart-define=API_BASE_URL=https://your-api.example.com
```

Choose a device if Flutter prompts you. Without `API_BASE_URL`, the app can
open but API requests report a configuration error. The URL is compiled into
the app, so pass the same define to build commands:

```powershell
flutter build apk --debug --dart-define=API_BASE_URL=https://your-api.example.com
```

Use the HTTPS URL reachable by the device. Physical devices cannot use
`127.0.0.1` to reach a backend on your development computer. For local
development, you may deliberately configure a reachable LAN URL, for example
`http://<your-computer-lan-address>:8000`; ensure the backend and network are
configured to accept that connection. Android's debug manifest permits HTTP
cleartext for development; do not assume HTTP works in release builds.
Do not put credentials or secrets in the URL or source code: Dart defines
are bundled into the application.

## What the app does

- The splash screen opens the Home/History shell. Home offers Busy, Emergency,
  Travel, Hospital and Broadcast modes, as well as contact memories and phone
  setup. Settings is currently unavailable.
- A mode opens a shared audience chooser, then a contact picker. The app asks the
  backend to generate a message using contact names and saved memories. Travel,
  Emergency and Hospital also attempt to include device context such as
  location and battery. The preview lets you edit or read the text aloud, open
  an SMS app with it, or schedule a reminder. Opening SMS is not sending it:
  the user must complete that action in the external app.
- Personalization stores notes about contacts on the device. History lets users
  manually add, view and delete transcript records locally; it does not
  automatically transcribe calls.
- Phone setup asks for Android's default dialer role (Android 10 or newer).
  Native Android code provides the incoming-call and SMS integration; other
  platforms should not be assumed to provide these features.

## Code map

| Path | Purpose |
| --- | --- |
| `lib/main.dart` | Initializes notifications and the app; installs the chat provider. |
| `lib/screens/` | UI and navigation. The five mode screens use `mode_screen.dart`; `contact_picker_screen.dart` and `preview_screen.dart` implement the message workflow. `main_shell.dart` switches Home and History. |
| `lib/models/` | Contact, memory and call-transcript data. |
| `lib/services/api_service.dart` | HTTP chat and message-generation requests. |
| `lib/services/contact_service.dart`, `memory_service.dart` | Device contacts and local contact memories. |
| `lib/services/call_history_service.dart` | Local transcript storage and an opt-in HTTP repository requiring an injected authenticated client. The normal UI uses local storage. |
| `lib/services/device_context_service.dart`, `notification_service.dart` | Battery/location context and scheduled reminders. |
| `lib/services/speech_service.dart`, `text_to_speech_service.dart` | Speech recognition helper and preview text-to-speech output. |
| `lib/providers/` | Chat state management. |
| `android/app/src/main/` | Android manifest and native call/SMS integration. Other platform directories contain Flutter platform projects. |
| `test/` | API, modes/memory, contact picker, dashboard and call-history unit/widget tests. |

The speech-recognition helper is not currently linked from Home.
`voice_command_screen.dart` is an empty placeholder, not a working
voice-command feature.

## Operational limits and privacy

The app does not currently provide a sign-in or bearer-token flow. The backend
keeps private endpoints disabled by default, so chat and message-generation
requests will not succeed against its default configuration. Do not work around
this by embedding the development token in the app.

The mobile app also does not upload call audio to the backend. Call-audio
processing requires an explicitly configured backend pipeline and is not
available in the default app/backend setup.

Contacts, location, notifications, exact alarms and the default phone role may
require user permission or system settings; availability varies by device and
platform. Location can be unavailable, in which case the preview warns the user.
Contact memories and manual transcripts use device-local shared preferences,
not a secure vault; protect the device and avoid storing sensitive information.
Message generation sends selected contact names, relevant memories and, for
some modes, device context to the configured backend. Review the backend's
privacy and deployment configuration before using real personal data.

Emergency mode generates a message; it is not an emergency service or a
guaranteed delivery mechanism. Use the appropriate local emergency service
directly when needed.

## Checks and builds

Run these commands from this directory:

```powershell
flutter analyze
flutter test
flutter build apk --debug
```

The last command checks a debug build without configuring the API; use the
`--dart-define` shown above for an APK intended to make requests. Tests use
Flutter's unit/widget runner and include fakes for device and HTTP behavior;
they do not replace testing permissions, SMS, calls and notifications on a
real Android device.
