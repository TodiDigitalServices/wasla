package com.todi.wasla.core

import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import kotlinx.coroutines.tasks.await

internal object FcmSupport {
    suspend fun token(): String = FirebaseMessaging.getInstance().token.await()

    suspend fun deleteToken() {
        FirebaseMessaging.getInstance().deleteToken().await()
    }
}

/** Receives FCM messages and token updates. Registered by the library's manifest. */
class WaslaFcmService : FirebaseMessagingService() {
    override fun onNewToken(token: String) {
        EventHub.token(WaslaRegistration(WaslaProvider.FCM, token))
    }

    override fun onMessageReceived(message: RemoteMessage) {
        EventHub.message(
            WaslaMessage(
                provider = WaslaProvider.FCM,
                id = message.messageId,
                title = message.notification?.title,
                body = message.notification?.body,
                data = message.data.toMap(),
            ),
        )
    }
}
