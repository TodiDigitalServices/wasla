package com.todi.wasla

import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import kotlinx.coroutines.tasks.await

internal object FcmSupport {
    @Suppress("DEPRECATION")
    suspend fun token(): String = FirebaseMessaging.getInstance().token.await()

    suspend fun deleteToken() {
        FirebaseMessaging.getInstance().deleteToken().await()
    }
}

/** Receives FCM messages and token updates and forwards them to Dart. */
class WaslaFcmService : FirebaseMessagingService() {
    override fun onNewToken(token: String) {
        EventHub.token(RegistrationData(PushProvider.FCM, token))
    }

    override fun onMessageReceived(message: RemoteMessage) {
        EventHub.message(
            MessageData(
                provider = PushProvider.FCM,
                id = message.messageId,
                title = message.notification?.title,
                body = message.notification?.body,
                data = message.data.toMap(),
            ),
        )
    }
}
