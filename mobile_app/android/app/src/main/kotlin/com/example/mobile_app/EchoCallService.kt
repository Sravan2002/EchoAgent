package com.example.mobile_app

import android.content.Intent
import android.telecom.Call
import android.telecom.InCallService
import android.util.Log

class EchoCallService : InCallService() {

    companion object {
        private const val TAG = "ECHO_CALL"
    }

    private var currentCall: Call? = null

    override fun onCallAdded(call: Call) {
        super.onCallAdded(call)

        currentCall = call

        Log.d(TAG, "================================")
        Log.d(TAG, "CALL ADDED")
        Log.d(TAG, "State: ${call.state}")
        Log.d(TAG, "================================")

        // Give the call to the Activity
        IncomingCallActivity.setCall(call)

        // Listen for call state changes
        call.registerCallback(object : Call.Callback() {

            override fun onStateChanged(
                call: Call,
                state: Int
            ) {
                super.onStateChanged(call, state)

                Log.d(
                    TAG,
                    "CALL STATE = $state"
                )

                IncomingCallActivity.updateCallState(state)
            }
        })

        /*
         * IMPORTANT:
         *
         * Launch the EchoAgent incoming UI only
         * while the call is actually ringing.
         */
        if (call.state == Call.STATE_RINGING) {

            try {

                val intent = Intent(
                    this,
                    IncomingCallActivity::class.java
                ).apply {

                    addFlags(
                        Intent.FLAG_ACTIVITY_NEW_TASK or
                        Intent.FLAG_ACTIVITY_CLEAR_TOP or
                        Intent.FLAG_ACTIVITY_SINGLE_TOP
                    )
                }

                startActivity(intent)

                Log.d(
                    TAG,
                    "EchoAgent IncomingCallActivity launched"
                )

            } catch (e: Exception) {

                Log.e(
                    TAG,
                    "Could not launch IncomingCallActivity",
                    e
                )
            }
        }
    }

    override fun onCallRemoved(call: Call) {

        super.onCallRemoved(call)

        Log.d(TAG, "CALL REMOVED")

        if (currentCall == call) {
            currentCall = null
        }

        IncomingCallActivity.clearCall()
    }
}