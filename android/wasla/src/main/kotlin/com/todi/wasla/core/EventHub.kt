package com.todi.wasla.core

import android.os.Handler
import android.os.Looper

/**
 * Hands native events to the app's [WaslaListener] on the main thread.
 * Events that arrive before a listener is set are kept and replayed.
 */
internal object EventHub {
    private val main = Handler(Looper.getMainLooper())
    private val pending = mutableListOf<(WaslaListener) -> Unit>()
    private var listener: WaslaListener? = null

    fun setListener(value: WaslaListener?) = main.post {
        listener = value
        if (value != null) {
            val queued = pending.toList()
            pending.clear()
            queued.forEach { deliver(value, it) }
        }
    }

    fun token(registration: WaslaRegistration) = emit { it.onToken(registration) }

    fun message(message: WaslaMessage) = emit { it.onMessage(message) }

    fun opened(message: WaslaMessage) = emit { it.onOpened(message) }

    private fun emit(event: (WaslaListener) -> Unit) = main.post {
        val current = listener
        if (current == null) {
            if (pending.size < MAX_PENDING) pending.add(event)
        } else {
            deliver(current, event)
        }
    }

    private fun deliver(target: WaslaListener, event: (WaslaListener) -> Unit) {
        runCatching { event(target) }
    }

    private const val MAX_PENDING = 50
}
