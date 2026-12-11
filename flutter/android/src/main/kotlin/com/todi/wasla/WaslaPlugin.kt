package com.todi.wasla

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import io.flutter.embedding.engine.plugins.FlutterPlugin
import io.flutter.embedding.engine.plugins.activity.ActivityAware
import io.flutter.embedding.engine.plugins.activity.ActivityPluginBinding
import io.flutter.plugin.common.PluginRegistry
import kotlinx.coroutines.CompletableDeferred

class WaslaPlugin :
    FlutterPlugin,
    ActivityAware,
    PluginRegistry.NewIntentListener,
    PluginRegistry.RequestPermissionsResultListener,
    WaslaHostApi {

    private lateinit var context: Context
    private var activity: Activity? = null
    private var activityBinding: ActivityPluginBinding? = null
    private var initialMessage: MessageData? = null
    private var permissionResult: CompletableDeferred<Boolean>? = null
    private var flutterApi: WaslaFlutterApi? = null

    /** Dart has registered its handlers once it calls us, so queued events can flow. */
    private fun markDartReady() {
        flutterApi?.let { EventHub.attach(it) }
        flutterApi = null
    }

    // FlutterPlugin

    override fun onAttachedToEngine(binding: FlutterPlugin.FlutterPluginBinding) {
        context = binding.applicationContext
        WaslaHostApi.setUp(binding.binaryMessenger, this)
        flutterApi = WaslaFlutterApi(binding.binaryMessenger)
    }

    override fun onDetachedFromEngine(binding: FlutterPlugin.FlutterPluginBinding) {
        WaslaHostApi.setUp(binding.binaryMessenger, null)
        EventHub.detach()
    }

    // ActivityAware

    override fun onAttachedToActivity(binding: ActivityPluginBinding) {
        attachActivity(binding)
        initialMessage = parseTap(binding.activity.intent)
    }

    override fun onReattachedToActivityForConfigChanges(binding: ActivityPluginBinding) = attachActivity(binding)

    override fun onDetachedFromActivityForConfigChanges() = detachActivity()

    override fun onDetachedFromActivity() = detachActivity()

    private fun attachActivity(binding: ActivityPluginBinding) {
        activity = binding.activity
        activityBinding = binding
        binding.addOnNewIntentListener(this)
        binding.addRequestPermissionsResultListener(this)
    }

    private fun detachActivity() {
        activityBinding?.removeOnNewIntentListener(this)
        activityBinding?.removeRequestPermissionsResultListener(this)
        activityBinding = null
        activity = null
    }

    override fun onNewIntent(intent: Intent): Boolean {
        val tapped = parseTap(intent) ?: return false
        EventHub.opened(tapped)
        return false
    }

    // WaslaHostApi

    override fun detectProvider(): PushProvider {
        markDartReady()
        return ProviderDetector.detect(context)
    }

    override suspend fun initialize(options: InitOptions): RegistrationData? {
        markDartReady()
        if (options.requestPermission) requestPermission()
        return when (ProviderDetector.detect(context)) {
            PushProvider.FCM -> RegistrationData(PushProvider.FCM, FcmSupport.token())
            PushProvider.HMS -> RegistrationData(PushProvider.HMS, HmsSupport.token(context))
            else -> null
        }
    }

    override suspend fun requestPermission(): PermissionState {
        if (Build.VERSION.SDK_INT < 33) {
            return if (notificationsEnabled()) PermissionState.GRANTED else PermissionState.DENIED
        }
        if (context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) {
            return PermissionState.GRANTED
        }
        val current = activity ?: return PermissionState.NOT_DETERMINED
        val result = CompletableDeferred<Boolean>()
        permissionResult = result
        current.requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), PERMISSION_REQUEST)
        return if (result.await()) PermissionState.GRANTED else PermissionState.DENIED
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray): Boolean {
        if (requestCode != PERMISSION_REQUEST) return false
        permissionResult?.complete(grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED)
        permissionResult = null
        return true
    }

    override fun takeInitialMessage(): MessageData? {
        markDartReady()
        return initialMessage.also { initialMessage = null }
    }

    override suspend fun deleteToken() {
        when (ProviderDetector.detect(context)) {
            PushProvider.FCM -> FcmSupport.deleteToken()
            PushProvider.HMS -> HmsSupport.deleteToken(context)
            else -> Unit
        }
    }

    private fun notificationsEnabled(): Boolean {
        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as android.app.NotificationManager
        return manager.areNotificationsEnabled()
    }

    companion object {
        private const val PERMISSION_REQUEST = 0x5A1A
        private const val HANDLED = "com.todi.wasla.handled"

        /**
         * When the user taps a notification, FCM and HMS launch the app with the
         * message's data as intent extras. Returns null for ordinary launches.
         */
        internal fun parseTap(intent: Intent?): MessageData? {
            val extras = intent?.extras ?: return null
            if (extras.getBoolean(HANDLED)) return null
            val message = when {
                extras.containsKey("google.message_id") -> MessageData(
                    provider = PushProvider.FCM,
                    id = extras.getString("google.message_id"),
                    data = dataFrom(extras),
                )
                extras.containsKey("_push_msgid") -> MessageData(
                    provider = PushProvider.HMS,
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

        private fun dataFrom(extras: Bundle): Map<String, String> =
            extras.keySet()
                .filter { key -> key !in RESERVED_KEYS && RESERVED_PREFIXES.none { key.startsWith(it) } }
                .mapNotNull { key -> extras.get(key)?.toString()?.let { key to it } }
                .toMap()
    }
}
