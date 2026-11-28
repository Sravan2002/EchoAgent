package com.example.mobile_app

import android.Manifest
import android.app.Activity
import android.app.PendingIntent
import android.app.role.RoleManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.telecom.TelecomManager
import android.telephony.SmsManager
import android.util.Log
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.util.concurrent.atomic.AtomicInteger

class MainActivity : FlutterActivity() {

    companion object {
        private const val SMS_CHANNEL = "echoagent/sms"
        private const val CALL_CHANNEL = "echoagent/call"
        private const val ROLE_REQUEST_CODE = 1001
        private const val CALL_PERMISSION_REQUEST_CODE = 1002
        private const val SMS_PERMISSION_REQUEST_CODE = 1003

        private const val SMS_LOG_TAG = "EchoAgentSms"
        private const val SMS_SENT_ACTION = "com.example.mobile_app.ACTION_SMS_SENT"
        private const val EXTRA_RECIPIENT_INDEX = "echoagent.recipient_index"
        private const val SMS_SEND_TIMEOUT_MS = 15000L

        // Optional leading +, then 3-20 digits, * or #.
        private val PHONE_PATTERN = Regex("^\\+?[0-9*#]{3,20}$")
    }

    private var pendingDialerRoleResult: MethodChannel.Result? = null
    private var callChannel: MethodChannel? = null
    private var pendingDialNumber: String? = null
    private var pendingCallNumber: String? = null
    private var pendingCallResult: MethodChannel.Result? = null
    private var pendingSmsNumbers: List<String>? = null
    private var pendingSmsMessage: String? = null
    private var pendingSmsResult: MethodChannel.Result? = null
    private var smsSendInProgress = false
    private val smsSessionCounter = AtomicInteger(0)

    override fun configureFlutterEngine(
        flutterEngine: FlutterEngine
    ) {
        super.configureFlutterEngine(flutterEngine)

        // ============================================================
        // SMS CHANNEL
        // ============================================================

        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            SMS_CHANNEL
        ).setMethodCallHandler { call, result ->

            when (call.method) {

                "sendSms" -> {

                    val phoneNumbers =
                        call.argument<List<String>>("phoneNumbers")
                            ?.map(String::trim)
                            ?.filter(String::isNotEmpty)
                            ?: listOfNotNull(
                                call.argument<String>("phoneNumber")
                                    ?.trim()
                                    ?.takeIf(String::isNotEmpty)
                            )

                    val message =
                        call.argument<String>("message")

                    if (phoneNumbers.isEmpty()) {
                        result.error(
                            "INVALID_PHONE",
                            "No valid phone numbers were provided.",
                            null
                        )
                        return@setMethodCallHandler
                    }

                    if (message.isNullOrBlank()) {
                        result.error(
                            "INVALID_MESSAGE",
                            "Message is empty.",
                            null
                        )
                        return@setMethodCallHandler
                    }

                    requestSendSms(phoneNumbers, message, result)
                }

                else -> {
                    result.notImplemented()
                }
            }
        }

        // ============================================================
        // CALL / DEFAULT DIALER CHANNEL
        // ============================================================

