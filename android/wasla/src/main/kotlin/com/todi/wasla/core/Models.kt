package com.todi.wasla.core

/** The push channel used on this device. */
enum class WaslaProvider(val wire: String) {
    FCM("fcm"),
    HMS("hms"),
    NONE("none"),
}

/**
 * What to store on your server for this device. Send [toJson] as-is; the
 * Wasla server SDKs (Node, PHP) accept the same shape.
 */
data class WaslaRegistration(
    val provider: WaslaProvider,
    val token: String,
) {
    fun toJson(): String =
        """{"provider":"${provider.wire}","token":"${token.replace("\\", "\\\\").replace("\"", "\\\"")}"}"""
}

/** A received push message, or one the user tapped. */
data class WaslaMessage(
    val provider: WaslaProvider,
    val id: String? = null,
    val title: String? = null,
    val body: String? = null,
    val data: Map<String, String> = emptyMap(),
)

/** Receives push events. Every callback runs on the main thread. */
interface WaslaListener {
    /** The token changed. Send the new registration to your server. */
    fun onToken(registration: WaslaRegistration) {}

    /** A message arrived while the app is running. */
    fun onMessage(message: WaslaMessage) {}

    /** The user tapped a notification and the app was already running. */
    fun onOpened(message: WaslaMessage) {}
}
