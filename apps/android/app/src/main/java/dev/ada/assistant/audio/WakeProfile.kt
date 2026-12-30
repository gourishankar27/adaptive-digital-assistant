package dev.ada.assistant.audio

import android.content.Context
import dev.ada.assistant.BuildConfig
import java.io.File

/**
 * [Tuned] is the ordinary detector. It replaced [Baseline], which missed about a third of clear
 * synthetic phrases and most phrases followed directly by a question. Single-parameter trials
 * are temporary. Only a deliberate Joined selection in ADA Preview survives a process restart.
 */
enum class WakeProfile(val label:String,val tokens:String,val blanks:Int,val threshold:Float) {
    Tuned("Everyday · four blanks, 0.25", "▁HE LL O ▁A D A",4,.25f),
    Baseline("Original · eight blanks", "▁HE LL O ▁A D A",8,.5f),
    Short("Short pause · two blanks", "▁HE LL O ▁A D A",2,.5f),
    Sensitive("Lower threshold · 0.35", "▁HE LL O ▁A D A",8,.35f),
    Pronunciation("Alternate pronunciation", "▁HE LL O ▁A Y D A",8,.5f),
    Joined("Joined pronunciation", "▁HE LL O Y D A",4,.18f);

    val keyword: String get() = if (this == Joined) {
        // Keep the ordinary spelling at its own threshold. The extra paths cover
        // sounds that the tokenizer joins across the word boundary.
        listOf(
            Tuned.keyword,
            "$tokens :2.25 #$threshold @HELLO_ADA",
            "▁HE LL O ▁HE AD A :2.25 #$threshold @HELLO_ADA",
        ).joinToString("\n")
    } else "$tokens :1.8 #$threshold @HELLO_ADA"

    fun <T> withFile(context:Context,baseline:String,make:(String)->T):T {
        if(this==Baseline) return make(baseline)
        check(allowed(name,BuildConfig.DEBUG,context.packageName)==this)
        val path=File.createTempFile("hello-ada-", ".txt",context.cacheDir)
        return try {
            path.writeText(keyword+"\n",Charsets.UTF_8)
            make(path.absolutePath)
        } finally { path.delete() }
    }

    companion object {
        val ordinary=Tuned
        private const val PREVIEW = "dev.ada.validation.studio.debug"
        @Volatile private var choice: WakeProfile? = null
        fun initial(joined: Boolean, debug: Boolean, app: String) =
            if (joined && debug && app == PREVIEW) Joined else ordinary
        fun allowed(name:String,debug:Boolean,app:String)=
            if(debug && app.startsWith("dev.ada.validation.")) entries.find { it.name==name } ?: ordinary else ordinary
        fun selected(context: Context): WakeProfile {
            val app = context.packageName
            choice?.let { return allowed(it.name, BuildConfig.DEBUG, app) }
            return initial(WakePreference(context).joined, BuildConfig.DEBUG, app)
        }
        fun chooseFromPanel(context: Context, profile: WakeProfile): WakeProfile {
            if (WakeAuthority.listener() != null) return selected(context)
            val result = choose(context, profile)
            if (BuildConfig.DEBUG && context.packageName == PREVIEW) {
                WakePreference(context).joined = result == Joined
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
