package dev.ada.assistant.audio

import android.content.Context
import dev.ada.assistant.BuildConfig
import java.io.File

/**
 * [Tuned] is the ordinary detector. It replaced [Baseline], which missed about a third of clear
 * synthetic phrases and most phrases followed directly by a question. The regular app and
 * Preview remember an explicit Joined choice. Other profiles are temporary validation trials.
 */
enum class WakeProfile(val label:String,val tokens:String,val blanks:Int,val threshold:Float) {
    Tuned("Everyday · four blanks, 0.25", "▁HE LL O ▁A D A",4,.25f),
    Baseline("Original · eight blanks", "▁HE LL O ▁A D A",8,.5f),
    Short("Short pause · two blanks", "▁HE LL O ▁A D A",2,.5f),
    Sensitive("Lower threshold · 0.35", "▁HE LL O ▁A D A",8,.35f),
    Pronunciation("Alternate pronunciation", "▁HE LL O ▁A Y D A",8,.5f),
    Joined("Joined pronunciation", "▁HE LL O Y D A",4,.18f),
    Natural("Natural speech · staggered timing", Joined.tokens,4,.18f);

    val staggered get() = this == Natural

    val keyword: String get() = if (this == Joined || this == Natural) {
        val tag = if (staggered) JOINED_WAKE_TAG else "HELLO_ADA"
        listOf(
            Tuned.keyword,
            "$tokens :2.25 #$threshold @$tag",
            "▁HE LL O ▁HE AD A :2.25 #$threshold @$tag",
        ).joinToString("\n")
    } else "$tokens :1.8 #$threshold @HELLO_ADA"

    fun <T> withFile(context:Context,baseline:String,make:(String)->T):T {
        check(allowed(name,BuildConfig.DEBUG,context.packageName)==this)
        if(this==Baseline) return make(baseline)
        val path=File.createTempFile("hello-ada-", ".txt",context.cacheDir)
        return try {
            path.writeText(keyword+"\n",Charsets.UTF_8)
            make(path.absolutePath)
        } finally { path.delete() }
    }

    companion object {
        val ordinary=Tuned
        private const val PREVIEW = "dev.ada.validation.studio.debug"
        private const val APP = "dev.ada.assistant"
        @Volatile private var choice: WakeProfile? = null

        fun regularApp(debug: Boolean, app: String) = app == (if (debug) "$APP.debug" else APP)

        private fun pronunciation(debug: Boolean, app: String) = when {
            regularApp(debug, app) -> Natural
            debug && app == PREVIEW -> Joined
            else -> null
        }

        fun initial(joined: Boolean, debug: Boolean, app: String) =
            if (joined) pronunciation(debug, app) ?: ordinary else ordinary

        fun allowed(name: String, debug: Boolean, app: String) = when {
            debug && app.startsWith("dev.ada.validation.") -> entries.find { it.name == name } ?: ordinary
            name == Natural.name && regularApp(debug, app) -> Natural
            else -> ordinary
        }
        fun selected(context: Context): WakeProfile {
            val app = context.packageName
            choice?.let { return allowed(it.name, BuildConfig.DEBUG, app) }
            return initial(WakePreference(context).joined, BuildConfig.DEBUG, app)
        }
        fun chooseFromPanel(context: Context, profile: WakeProfile): WakeProfile {
            val preference = WakePreference(context)
            if (preference.enabled.value || WakeAuthority.listener() != null) return selected(context)
            val result = choose(context, profile)
            pronunciation(BuildConfig.DEBUG, context.packageName)?.let {
                preference.joined = result == it
            }
            return result
        }
        fun choose(context:Context,profile:WakeProfile):WakeProfile {
            if(WakeAuthority.listener()==null) choice=allowed(profile.name,BuildConfig.DEBUG,context.packageName)
            return selected(context)
        }
        fun reset(){ choice=null }
    }
}
