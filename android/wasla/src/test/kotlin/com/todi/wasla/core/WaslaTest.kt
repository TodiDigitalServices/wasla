package com.todi.wasla.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WaslaTest {
    @Test
    fun registrationJsonMatchesServerShape() {
        assertEquals(
            """{"provider":"fcm","token":"abc:1"}""",
            WaslaRegistration(WaslaProvider.FCM, "abc:1").toJson(),
        )
        assertEquals(
            """{"provider":"hms","token":"a\"b"}""",
            WaslaRegistration(WaslaProvider.HMS, "a\"b").toJson(),
        )
    }

    @Test
    fun huaweiFamilyMatchesHuaweiAndHonorOnly() {
        assertTrue(ProviderDetector.huaweiFamily("HUAWEI", "HUAWEI"))
        assertTrue(ProviderDetector.huaweiFamily("HONOR", "HONOR"))
        assertTrue(ProviderDetector.huaweiFamily("Huawei", "honor"))
        assertFalse(ProviderDetector.huaweiFamily("Xiaomi", "Redmi"))
        assertFalse(ProviderDetector.huaweiFamily("samsung", "samsung"))
        assertFalse(ProviderDetector.huaweiFamily(null, null))
    }

    @Test
    fun hmsNotLinkedWithoutPushKit() {
        assertFalse(ProviderDetector.hmsLinked())
    }
}
