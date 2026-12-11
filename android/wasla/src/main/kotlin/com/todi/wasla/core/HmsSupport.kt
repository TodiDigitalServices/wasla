package com.todi.wasla.core

import android.content.Context
import android.content.pm.PackageManager
import com.huawei.hms.aaid.HmsInstanceId
import com.huawei.hms.api.ConnectionResult
import com.huawei.hms.api.HuaweiApiAvailability
import com.huawei.hms.push.HmsMessageService
import com.huawei.hms.push.RemoteMessage
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Everything that touches Huawei classes lives here and is only called after
 * [ProviderDetector.hmsLinked] confirms the app includes com.huawei.hms:push.
 */
internal object HmsSupport {
    private const val HMS_TOKEN_SCOPE = "HCM"
    private const val APP_ID_META = "com.huawei.hms.client.appid"

    @Volatile
    internal var awaitingToken: CompletableDeferred<String>? = null

    fun isAvailable(context: Context): Boolean = try {
        HuaweiApiAvailability.getInstance().isHuaweiMobileServicesAvailable(context) == ConnectionResult.SUCCESS
    } catch (_: Throwable) {
        false
    }

    /**
     * The AppGallery Connect app id, read from the manifest meta-data the agcp
     * plugin writes ("appid=123456"), or that the app adds by hand.
     */
    fun appId(context: Context): String {
        val info = context.packageManager.getApplicationInfo(context.packageName, PackageManager.GET_META_DATA)
        val raw = info.metaData?.get(APP_ID_META)?.toString()
            ?: throw IllegalStateException(
                "wasla: Huawei app id missing. Add <meta-data android:name=\"$APP_ID_META\" " +
                    "android:value=\"appid=YOUR_APP_ID\"/> to AndroidManifest.xml or apply the agconnect plugin.",
            )
        return raw.removePrefix("appid=")
    }

    /**
     * Older EMUI versions return an empty token and deliver it later through
     * onNewToken, so wait for that when needed.
     */
    suspend fun token(context: Context): String {
        val deferred = CompletableDeferred<String>()
        awaitingToken = deferred
        try {
            val direct = withContext(Dispatchers.IO) {
                HmsInstanceId.getInstance(context).getToken(appId(context), HMS_TOKEN_SCOPE)
            }
            if (!direct.isNullOrEmpty()) return direct
            return withTimeoutOrNull(20_000) { deferred.await() }
                ?: throw IllegalStateException("wasla: Huawei Push Kit did not return a token in 20s")
        } finally {
            awaitingToken = null
        }
    }

    suspend fun deleteToken(context: Context) = withContext(Dispatchers.IO) {
        HmsInstanceId.getInstance(context).deleteToken(appId(context), HMS_TOKEN_SCOPE)
    }
}

/** Receives Huawei Push Kit messages and token updates and forwards them to the app. */
class WaslaHmsService : HmsMessageService() {
    override fun onNewToken(token: String?) {
        if (token.isNullOrEmpty()) return
        HmsSupport.awaitingToken?.complete(token)
        EventHub.token(WaslaRegistration(WaslaProvider.HMS, token))
    }

    override fun onMessageReceived(message: RemoteMessage?) {
        if (message == null) return
        EventHub.message(
            WaslaMessage(
                provider = WaslaProvider.HMS,
                id = message.messageId,
                title = message.notification?.title,
                body = message.notification?.body,
                data = message.dataOfMap?.toMap() ?: emptyMap(),
            ),
        )
    }
}