        val channel = MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            CALL_CHANNEL
        )
        callChannel = channel

        channel.setMethodCallHandler { call, result ->

            when (call.method) {

                "requestDefaultDialer" -> {

                    if (
                        Build.VERSION.SDK_INT >=
                        Build.VERSION_CODES.Q
                    ) {

                        val roleManager =
                            getSystemService(
                                RoleManager::class.java
                            )

                        if (
                            roleManager != null &&
                            roleManager.isRoleAvailable(
                                RoleManager.ROLE_DIALER
                            )
                        ) {

                            if (
                                roleManager.isRoleHeld(
                                    RoleManager.ROLE_DIALER
                                )
                            ) {

                                result.success(true)

                            } else {

                                if (pendingDialerRoleResult != null) {
                                    result.error(
                                        "ROLE_REQUEST_PENDING",
                                        "A default dialer request is already in progress.",
                                        null
                                    )
                                    return@setMethodCallHandler
                                }

                                pendingDialerRoleResult = result
                                val intent =
                                    roleManager
                                        .createRequestRoleIntent(
                                            RoleManager.ROLE_DIALER
                                        )

                                try {
                                    startActivityForResult(
                                        intent,
                                        ROLE_REQUEST_CODE
                                    )
                                } catch (error: Exception) {
                                    pendingDialerRoleResult = null
                                    result.error(
                                        "ROLE_REQUEST_FAILED",
                                        "Unable to open the default dialer request.",
                                        error.message
                                    )
                                }
                            }

                        } else {

                            result.error(
                                "ROLE_UNAVAILABLE",
                                "Dialer role is not available on this device.",
                                null
                            )
                        }

                    } else {

                        result.error(
                            "UNSUPPORTED_ANDROID",
                            "Default dialer role requires Android 10 or newer.",
                            null
                        )
                    }
                }

                "isDefaultDialer" -> {

                    if (
                        Build.VERSION.SDK_INT >=
                        Build.VERSION_CODES.Q
                    ) {

                        val roleManager =
                            getSystemService(
                                RoleManager::class.java
                            )

                        result.success(
                            roleManager?.isRoleHeld(
                                RoleManager.ROLE_DIALER
                            ) == true
                        )

                    } else {

                        result.success(false)
                    }
                }

                "placeCall" -> {
                    handlePlaceCall(call.argument<String>("number"), result)
                }

                "consumePendingDialNumber" -> {
                    val number = pendingDialNumber
                    pendingDialNumber = null
                    result.success(number)
                }

                "drainCallEvents" -> {
                    result.success(CallEventBridge.drain())
                }

                else -> {
                    result.notImplemented()
                }
            }

        }

        // Push call events live; Dart also polls drainCallEvents, so a
        // missed push is never lost.
        CallEventBridge.liveListener = { event ->
            try {
                callChannel?.invokeMethod("onCallEvent", event)
            } catch (e: Exception) {
                // Engine not attached; the event stays queued for polling.
            }
        }
    }

    override fun cleanUpFlutterEngine(
        flutterEngine: FlutterEngine
    ) {
        CallEventBridge.liveListener = null
        callChannel = null
        super.cleanUpFlutterEngine(flutterEngine)
    }

    // ============================================================
    // DIAL INTENTS
    // ============================================================

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        if (savedInstanceState == null) {
            captureDialNumber(intent)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        captureDialNumber(intent)
    }

    private fun captureDialNumber(intent: Intent?) {
        if (intent == null) {
            return
        }

        val action = intent.action
        if (action != Intent.ACTION_DIAL && action != Intent.ACTION_VIEW) {
            return
        }

        val uri = intent.data ?: return
        if (!"tel".equals(uri.scheme, ignoreCase = true)) {
            return
        }

        // Drop tel: URI parameters such as ";phone-context=..." or "?x=y".
        val raw = uri.schemeSpecificPart
            ?.substringBefore(';')
            ?.substringBefore('?')
            ?: return

        normalizeNumber(raw)?.let { pendingDialNumber = it }
    }

    // ============================================================
    // OUTGOING CALLS
    // ============================================================

    // Returns a dialable number (optional leading +, then digits, * or #),
    // or null if the input is not a plausible phone number.
    private fun normalizeNumber(raw: String?): String? {
        val cleaned = raw
            ?.trim()
            ?.replace(Regex("[\\s().-]"), "")
            ?: return null

        return cleaned.takeIf { PHONE_PATTERN.matches(it) }
    }

    private fun isDefaultDialerApp(): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            getSystemService(RoleManager::class.java)
                ?.isRoleHeld(RoleManager.ROLE_DIALER) == true
        } else {
            val telecom =
                getSystemService(Context.TELECOM_SERVICE) as? TelecomManager
            telecom?.defaultDialerPackage == packageName
        }
    }

    private fun handlePlaceCall(
        rawNumber: String?,
        result: MethodChannel.Result
    ) {
        val number = normalizeNumber(rawNumber)

        if (number == null) {
            result.error(
                "invalid_number",
                "The phone number is not valid.",
                null
            )
            return
        }

        if (!isDefaultDialerApp()) {
            result.error(
                "not_default_dialer",
                "EchoAgent must be the default phone app to place calls.",
                null
            )
            return
        }

        if (
            checkSelfPermission(Manifest.permission.CALL_PHONE) ==
            PackageManager.PERMISSION_GRANTED
        ) {
            placeCallNow(number, result)
            return
        }

        if (pendingCallResult != null) {
            result.error(
                "place_call_failed",
                "A call request is already waiting for permission.",
                null
            )
            return
        }

        pendingCallNumber = number
        pendingCallResult = result

        try {
            requestPermissions(
                arrayOf(Manifest.permission.CALL_PHONE),
                CALL_PERMISSION_REQUEST_CODE
            )
        } catch (e: Exception) {
            pendingCallNumber = null
            pendingCallResult = null
            result.error(
                "permission_denied",
                "Unable to request the call permission.",
                null
            )
        }
    }

    private fun placeCallNow(
        number: String,
        result: MethodChannel.Result
    ) {
        try {
            val telecom =
                getSystemService(Context.TELECOM_SERVICE) as? TelecomManager

            if (telecom == null) {
                result.error(
                    "place_call_failed",
                    "Telecom service is unavailable.",
                    null
                )
                return
            }

            telecom.placeCall(
                Uri.fromParts("tel", number, null),
                Bundle()
            )

            result.success(true)

        } catch (e: SecurityException) {
            result.error(
                "permission_denied",
                "Permission to place calls was denied.",
                null
            )
        } catch (e: Exception) {
            result.error(
                "place_call_failed",
                "Unable to place the call.",
                e.javaClass.simpleName
            )
        }
    }

    // ============================================================
    // REAL SMS SENDING
    // ============================================================

    // Requests SEND_SMS at runtime if needed, then sends via SmsManager.
    // Falls back to opening the SMS app if permission cannot be obtained.
    private fun requestSendSms(
        phoneNumbers: List<String>,
        message: String,
        result: MethodChannel.Result
    ) {
        if (
            checkSelfPermission(Manifest.permission.SEND_SMS) ==
            PackageManager.PERMISSION_GRANTED
        ) {
            sendSmsNow(phoneNumbers, message, result)
            return
        }

        if (pendingSmsResult != null) {
            result.error(
                "SMS_PERMISSION_PENDING",
                "A SEND_SMS permission request is already in progress.",
                null
            )
            return
        }

        pendingSmsNumbers = phoneNumbers
        pendingSmsMessage = message
        pendingSmsResult = result

        try {
            requestPermissions(
                arrayOf(Manifest.permission.SEND_SMS),
                SMS_PERMISSION_REQUEST_CODE
            )
        } catch (e: Exception) {
            pendingSmsNumbers = null
            pendingSmsMessage = null
            pendingSmsResult = null
            openSmsAppFallback(
                phoneNumbers,
                message,
                result,
                "permission_request_failed"
            )
        }
    }

    // Maps a sent-intent result code to a coarse, non-sensitive reason string.
    private fun smsErrorReason(resultCode: Int): String {
        return when (resultCode) {
            SmsManager.RESULT_ERROR_NO_SERVICE -> "no_service"
            SmsManager.RESULT_ERROR_RADIO_OFF -> "radio_off"
            SmsManager.RESULT_ERROR_NULL_PDU -> "null_pdu"
            SmsManager.RESULT_ERROR_GENERIC_FAILURE -> "generic_failure"
            SmsManager.RESULT_ERROR_LIMIT_EXCEEDED -> "limit_exceeded"
            SmsManager.RESULT_ERROR_FDN_CHECK_FAILURE -> "fdn_check_failure"
            SmsManager.RESULT_ERROR_SHORT_CODE_NOT_ALLOWED -> "short_code_not_allowed"
            SmsManager.RESULT_ERROR_SHORT_CODE_NEVER_ALLOWED -> "short_code_never_allowed"
            else -> "error_code_$resultCode"
        }
    }

    // Sends to every recipient via SmsManager, aggregating per-recipient
    // sent-status from PendingIntent broadcasts, bounded by a timeout.
    // Never logs phone numbers or message content - only counts/outcomes.
    private fun sendSmsNow(
        phoneNumbers: List<String>,
        message: String,
        result: MethodChannel.Result
    ) {
        if (smsSendInProgress) {
            result.error(
                "SMS_SEND_IN_PROGRESS",
                "An SMS send is already in progress.",
                null
            )
            return
        }

        val smsManager: SmsManager? = try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                getSystemService(SmsManager::class.java)
            } else {
                @Suppress("DEPRECATION")
                SmsManager.getDefault()
            }
        } catch (e: Exception) {
            null
        }

        if (smsManager == null) {
            openSmsAppFallback(
                phoneNumbers,
                message,
                result,
                "sms_manager_unavailable"
            )
            return
        }

        smsSendInProgress = true

        val recipientCount = phoneNumbers.size
        val statuses = arrayOfNulls<String>(recipientCount)
        val reasons = arrayOfNulls<String?>(recipientCount)
        val partsRemaining = IntArray(recipientCount)
        val recipientFailed = BooleanArray(recipientCount)
        val remainingRecipients = AtomicInteger(recipientCount)
        val completed = AtomicInteger(0)

        val sessionId = smsSessionCounter.incrementAndGet()
        val action = "$SMS_SENT_ACTION.$sessionId"
        val mainHandler = Handler(Looper.getMainLooper())

        var receiver: BroadcastReceiver? = null

        fun finish() {
            // Only the first caller runs completion; later callbacks
            // (duplicate broadcasts or a race with the timeout) are ignored.
            if (completed.getAndIncrement() != 0) {
                return
            }

            smsSendInProgress = false
            mainHandler.removeCallbacksAndMessages(null)

            receiver?.let {
                try {
                    unregisterReceiver(it)
                } catch (e: Exception) {
                    // Already unregistered; nothing to clean up.
                }
            }

            val resultsList = phoneNumbers.mapIndexed { index, number ->
                mapOf(
                    "phoneNumber" to number,
                    "status" to (statuses[index] ?: "unknown"),
                    "reason" to reasons[index]
                )
            }

            val sentCount = statuses.count { it == "sent" }
            Log.i(
                SMS_LOG_TAG,
                "SMS send finished: $sentCount/$recipientCount sent."
            )

            result.success(
                mapOf(
                    "openedExternally" to false,
                    "results" to resultsList
                )
            )
        }

        receiver = object : BroadcastReceiver() {
            override fun onReceive(context: Context, intent: Intent) {
                val recipientIndex = intent.getIntExtra(
                    EXTRA_RECIPIENT_INDEX,
                    -1
                )

                if (recipientIndex < 0 || recipientIndex >= recipientCount) {
                    return
                }

                partsRemaining[recipientIndex] -= 1

                if (resultCode != Activity.RESULT_OK) {
                    recipientFailed[recipientIndex] = true
                    statuses[recipientIndex] = "failed"
                    if (reasons[recipientIndex] == null) {
                        reasons[recipientIndex] = smsErrorReason(resultCode)
                    }
                } else if (!recipientFailed[recipientIndex]) {
                    statuses[recipientIndex] = "sent"
                }

                if (partsRemaining[recipientIndex] <= 0) {
                    if (remainingRecipients.decrementAndGet() == 0) {
                        finish()
                    }
                }
            }
        }

        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                registerReceiver(
                    receiver,
                    IntentFilter(action),
                    Context.RECEIVER_NOT_EXPORTED
                )
            } else {
                registerReceiver(receiver, IntentFilter(action))
            }
        } catch (e: Exception) {
            smsSendInProgress = false
            openSmsAppFallback(
                phoneNumbers,
                message,
                result,
                "receiver_registration_failed"
            )
            return
        }

        mainHandler.postDelayed({ finish() }, SMS_SEND_TIMEOUT_MS)

        val pendingIntentFlags =
            PendingIntent.FLAG_UPDATE_CURRENT or
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                    PendingIntent.FLAG_IMMUTABLE
                } else {
                    0
                }

        for (index in phoneNumbers.indices) {
            val number = phoneNumbers[index]

            try {
                val parts = smsManager.divideMessage(message)
                val partCount = if (parts.isEmpty()) 1 else parts.size
                partsRemaining[index] = partCount

                val sentIntents = ArrayList<PendingIntent>(partCount)
                for (partIndex in 0 until partCount) {
                    val sentIntent = Intent(action).apply {
                        setPackage(packageName)
                        putExtra(EXTRA_RECIPIENT_INDEX, index)
                    }

                    sentIntents.add(
                        PendingIntent.getBroadcast(
                            this,
                            sessionId * 1000 + index * 10 + partIndex,
                            sentIntent,
                            pendingIntentFlags
                        )
                    )
                }

                if (parts.size <= 1) {
                    smsManager.sendTextMessage(
                        number,
                        null,
                        message,
                        sentIntents.firstOrNull(),
                        null
                    )
                } else {
                    smsManager.sendMultipartTextMessage(
                        number,
                        null,
                        parts,
                        sentIntents,
                        null
                    )
                }
            } catch (e: Exception) {
                partsRemaining[index] = 0
                recipientFailed[index] = true
                statuses[index] = "failed"
                reasons[index] = "dispatch_error"

                if (remainingRecipients.decrementAndGet() == 0) {
                    finish()
                }
            }
        }
    }

    // Opens the SMS app via ACTION_SENDTO so the user can still send
    // manually when real sending is unavailable or denied.
    private fun openSmsAppFallback(
        phoneNumbers: List<String>,
        message: String,
        result: MethodChannel.Result,
        reason: String
    ) {
        try {
            val smsIntent = Intent(
                Intent.ACTION_SENDTO
            ).apply {

                data = Uri.parse(
                    "smsto:${phoneNumbers.joinToString(";") { Uri.encode(it) }}"
                )

                putExtra(
                    "sms_body",
                    message
                )
                putExtra(
                    Intent.EXTRA_TEXT,
                    message
                )
            }

            startActivity(smsIntent)

            Log.i(
                SMS_LOG_TAG,
                "Opened external SMS app as fallback ($reason) for " +
                    "${phoneNumbers.size} recipient(s)."
            )

            result.success(
                mapOf(
                    "openedExternally" to true,
                    "fallbackReason" to reason,
                    "results" to emptyList<Map<String, Any?>>()
                )
            )

        } catch (e: Exception) {

            result.error(
                "SMS_ERROR",
                "Unable to open SMS application.",
                e.message
            )
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(
            requestCode,
            permissions,
            grantResults
        )

        if (requestCode == SMS_PERMISSION_REQUEST_CODE) {
            val smsResult = pendingSmsResult
            val numbers = pendingSmsNumbers
            val smsMessage = pendingSmsMessage
            pendingSmsResult = null
            pendingSmsNumbers = null
            pendingSmsMessage = null

            if (smsResult == null || numbers == null || smsMessage == null) {
                return
            }

            val smsGranted =
                grantResults.isNotEmpty() &&
                    grantResults[0] == PackageManager.PERMISSION_GRANTED

            if (smsGranted) {
                sendSmsNow(numbers, smsMessage, smsResult)
            } else {
                openSmsAppFallback(
                    numbers,
                    smsMessage,
                    smsResult,
                    "permission_denied"
                )
            }
            return
        }

        if (requestCode != CALL_PERMISSION_REQUEST_CODE) {
            return
        }

        val result = pendingCallResult ?: return
        val number = pendingCallNumber
        pendingCallResult = null
        pendingCallNumber = null

        val granted =
            grantResults.isNotEmpty() &&
                grantResults[0] == PackageManager.PERMISSION_GRANTED

        if (granted && number != null) {
            placeCallNow(number, result)
        } else {
            result.error(
                "permission_denied",
                "Permission to place calls was denied.",
                null
            )
        }
    }

    @Deprecated("Deprecated in Android")
    override fun onActivityResult(
        requestCode: Int,
        resultCode: Int,
        data: Intent?
    ) {
        super.onActivityResult(requestCode, resultCode, data)

        if (requestCode != ROLE_REQUEST_CODE) {
            return
        }

        val result = pendingDialerRoleResult ?: return
        pendingDialerRoleResult = null
        result.success(
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                getSystemService(RoleManager::class.java)
                    ?.isRoleHeld(RoleManager.ROLE_DIALER) == true
            } else {
                false
            }
        )
    }
}