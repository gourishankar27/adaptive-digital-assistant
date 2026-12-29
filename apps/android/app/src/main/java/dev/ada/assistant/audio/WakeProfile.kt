package dev.ada.assistant.audio

import android.content.Context
import dev.ada.assistant.BuildConfig
import java.io.File

/** One changed detector parameter per validation arm. Process-local and never auto-promoted. */
enum class WakeProfile(val label:String,val tokens:String,val blanks:Int,val threshold:Float) {
    Baseline("Original · eight blanks", "▁HE LL O ▁A D A",8,.5f),
    Short("Short pause · two blanks", "▁HE LL O ▁A D A",2,.5f),
    Sensitive("Lower threshold · 0.35", "▁HE LL O ▁A D A",8,.35f),
    Pronunciation("Alternate pronunciation", "▁HE LL O ▁A Y D A",8,.5f);

    val keyword get()="$tokens :1.8 #$threshold @HELLO_ADA"

    fun <T> withFile(context:Context,baseline:String,make:(String)->T):T {
        if(this==Baseline) return make(baseline)
        check(allowed(name,BuildConfig.DEBUG,context.packageName)==this)
        val path=File.createTempFile("validation-wake-", ".txt",context.cacheDir)
        return try {
            path.writeText(keyword+"\n",Charsets.UTF_8)
            make(path.absolutePath)
        } finally { path.delete() }
    }

    companion object {
        @Volatile private var choice: WakeProfile? = null
        fun allowed(name:String,debug:Boolean,app:String)=
            if(debug && app.startsWith("dev.ada.validation.")) entries.find { it.name==name } ?: Baseline else Baseline
        // A comparative trial in the side-by-side preview only. No change to installed apps.
        internal fun initial(debug:Boolean, app:String) =
            if (debug && app=="dev.ada.validation.studio.debug") Short else Baseline
        fun selected(context:Context)=allowed(
            (choice ?: initial(BuildConfig.DEBUG,context.packageName)).name,BuildConfig.DEBUG,context.packageName)
        fun choose(context:Context,profile:WakeProfile):WakeProfile {
            if(WakeAuthority.listener()==null) choice=allowed(profile.name,BuildConfig.DEBUG,context.packageName)
            return selected(context)
        }
        fun reset(){ choice=null }
    }
}
