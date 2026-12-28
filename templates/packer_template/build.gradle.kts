import com.android.build.gradle.internal.api.ApkVariantOutputImpl
import com.github.megatronking.stringfog.plugin.StringFogExtension
import groovy.xml.XmlParser

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.google.services)
    id("stringfog")
    id("class-res-guard")
}

classResGuard  {
    //Class的前缀名称,固定前缀配单个,随机前缀配置需要随机的前缀数组["Large","SuperT"]
    classPrefixName = arrayOf("ResGuardName")
}

configure<StringFogExtension> {
    // 必要：加解密库的实现类路径，需和上面配置的加解密算法库一致。
    implementation = "com.github.megatronking.stringfog.xor.StringFogImpl"
    // 可选：加密开关，默认开启。
    enable = true
    // 可选：指定需加密的代码包路径，可配置多个，未指定将默认全部加密。
    // fogPackages = arrayOf("com.xxx.xxx")
    kg = com.github.megatronking.stringfog.plugin.kg.RandomKeyGenerator()
    // base64或者bytes
    mode = com.github.megatronking.stringfog.plugin.StringFogMode.bytes
}

android {

    signingConfigs {
        create("release") {
            storeFile = file("com.jahfs.wolfie.stack.jks")
            storePassword = "123456qs"
            keyAlias = "key0"
            keyPassword = "123456qs"
        }
    }

    namespace = "com.jahfs.wolfie.stack"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.jahfs.wolfie.stack"
        minSdk = 29
        targetSdk = 36
        versionCode = 121
        versionName = "1.1.21"
        multiDexEnabled = true
        ndk {
            abiFilters.add("armeabi-v7a")
            abiFilters.add("arm64-v8a")
        }
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    android {
        // 修复核心：显式处理XmlParser的节点类型，适配KTS强类型
        val baseFileNameTemplate: String = runCatching {
            val xmlParser = XmlParser()
            val rootNode = xmlParser.parse(file("src/main/res/values/strings.xml"))
            // 遍历所有<string>节点，显式转换属性类型（解决接收器不匹配）
            rootNode.children().filterIsInstance<groovy.util.Node>()
                .first { node ->
                    val attrName = node.attribute("name") as? String
                    attrName == "app_name"
                }
                .text().trim() // 提取app_name的文本内容
        }.getOrDefault("") // 解析失败兜底


        applicationVariants.configureEach {
            //配置apk
            outputs.configureEach {
                this as com.android.build.gradle.internal.api.ApkVariantOutputImpl
                val apkName = baseFileNameTemplate.replace(" ", "")
                val versionNameSafe = versionName ?: "unknown"
                val signingStatus = if (signingConfig != null) "signed" else "unsigned"
                val fileName = "$apkName-vc${versionCode}-v${versionNameSafe}-${name}-${signingStatus}.apk"
                setOutputFileName(fileName)
            }
        }

    }


	    buildTypes {
        debug {
            signingConfig = signingConfigs.getByName("release")
            applicationIdSuffix = ""
            isDebuggable = true
        }
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro"
            )
            signingConfig = signingConfigs.getByName("release")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }

}

