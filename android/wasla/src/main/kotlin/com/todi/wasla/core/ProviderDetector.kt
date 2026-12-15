package com.todi.wasla.core

import android.content.Context
import android.os.Build
import com.google.android.gms.common.ConnectionResult
import com.google.android.gms.common.GoogleApiAvailability
import com.google.firebase.FirebaseApp

/**
 * Picks the push channel for this device.
 *
 * 1. Google Play services usable and Firebase configured -> FCM.
 * 2. Otherwise, a Huawei or Honor device with HMS Core and the Push Kit library in the app -> HMS.
 * 3. Otherwise -> NONE.
 *
 * The manufacturer check stops non-Huawei phones with a sideloaded HMS Core
 * from being treated as Huawei. Re-evaluated on every call; nothing is cached.
 */
internal object ProviderDetector {
    fun detect(context: Context): WaslaProvider = choose(
        google = { googleUsable(context) && firebaseConfigured(context) },
        huawei = { huaweiFamily(Build.MANUFACTURER, Build.BRAND) && hmsLinked() && HmsSupport.isAvailable(context) },
    )

    /**
     * The decision itself, without Android. Google wins when both channels work,
     * and the Huawei check does not run at all on a device where Google works.
     */
    fun choose(google: () -> Boolean, huawei: () -> Boolean): WaslaProvider = when {
        google() -> WaslaProvider.FCM
        huawei() -> WaslaProvider.HMS
        else -> WaslaProvider.NONE
    }

    fun googleUsable(context: Context): Boolean = try {
        when (GoogleApiAvailability.getInstance().isGooglePlayServicesAvailable(context)) {
            ConnectionResult.SUCCESS,
            ConnectionResult.SERVICE_UPDATING,
            ConnectionResult.SERVICE_VERSION_UPDATE_REQUIRED -> true
            else -> false
        }
    } catch (_: Throwable) {
        false
    }

    private fun firebaseConfigured(context: Context): Boolean = try {
        FirebaseApp.getApps(context).isNotEmpty() || FirebaseApp.initializeApp(context) != null
    } catch (_: Throwable) {
        false
    }

    /** True when the app ships com.huawei.hms:push. Kept here so no Huawei class loads without it. */
    fun hmsLinked(): Boolean = try {
        Class.forName("com.huawei.hms.push.HmsMessageService")
        Class.forName("com.huawei.hms.api.HuaweiApiAvailability")
        true
    } catch (_: Throwable) {
        false
    }

    fun huaweiFamily(manufacturer: String?, brand: String?): Boolean {
        val values = listOf(manufacturer.orEmpty().lowercase(), brand.orEmpty().lowercase())
        return values.any { it.contains("huawei") || it.contains("honor") }
    }
}
