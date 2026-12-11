package com.todi.wasla

import android.os.Handler
import android.os.Looper
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

/**
 * Delivers native events (new token, message, notification tap) to Dart.
 * Events that arrive before the Flutter engine attaches are kept and replayed.
 */
internal object EventHub {
    private val main = Handler(Looper.getMainLooper())
    private val pending = mutableListOf<suspend (WaslaFlutterApi) -> Unit>()
    private var api: WaslaFlutterApi? = null

    fun attach(flutterApi: WaslaFlutterApi) = main.post {
        api = flutterApi
        val queued = pending.toList()
        pending.clear()
        queued.forEach { deliver(flutterApi, it) }
    }

    fun detach() = main.post { api = null }

    fun token(registration: RegistrationData) = emit { it.onToken(registration) }

    fun message(message: MessageData) = emit { it.onMessage(message) }

    fun opened(message: MessageData) = emit { it.onOpened(message) }

    private fun emit(event: suspend (WaslaFlutterApi) -> Unit) = main.post {
        val current = api
        if (current == null) {
            if (pending.size < MAX_PENDING) pending.add(event)
        } else {
            deliver(current, event)
        }
    }

    private fun deliver(target: WaslaFlutterApi, event: suspend (WaslaFlutterApi) -> Unit) {
        CoroutineScope(Dispatchers.Main).launch { runCatching { event(target) } }
    }

    private const val MAX_PENDING = 50
}