dependencies {
    implementation(fileTree(mapOf("dir" to "libs", "include" to listOf("*.jar", "*.aar"))))

    implementation ("androidx.appcompat:appcompat:1.7.0")
    implementation ("androidx.webkit:webkit:1.12.1")
    implementation ("androidx.core:core-splashscreen:1.0.1")
    implementation ("com.github.megatronking.stringfog:xor:5.0.0")

    //广告sdk依赖开始

















        //依赖的网络请求、json解析库，必接
    implementation("com.google.code.gson:gson:2.8.6")
    implementation("com.squareup.okhttp3:okhttp:4.10.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.localbroadcastmanager:localbroadcastmanager:1.1.0")

    //---------------------TOPON------------------
    //TU (Necessary)
    api("com.thinkup.sdk:core-tpn:6.6.22.4")

    //Androidx (Necessary)
    api("androidx.appcompat:appcompat:1.6.1")
    api("androidx.browser:browser:1.4.0")

    //Fyber
    api("com.thinkup.sdk:adapter-tpn-fyber:8.4.7.1.0")
    api("com.fyber:marketplace-sdk:8.4.7")
    api("com.google.android.gms:play-services-basement:18.9.0")
    api("com.google.android.gms:play-services-ads-identifier:18.0.1")

    //Bigo
    api("com.thinkup.sdk:adapter-tpn-bigo:6.0.0.1.0")
    api("com.bigossp:bigo-ads:6.0.0")

    //Mintegral
    api("com.thinkup.sdk:adapter-tpn-mintegral:17.1.71.1.0")
    api("com.mbridge.msdk.oversea:mbridge_android_sdk:17.1.71")
    api("androidx.recyclerview:recyclerview:1.1.0")

    //AppLovin
    api("com.thinkup.sdk:adapter-tpn-applovin:13.6.3.1.0")
    api("com.applovin:applovin-sdk:13.6.3")

    //Admob
    api("com.thinkup.sdk:adapter-tpn-admob:25.4.0.1.1")
    api("com.google.android.gms:play-services-ads:25.4.0")

    //Facebook
    api("com.thinkup.sdk:adapter-tpn-facebook:6.21.0.1.1")
    //api("com.facebook.android:audience-network-sdk:6.21.0")
    api("androidx.annotation:annotation:1.0.0")

    //Moloco
    api("com.thinkup.sdk:adapter-tpn-moloco:4.11.1.1.0")
    api("com.moloco.sdk:moloco-sdk:4.11.1")

    //UnityAds
    api("com.thinkup.sdk:adapter-tpn-unityads:4.20.0.1.0")
    api("com.unity3d.ads:unity-ads:4.20.0")

    //Ironsource
    api("com.thinkup.sdk:adapter-tpn-ironsource:9.2.0.1.3")
    api("com.unity3d.ads-mediation:mediation-sdk:9.2.0")
    api("com.google.android.gms:play-services-appset:16.0.2")
    api("com.google.android.gms:play-services-ads-identifier:18.0.1")
    api("com.google.android.gms:play-services-basement:18.1.0")

    //TU Adx SDK(Necessary)
    api("com.thinkup.sdk:adapter-tpn-agt:6.5.81.1.0")
    api("com.aggregatortech.sdk:agt-ovsdk:6.5.81")

    //Bidmachine
    api("com.thinkup.sdk:adapter-tpn-bidmachine:3.7.1.1.0")
    api("io.bidmachine:ads:3.7.1")

    //-----------------------pangle--------------------
    implementation("com.pangle.global:pag-sdk-m:8.1.6.3")
    implementation("com.pangle.global:unity-adapter:4.16.0.2")
    implementation("com.pangle.global:ironsource-adapter:8.10.0.2")
    implementation("com.pangle.global:mintegral-adapter:16.9.91.1")
    implementation("com.pangle.global:chartboost-adapter:9.8.3.2")
    implementation("com.pangle.global:bigo-adapter:5.5.1.1")

    implementation("androidx.annotation:annotation:1.0.0")
    implementation("com.google.code.gson:gson:2.8.6")

    //-----------------------firebase--------------------
    implementation(platform("com.google.firebase:firebase-bom:32.7.2"))
    implementation("com.google.firebase:firebase-messaging:23.4.0")
    implementation("com.google.firebase:firebase-analytics")
    implementation("androidx.multidex:multidex:2.0.1")
    implementation("io.protostuff:protostuff-core:1.8.0")
    implementation("io.protostuff:protostuff-runtime:1.8.0")

    //-----------------------adjust--------------------
    implementation("com.adjust.sdk:adjust-android:5.5.0")
    implementation("com.android.installreferrer:installreferrer:2.2")

    //adSurge
    implementation("com.adsurge.sdk:adn-sdk:1.9.1")




















    //广告sdk依赖结束

}