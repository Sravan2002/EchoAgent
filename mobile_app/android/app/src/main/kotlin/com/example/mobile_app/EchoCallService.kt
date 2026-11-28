package com.example.mobile_app

import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.telecom.Call
import android.telecom.DisconnectCause
import android.telecom.InCallService
import android.util.Log
import java.util.UUID

class EchoCallService : InCallService() {

    companion object {
        private const val TAG = "ECHO_CALL"
        private const val RELAUNCH_DELAY_MS = 300L

        private const val RANK_EXCLUDED = -1
        private const val RANK_RINGING = 0
        private const val RANK_DIALING = 1
        private const val RANK_ACTIVE = 2
        private const val RANK_HOLDING = 3
    }

    private class TrackedCall(
        val id: String,
        val direction: String,
        val number: String?,
        val startedAtMillis: Long,
        val callback: Call.Callback
    ) {
        var state: String = "dialing"
        var answeredAtMillis: Long? = null
        var cause: DisconnectCause? = null
    }

    // All Telecom callbacks arrive on the main thread, so no locking is needed.
    private val tracked = LinkedHashMap<Call, TrackedCall>()
    private var displayed: Call? = null
    private val mainHandler = Handler(Looper.getMainLooper())

    override fun onCallAdded(call: Call) {
        super.onCallAdded(call)

        Log.d(TAG, "CALL ADDED state=${call.state} total=${tracked.size + 1}")

        val callback = object : Call.Callback() {
            override fun onStateChanged(call: Call, state: Int) {
                super.onStateChanged(call, state)
                handleStateChanged(call, state)
            }

            override fun onDetailsChanged(call: Call, details: Call.Details) {
                super.onDetailsChanged(call, details)
                val cause = details.disconnectCause
                if (cause != null) {
                    tracked[call]?.cause = cause
                }
            }
        }

        val t = TrackedCall(
            id = UUID.randomUUID().toString(),
            direction = resolveDirection(call),
            number = call.details?.handle?.schemeSpecificPart
                ?.takeIf { it.isNotBlank() },
            startedAtMillis = System.currentTimeMillis(),
            callback = callback
        )

        tracked[call] = t
        call.registerCallback(callback)

        stateName(call.state)?.let { t.state = it }
        if (t.state == "active") {
            t.answeredAtMillis = t.startedAtMillis
        }
        emit(t, endedAtMillis = null, cause = null)

        syncUi(call, null)

        // Surface the UI for a new ringing/outgoing call that is now the
        // most relevant one.
        if (displayed === call) {
            val r = rank(call.state)
            if (r == RANK_RINGING || r == RANK_DIALING) {
                launchUi()
            }
        }
    }

    override fun onCallRemoved(call: Call) {
        super.onCallRemoved(call)

        Log.d(TAG, "CALL REMOVED remaining=${tracked.size - 1}")

        val t = tracked.remove(call)

        if (t != null) {
            try {
                call.unregisterCallback(t.callback)
            } catch (e: Exception) {
                Log.w(TAG, "Could not unregister call callback", e)
            }

            val cause = call.details?.disconnectCause
            if (cause != null) {
                t.cause = cause
            }

            t.state = "ended"
            emit(
                t,
                endedAtMillis = System.currentTimeMillis(),
                cause = classifyCause(t)
            )
        }

        if (tracked.isEmpty()) {
            mainHandler.removeCallbacksAndMessages(null)
            displayed = null
            IncomingCallActivity.clearCall()
            return
        }

        syncUi(null, null)
    }

    override fun onDestroy() {
        mainHandler.removeCallbacksAndMessages(null)

        for ((call, t) in tracked) {
            try {
                call.unregisterCallback(t.callback)
            } catch (e: Exception) {
                Log.w(TAG, "Could not unregister call callback", e)
            }
        }
        tracked.clear()
        displayed = null

        super.onDestroy()
    }

    // ============================================================
    // STATE
    // ============================================================

    private fun handleStateChanged(call: Call, state: Int) {
        val t = tracked[call] ?: return

        Log.d(TAG, "CALL STATE = $state")

        if (state == Call.STATE_DISCONNECTED) {
            val cause = call.details?.disconnectCause
            if (cause != null) {
                t.cause = cause
            }
        }

        // DISCONNECTING/DISCONNECTED map to null: 'ended' is emitted once,
        // when the call is removed.
        val name = stateName(state)
        if (name != null && name != t.state) {
            t.state = name
            if (name == "active" && t.answeredAtMillis == null) {
                t.answeredAtMillis = System.currentTimeMillis()
            }
            emit(t, endedAtMillis = null, cause = null)
        }

        syncUi(call, state)
    }

