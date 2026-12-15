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

    @Test
    fun googleWinsWhenBothChannelsWork() {
        assertEquals(WaslaProvider.FCM, ProviderDetector.choose(google = { true }, huawei = { true }))
        assertEquals(WaslaProvider.FCM, ProviderDetector.choose(google = { true }, huawei = { false }))
    }

    @Test
    fun huaweiIsUsedOnlyWithoutGoogle() {
        assertEquals(WaslaProvider.HMS, ProviderDetector.choose(google = { false }, huawei = { true }))
    }

    @Test
    fun noChannelGivesNone() {
        assertEquals(WaslaProvider.NONE, ProviderDetector.choose(google = { false }, huawei = { false }))
    }

    @Test
    fun huaweiCheckDoesNotRunWhenGoogleWorks() {
        var huaweiChecked = false
        ProviderDetector.choose(google = { true }, huawei = { huaweiChecked = true; true })
        assertFalse(huaweiChecked)
    }

    @Test
    fun huaweiFamilyIgnoresCaseAndSurroundingText() {
        assertTrue(ProviderDetector.huaweiFamily("Huawei Technologies Co., Ltd.", null))
        assertTrue(ProviderDetector.huaweiFamily(null, "Honor"))
        assertFalse(ProviderDetector.huaweiFamily("", ""))
        assertFalse(ProviderDetector.huaweiFamily("Google", "google"))
    }
}
