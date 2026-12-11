package com.todi.wasla.core

import android.Manifest
import android.app.Activity
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/**
 * Wasla for native Android apps: one API for FCM (Google devices) and
 * Huawei Push Kit (Huawei and Honor devices without Google services).
 *
 * ```kotlin
 * Wasla.setListener(object : WaslaListener { ... })
 * val registration = Wasla.init(context)   // send registration?.toJson() to your server
 * ```
 */
object Wasla {
    private const val PERMISSION_REQUEST = 0x5A1A
    private const val HANDLED = "com.todi.wasla.handled"
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

    /** Which push channel this device would use right now. */
    @JvmStatic
    fun detectProvider(context: Context): WaslaProvider = ProviderDetector.detect(context.applicationContext)

    /**
     * Gets this device's push token from the right provider. Returns null when
     * the device has neither usable Google services nor Huawei Push Kit.
     * Does not ask for the notification permission: see [requestPermission].
     */
    suspend fun init(context: Context): WaslaRegistration? {
        val app = context.applicationContext
        return when (ProviderDetector.detect(app)) {
            WaslaProvider.FCM -> WaslaRegistration(WaslaProvider.FCM, FcmSupport.token())
            WaslaProvider.HMS -> WaslaRegistration(WaslaProvider.HMS, HmsSupport.token(app))
            WaslaProvider.NONE -> null
        }
    }

    /** Callback form of [init] for Java and callback-style code. Runs [callback] on the main thread. */
    @JvmStatic
    fun init(context: Context, callback: WaslaCallback<WaslaRegistration?>) {
        scope.launch {
            runCatching { init(context) }
                .onSuccess { callback.onResult(it, null) }
                .onFailure { callback.onResult(null, it) }
        }
    }

    /** Receives token changes, foreground messages and taps. Events before this call are replayed. */
    @JvmStatic
    fun setListener(listener: WaslaListener?) {
        EventHub.setListener(listener)
    }

    /** True when the app may show notifications. */
    @JvmStatic
    fun hasPermission(context: Context): Boolean {
        if (Build.VERSION.SDK_INT >= 33 &&
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            return false
        }
        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        return manager.areNotificationsEnabled()
    }

    /**
     * Shows the system prompt on Android 13+ when needed. The answer comes to
     * the activity's onRequestPermissionsResult; check [hasPermission] after.
     */
    @JvmStatic
    fun requestPermission(activity: Activity) {
        if (Build.VERSION.SDK_INT >= 33 && !hasPermission(activity)) {
            activity.requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), PERMISSION_REQUEST)
        }
    }

    /**
     * The notification the user tapped to launch the app, if any.
     * Call it from the launcher activity's onCreate.
     */
    @JvmStatic
    fun initialMessage(activity: Activity): WaslaMessage? = parseTap(activity.intent)

    /**
     * Call from the activity's onNewIntent. A tap while the app runs is sent to
     * [WaslaListener.onOpened] and also returned.
     */
    @JvmStatic
    fun handleNewIntent(intent: Intent?): WaslaMessage? = parseTap(intent)?.also { EventHub.opened(it) }

    /** Removes this device's token, for example on sign-out. */
    suspend fun deleteToken(context: Context) {
        val app = context.applicationContext
        when (ProviderDetector.detect(app)) {
            WaslaProvider.FCM -> FcmSupport.deleteToken()
            WaslaProvider.HMS -> HmsSupport.deleteToken(app)
            WaslaProvider.NONE -> Unit
        }
    }

    /**
     * When the user taps a notification, FCM and HMS launch the app with the
     * message's data as intent extras. Returns null for ordinary launches and
     * for intents already handled.
     */
    internal fun parseTap(intent: Intent?): WaslaMessage? {
        val extras = intent?.extras ?: return null
        if (extras.getBoolean(HANDLED)) return null
        val message = when {
            extras.containsKey("google.message_id") -> WaslaMessage(
                provider = WaslaProvider.FCM,
                id = extras.getString("google.message_id"),
                data = dataFrom(extras),
            )
            extras.containsKey("_push_msgid") -> WaslaMessage(
                provider = WaslaProvider.HMS,
                id = extras.get("_push_msgid")?.toString(),
                data = dataFrom(extras),
            )
            else -> return null
        }
        intent.putExtra(HANDLED, true)
        return message
    }

    private val RESERVED_PREFIXES = listOf("google.", "gcm.", "_push_", "com.todi.wasla.")
    private val RESERVED_KEYS = setOf("from", "collapse_key", "message_type")

    @Suppress("DEPRECATION")
    private fun dataFrom(extras: Bundle): Map<String, String> =
        extras.keySet()
            .filter { key -> key !in RESERVED_KEYS && RESERVED_PREFIXES.none { key.startsWith(it) } }
            .mapNotNull { key -> extras.get(key)?.toString()?.let { key to it } }
            .toMap()
}

/** Result callback for Java callers. */
fun interface WaslaCallback<T> {
    fun onResult(value: T, error: Throwable?)
}
