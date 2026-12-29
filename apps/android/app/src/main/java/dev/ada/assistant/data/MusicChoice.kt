package dev.ada.assistant.data

internal val fixtureChoices=listOf(
    LocalTrack("demo0","First sample","ADA fixture"),
    LocalTrack("demo1","Second sample","ADA fixture")
)

internal fun localSearch(query:String?)=fixtureChoices.singleOrNull{it.title==query}

internal data class MusicPick(val track:LocalTrack,val reason:String){
    val query get()=track.title
    override fun toString()="MusicPick(redacted)"
}

internal class MusicChoice {
    private val excluded=mutableSetOf<String>()
    fun reject(pick:MusicPick){excluded.add(pick.track.id)}
    fun select(request:String,favorite:String?,recent:List<String>):MusicPick?{
        if(request !in listOf("calm","focus","workout"))return null
        val remaining=fixtureChoices.filter{it.id !in excluded}
        val preferred=remaining.firstOrNull{it.id==favorite}
        if(preferred!=null)return MusicPick(preferred,"Your preferred sample for this request.")
        val prior=remaining.maxByOrNull{t->recent.count{it==t.id}}
        if(prior!=null && prior.id in recent)return MusicPick(prior,"Frequently represented in the local sample you selected.")
        val index=if(request=="workout")1 else 0
        val option=remaining.firstOrNull{it==fixtureChoices[index]}
        if(option!=null)return MusicPick(option,"Your $request request matches this invented category.")
        return remaining.firstOrNull()?.let{MusicPick(it,"A different local option.")}
    }
}