    private fun stateName(state: Int): String? = when (state) {
        Call.STATE_RINGING -> "ringing"
        Call.STATE_ACTIVE -> "active"
        Call.STATE_HOLDING -> "holding"
        Call.STATE_DISCONNECTING,
        Call.STATE_DISCONNECTED -> null
        else -> "dialing"
    }

    private fun rank(state: Int): Int = when (state) {
        Call.STATE_RINGING -> RANK_RINGING
        Call.STATE_ACTIVE -> RANK_ACTIVE
        Call.STATE_HOLDING -> RANK_HOLDING
        Call.STATE_DISCONNECTING,
        Call.STATE_DISCONNECTED -> RANK_EXCLUDED
        else -> RANK_DIALING
    }

    private fun resolveDirection(call: Call): String {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            when (call.details?.callDirection) {
                Call.Details.DIRECTION_INCOMING -> return "incoming"
                Call.Details.DIRECTION_OUTGOING -> return "outgoing"
            }
        }
        return if (call.state == Call.STATE_RINGING) "incoming" else "outgoing"
    }

    private fun classifyCause(t: TrackedCall): String {
        val label = when (t.cause?.code) {
            DisconnectCause.LOCAL,
            DisconnectCause.CANCELED -> "local"
            DisconnectCause.REMOTE -> "remote"
            DisconnectCause.MISSED -> "missed"
            DisconnectCause.REJECTED -> "rejected"
            DisconnectCause.BUSY -> "busy"
            DisconnectCause.ERROR -> "error"
            else -> "unknown"
        }

        if (t.direction == "incoming" && t.answeredAtMillis == null) {
            // Declined by the user stays 'rejected'; any other unanswered
            // incoming end is a missed call.
            return when (label) {
                "local", "rejected" -> "rejected"
                "error" -> "error"
                else -> "missed"
            }
        }

        return label
    }

    private fun emit(t: TrackedCall, endedAtMillis: Long?, cause: String?) {
        CallEventBridge.emit(
            mapOf(
                "id" to t.id,
                "number" to t.number,
                "direction" to t.direction,
                "state" to t.state,
                "startedAtMillis" to t.startedAtMillis,
                "answeredAtMillis" to t.answeredAtMillis,
                "endedAtMillis" to endedAtMillis,
                "disconnectCause" to cause
            )
        )
    }

    // ============================================================
    // UI
    // ============================================================

    // Most relevant live call: ringing > dialing > active > holding; ties go
    // to the most recently added call.
    private fun pickBest(): Call? {
        var best: Call? = null
        var bestRank = Int.MAX_VALUE

        for (call in tracked.keys) {
            val r = rank(call.state)
            if (r == RANK_EXCLUDED) continue
            if (r <= bestRank) {
                best = call
                bestRank = r
            }
        }

        return best
    }

    private fun syncUi(changed: Call?, changedState: Int?) {
        val best = pickBest()

        if (best == null) {
            displayed = null
            // Only calls that are going away remain; let the UI close itself.
            if (changedState != null) {
                IncomingCallActivity.updateCallState(changedState)
            }
            return
        }

        val previous = displayed

        if (best !== previous) {
            displayed = best
            IncomingCallActivity.setCall(best)

            // The previously shown call is gone, so its UI may have closed;
            // bring the activity back for the call that is still live.
            val previousGone = previous != null &&
                (!tracked.containsKey(previous) ||
                    rank(previous.state) == RANK_EXCLUDED)
            if (previousGone) {
                mainHandler.postDelayed({
                    if (displayed === best && tracked.containsKey(best)) {
                        launchUi()
                    }
                }, RELAUNCH_DELAY_MS)
            }
        } else if (changed === best) {
            IncomingCallActivity.updateCallState(best.state)
        }
    }

    private fun launchUi() {
        try {
            val intent = Intent(this, IncomingCallActivity::class.java).apply {
                addFlags(
                    Intent.FLAG_ACTIVITY_NEW_TASK or
                        Intent.FLAG_ACTIVITY_CLEAR_TOP or
                        Intent.FLAG_ACTIVITY_SINGLE_TOP
                )
            }
            startActivity(intent)
            Log.d(TAG, "EchoAgent IncomingCallActivity launched")
        } catch (e: Exception) {
            Log.e(TAG, "Could not launch IncomingCallActivity", e)
        }
    }
}
