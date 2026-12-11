# Wasla compiles against Huawei Push Kit but apps may leave it out (Google Play-only builds).
-dontwarn com.huawei.**
-keep class com.todi.wasla.WaslaHmsService { *; }
-keep class com.todi.wasla.WaslaFcmService { *; }
