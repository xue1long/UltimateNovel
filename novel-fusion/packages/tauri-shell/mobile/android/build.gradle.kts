// build.gradle.kts — Android entry stub for the novel-fusion Tauri 2
// mobile companion (V2.3 task N).
//
// Real builds are produced by:
//   1. `npm install @capacitor/core @capacitor/android`
//   2. `npx cap add android`
//   3. `npx cap copy android`
//   4. `./gradlew assembleRelease` from `android/`.
// This stub is intentionally inert on non-Android hosts (Gradle
// requires the Android SDK + JDK 17) but documents every coordinate
// the real `app/build.gradle` will need so the V2.3 manifest can be
// audited before invoking `cap add android`.
//
// References:
//   - https://capacitorjs.com/docs/android
//   - https://developer.android.com/build/shrink-code

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "studio.skill.evolution.novel_fusion"
    compileSdk = 34
    defaultConfig {
        applicationId = "studio.skill.evolution.novel_fusion"
        minSdk = 26
        targetSdk = 34
        versionCode = 1
        versionName = "0.2.0-frame"
        // Capacitor 5 requires AGP 8.1+ and Gradle 8.1+ — see
        // docs/deployment.md Path I for the toolchain matrix.
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    buildTypes {
        getByName("release") {
            isMinifyEnabled = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    // Capacitor core — wired by `npx cap add android`. V2.3 declares
    // the same versions the docs/deployment.md Path I compatibility
    // matrix documents.
    implementation("com.capacitorjs:core:5.7.2")

    // Firebase Cloud Messaging — V2.3 task N uses FCM for the Android
    // push channel (mirror of iOS APNs).
    implementation(platform("com.google.firebase:firebase-bom:33.1.2"))
    implementation("com.google.firebase:firebase-messaging")

    // AndroidX BiometricPrompt — backs the `@capacitor/biometric`
    // plugin on Android (the iOS side uses LAContext).
    implementation("androidx.biometric:biometric:1.2.0-alpha05")

    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test.ext:junit:1.1.5")
    androidTestImplementation("androidx.test.espresso:espresso-core:3.5.1")
}
