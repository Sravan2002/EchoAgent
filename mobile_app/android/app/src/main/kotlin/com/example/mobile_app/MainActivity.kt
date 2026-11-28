package com.example.mobile_app

import android.app.role.RoleManager
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {

    companion object {
        private const val SMS_CHANNEL = "echoagent/sms"
        private const val CALL_CHANNEL = "echoagent/call"
        private const val ROLE_REQUEST_CODE = 1001
    }

    private var pendingDialerRoleResult: MethodChannel.Result? = null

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

                        result.success(true)

                    } catch (e: Exception) {

                        result.error(
                            "SMS_ERROR",
                            "Unable to open SMS application.",
                            e.message
                        )
                    }
                }

                else -> {
                    result.notImplemented()
                }
            }
        }

        // ============================================================
        // CALL / DEFAULT DIALER CHANNEL
        // ============================================================

        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            CALL_CHANNEL
        ).setMethodCallHandler { call, result ->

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

                else -> {
                    result.notImplemented()
                }
            }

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