import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_timezone/flutter_timezone.dart';
import 'package:timezone/data/latest.dart' as tz;
import 'package:timezone/timezone.dart' as tz;

class NotificationService {
  NotificationService._();

  static final NotificationService instance = NotificationService._();

  final FlutterLocalNotificationsPlugin _notifications =
      FlutterLocalNotificationsPlugin();

  // ==========================================================
  // Initialize
  // ==========================================================

  Future<void> initialize() async {
    // Initialize timezone database
    tz.initializeTimeZones();

    // Get device timezone
    final timezoneInfo = await FlutterTimezone.getLocalTimezone();

    // TimezoneInfo in flutter_timezone 5.x exposes
    // the timezone through the 'name' property differently
    // depending on the platform implementation.
    final timezoneName = timezoneInfo.toString();

    try {
      tz.setLocalLocation(tz.getLocation(timezoneName));
    } catch (_) {
      // Fallback to UTC if device timezone cannot be resolved.
      tz.setLocalLocation(tz.getLocation('UTC'));
    }

    // Android initialization
    const androidSettings = AndroidInitializationSettings(
      '@mipmap/ic_launcher',
    );

    final initializationSettings = InitializationSettings(
      android: androidSettings,
    );

    await _notifications.initialize(settings: initializationSettings);

    await _requestPermissions();
  }

  // ==========================================================
  // Notification Permission
  // ==========================================================

  Future<void> _requestPermissions() async {
    final androidImplementation = _notifications
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >();

    if (androidImplementation != null) {
      await androidImplementation.requestNotificationsPermission();
    }
  }

  // ==========================================================
  // Schedule Reminder
  // ==========================================================

  Future<void> scheduleReminder({
    required int id,
    required String title,
    required String body,
    required Duration delay,
  }) async {
    final androidImplementation = _notifications
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >();

    if (androidImplementation != null &&
        await androidImplementation.canScheduleExactNotifications() != true) {
      await androidImplementation.requestExactAlarmsPermission();

      if (await androidImplementation.canScheduleExactNotifications() != true) {
        throw StateError(
          'Allow exact alarms for EchoAgent in Android Settings, then try again.',
        );
      }
    }

    final scheduledTime = tz.TZDateTime.now(tz.local).add(delay);

    const notificationDetails = NotificationDetails(
      android: AndroidNotificationDetails(
        'echoagent_reminders',
        'EchoAgent Reminders',
        channelDescription: 'Reminders created by EchoAgent',
        importance: Importance.high,
        priority: Priority.high,
      ),
    );

    await _notifications.zonedSchedule(
      id: id,
      title: title,
      body: body,
      scheduledDate: scheduledTime,
      notificationDetails: notificationDetails,
      androidScheduleMode: AndroidScheduleMode.exactAllowWhileIdle,
    );
  }

  // ==========================================================
  // Cancel Reminder
  // ==========================================================

  Future<void> cancelReminder(int id) async {
    await _notifications.cancel(id: id);
  }

  // ==========================================================
  // Cancel All Reminders
  // ==========================================================

  Future<void> cancelAllReminders() async {
    await _notifications.cancelAll();
  }
}
