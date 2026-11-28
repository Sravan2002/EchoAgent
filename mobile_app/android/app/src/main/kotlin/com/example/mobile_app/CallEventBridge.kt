package com.example.mobile_app

import android.os.Handler
import android.os.Looper
import java.util.ArrayDeque

/**
 * Thread-safe, in-memory queue of call lifecycle events produced by
 * [EchoCallService] and consumed by Dart (poll via drain, or live via
 * [liveListener]). Holds metadata only - no audio, no transcripts.
 *
 * Event keys: id, number, direction, state, startedAtMillis,
 * answeredAtMillis, endedAtMillis, disconnectCause.
 */
object CallEventBridge {

    private const val MAX_EVENTS = 200

    private val lock = Any()
    private val queue = ArrayDeque<Map<String, Any?>>()
    private val mainHandler = Handler(Looper.getMainLooper())

    /** Invoked on the main thread for every emitted event. */
    @Volatile
    var liveListener: ((Map<String, Any?>) -> Unit)? = null

    fun emit(event: Map<String, Any?>) {
        val snapshot = HashMap(event)

        synchronized(lock) {
            while (queue.size >= MAX_EVENTS) {
                queue.pollFirst()
            }
            queue.addLast(snapshot)
        }

        val listener = liveListener ?: return
        mainHandler.post {
            try {
                listener(snapshot)
            } catch (e: Exception) {
                // Live delivery is best-effort; the event stays queued.
            }
        }
    }

    /** Returns and clears queued events, oldest first. */
    fun drain(): List<Map<String, Any?>> {
        synchronized(lock) {
            val events = ArrayList(queue)
            queue.clear()
            return events
        }
    }
}
