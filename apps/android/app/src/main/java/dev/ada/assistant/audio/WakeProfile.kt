package dev.ada.assistant.audio

import android.content.Context
import dev.ada.assistant.BuildConfig
import java.io.File

/**
 * [Tuned] is the ordinary detector. It replaced [Baseline], which missed about a third of clear
 * synthetic phrases and most phrases followed directly by a question. The validation arms change
 * one Baseline parameter each, are process-local and are never auto-promoted.
 */
enum class WakeProfile(val label:String,val tokens:String,val blanks:Int,val threshold:Float) {
    Tuned("Everyday · four blanks, 0.25", "▁HE LL O ▁A D A",4,.25f),
    Baseline("Original · eight blanks", "▁HE LL O ▁A D A",8,.5f),
    Short("Short pause · two blanks", "▁HE LL O ▁A D A",2,.5f),
    Sensitive("Lower threshold · 0.35", "▁HE LL O ▁A D A",8,.35f),
    Pronunciation("Alternate pronunciation", "▁HE LL O ▁A Y D A",8,.5f);

    val keyword get()="$tokens :1.8 #$threshold @HELLO_ADA"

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
        @Volatile private var choice=ordinary
        fun allowed(name:String,debug:Boolean,app:String)=
            if(debug && app.startsWith("dev.ada.validation.")) entries.find { it.name==name } ?: ordinary else ordinary
        fun selected(context:Context)=allowed(choice.name,BuildConfig.DEBUG,context.packageName)
        fun choose(context:Context,profile:WakeProfile):WakeProfile {
            if(WakeAuthority.listener()==null) choice=allowed(profile.name,BuildConfig.DEBUG,context.packageName)
            return selected(context)
        }
        fun reset(){ choice=ordinary }
    }
}