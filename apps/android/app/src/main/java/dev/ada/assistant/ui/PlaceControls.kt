package dev.ada.assistant.ui

import android.content.Context
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.os.SystemClock
import androidx.compose.foundation.layout.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private fun wifi(ctx:Context):Network?=runCatching{
    val cm=ctx.getSystemService(ConnectivityManager::class.java)?:return null
    cm.activeNetwork?.takeIf{cm.getNetworkCapabilities(it)?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)==true}
}.getOrNull()

private fun desk(ctx:Context)=ctx.getSystemService(android.app.UiModeManager::class.java)?.currentModeType==
    android.content.res.Configuration.UI_MODE_TYPE_DESK

internal class PlaceSession(
    val store:SessionStore,val owner:SessionIdentity,val epoch:Long,val tasks:CoroutineScope,
){
    var book by mutableStateOf<PlaceBook?>(null)
    var active by mutableStateOf<NamedPlace?>(null)
    var busy by mutableStateOf(false)
    var note by mutableStateOf("")
    var meeting by mutableStateOf(false)
    var workout by mutableStateOf(false)
    var arrival by mutableStateOf<UUID?>(null)
    var dismissed by mutableStateOf<UUID?>(null)
    var freshness by mutableLongStateOf(0L)
    fun prompt(m:ModeChoice):String?{
        val allowed=arrival!=null && dismissed!=arrival && !meeting && !busy && m.place_inbox &&
            evidence?.interrupted==false && SystemClock.elapsedRealtime()<minOf(freshness,end)
        return active?.prompt(allowed,workout)
    }
    var evidence by mutableStateOf<PlaceDecision?>(null)
    var dock by mutableStateOf<String?>(null)
    var network by mutableStateOf<Pair<Network,String>?>(null)
    private var inference=PlaceInference()
    private var end=0L
    private var generation=0L
    var clearDue=false
    fun leave(){
        clearDue=true
        active=null
        dismissed=null
        arrival=null
        workout=false
        freshness=0
        end=0
        evidence=null
        inference=PlaceInference()
        network=null
        dock=null
    }
    fun stop(){
        generation++
        leave()
        book=null
        note=""
        busy=false
        meeting=false
    }
    suspend fun load(){
        val g=generation
        busy=true
        val loaded=runCatching{store.places(owner,epoch)}
        if(g==generation){
            book=loaded.getOrNull()
            if(loaded.isFailure)note="Place storage unavailable."
            busy=false
        }
    }
    fun replace(next:PlaceBook?,arrive:NamedPlace?=null){
        if(busy)return
        val was=book
        val g=generation
        busy=true
        note=""
        leave()
        tasks.launch{
            val saved=runCatching{store.savePlaces(owner,epoch,was,next)}
            if(g==generation){
                if(saved.isSuccess){
                    book=next
                    active=arrive
                    arrival=arrive?.let{UUID.randomUUID()}
                    end=SystemClock.elapsedRealtime()+900000
                }else note="Change unconfirmed. Reopen and check."
                busy=false
            }
        }
    }
    fun finishItem(p:NamedPlace){
        val current=book?:return
        if(active!=p || p.items.isEmpty())return
        replace(current.copy(places=current.places.map{if(it==p)p.complete() else it}))
    }
    fun decide(ctx:Context,now:Long):PlaceDecision?{
        if(now>=end && active!=null)leave()
        val here=active?:return null
        val signals=mutableListOf(Clue("place",here.mode,now))
        val net=network
        if(net!=null){
            if(net.first==wifi(ctx))signals.add(Clue("network",net.second,now)) else network=null
        }
        dock?.let{if(desk(ctx))signals.add(Clue("proximity",it,now)) else dock=null}
        val interrupted=meeting || ctx.getSystemService(AudioManager::class.java)?.mode!=AudioManager.MODE_NORMAL
        return inference.sample(signals,now,interrupted).also{evidence=it}
    }
}

@Composable internal fun rememberPlaces(ctrl:ModeController,owner:AccountSummary,m:ModeChoice?,allowed:Boolean):PlaceSession?{
    val context=LocalContext.current.applicationContext
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    val tasks=rememberCoroutineScope()
    val latest by rememberUpdatedState(m)
    val places=remember(owner.server,owner.owner,m?.epoch,m?.scope_id,allowed){
        if(!allowed || m==null)null else PlaceSession(ctrl.store,SessionIdentity(owner.server,owner.owner),m.epoch,tasks)
    }
    LaunchedEffect(places,lifecycle){
        if(places!=null)lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED){
            try{
                places.load()
                var sentAt=0L
                var previous:PlaceDecision?=null
                while(true){
                    val now=SystemClock.elapsedRealtime()
                    val report=places.decide(context,now)
                    val mode=latest
                    val changed=previous?.mode!=report?.mode || previous?.interrupted!=report?.interrupted
                    if(mode!=null && (places.clearDue || report!=null && (changed || now-sentAt>=10000L))){
                        val visit=places.arrival
                        if(ctrl.signal(mode,report){
                            if(visit!=null && visit==places.arrival)places.freshness=now+18000
                        }){
                            previous=report
                            sentAt=now
                            places.clearDue=false
                        }
                    }
                    delay(1000)
                }
            }finally{places.stop()}
        }
    }
    return places
}

@Composable internal fun PlaceControls(v:PlaceSession){
    val ctx=LocalContext.current
    val book=v.book?:PlaceBook()
    var expanded by remember{mutableStateOf(false)}
    AdaActionRow(AdaIcon.Explore,"Places on this phone",v.active?.let{"Here now · "+it.label}?:"Tell ADA where you are, without GPS",{expanded=!expanded},
        status=if(book.enabled)"On" else "Off",tone=if(book.enabled)AdaTone.Success else AdaTone.Quiet)
    if(expanded){
        AdaHint("No GPS. Only the mode, strength and timing of signals go to ADA. A manual arrival lasts 15 minutes in this foreground session.")
        if(v.note.isNotBlank())AdaNotice(v.note)
        if(book.enabled)AdaTextButton({v.replace(book.copy(enabled=false))},enabled=!v.busy){Text("Turn off and leave")}
        else AdaButton({v.replace(book.copy(enabled=true))},Modifier.fillMaxWidth(),enabled=!v.busy){Text("Allow manual places on this phone")}
        if(book.enabled){
            AdaTextButton({v.replace(book.copy(history=!book.history,visits=emptyList()))},enabled=!v.busy){
                Text(if(book.history)"Stop and erase saved arrivals" else "Offer to keep the last 20 manual arrivals")
            }
            if(book.history)book.visits.takeLast(3).forEach{visit->
                AdaFact(book.places.firstOrNull{it.id==visit.id}?.label?:"",java.time.Instant.ofEpochMilli(visit.at).toString())
            }
            val here=v.active
            if(here!=null)AdaCard("Here now · "+here.label,(v.evidence?.count?:0).toString()+" signals. Auto needs agreement for a minute.",AdaIcon.Explore,highlighted=true){
                if(here.kind=="gym")AdaToggle(v.workout,"I started a workout",{v.workout=it})
                AdaToggle(v.meeting,"Meeting or company · stay quiet",{v.meeting=it})
                if(here.mode!="public"){
                    if(desk(ctx))AdaTextButton({v.dock=if(v.dock==null)here.mode else null}){
                        Text(if(v.dock==null)"Use this desk dock for "+here.mode else "Forget desk dock")
                    }
                    AdaHint("Confirm this Wi-Fi independently for this session only. No network name is saved.")
                    AdaTextButton({
                        val net=wifi(ctx)
                        if(v.network!=null)v.network=null
                        else if(net!=null)v.network=net to here.mode else v.note="No active Wi-Fi. Auto stays quiet."
                    }){Text(if(v.network==null)"Use current Wi-Fi for "+here.mode else "Forget current network")}
                }
                AdaOutlinedButton(v::leave){Text("Leave and clear current signals")}
            }
            var editing by remember(book){mutableStateOf<NamedPlace?>(null)}
            book.places.forEach{p->
                AdaCard(p.label,p.kind.replaceFirstChar{it.uppercase()},AdaIcon.Explore){
                    AdaActions{
                        AdaOutlinedButton({v.replace(book,p)},enabled=!v.busy){Text("Here now · no history")}
                        if(book.history)AdaOutlinedButton({v.replace(book.visit(p.id,System.currentTimeMillis()),p)},enabled=!v.busy){Text("Here now · save this arrival")}
                        AdaTextButton({editing=p},enabled=!v.busy){Text("Edit "+p.label)}
                        AdaTextButton({v.replace(book.remove(p.id))},enabled=!v.busy){Text("Delete "+p.label+" and its saved arrivals")}
                    }
                }
            }
            if(book.places.size<20 || editing!=null)key(editing){PlaceEditor(v,book,editing)}
        }
        if(v.book!=null)AdaTextButton({v.replace(null)},enabled=!v.busy){Text("Delete all saved places and arrivals")}
    }
}

@Composable private fun PlaceEditor(v:PlaceSession,book:PlaceBook,editing:NamedPlace?){
    var label by remember{mutableStateOf(editing?.label.orEmpty())}
    var list by remember{mutableStateOf(editing?.items?.joinToString("\n").orEmpty())}
    var neutral by remember{mutableStateOf(editing?.neutral==true)}
    var kind by remember{mutableStateOf(editing?.kind?:"other")}
    var x by remember{mutableStateOf(editing?.lat?.toString().orEmpty())}
    var y by remember{mutableStateOf(editing?.lon?.toString().orEmpty())}
    AdaSettingsHeading(if(editing==null)"Add a place" else "Edit "+editing.label)
    if(editing!=null)AdaCallout("Replacing this place clears its saved arrivals.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
    AdaField(label,{label=it.take(48)},label={Text("New place label")})
    AdaOptions(placeKinds.map{it to it.replaceFirstChar{c->c.uppercase()}},kind,label="Kind of place"){kind=it}
    if(kind in listOf("shop","travel"))AdaField(list,{list=it.take(776)},label={Text("Up to eight short checklist items · one per line")})
    if(kind=="sensitive")AdaToggle(neutral,"Offer only a neutral check-in here",{neutral=it})
    AdaHint("Optional local boundary · 125 metres. Device location checks are disabled.")
    AdaField(x,{x=it.take(16)},label={Text("Latitude (optional)")})
    AdaField(y,{y=it.take(16)},label={Text("Longitude (optional)")})
    AdaButton({
        val next=runCatching {
            val p=NamedPlace(UUID.randomUUID().toString(),label.trim(),kind,x.takeIf{it.isNotBlank()}?.toDouble(),y.takeIf{it.isNotBlank()}?.toDouble(),
                items=if(kind=="shop" || kind=="travel")list.lines().map{it.trim()}.filter{it.isNotBlank()} else emptyList(),neutral=kind=="sensitive" && neutral)
            val base=editing?.let{book.remove(it.id)}?:book
            base.copy(places=base.places+p)
        }.getOrNull()
        if(next==null)v.note="Check for duplicate names or items, long entries and invalid coordinates."
        else {v.replace(next);label="";x="";y=""}
    },Modifier.fillMaxWidth(),enabled=!v.busy && label.isNotBlank()){Text(if(editing==null)"Save on this phone" else "Replace and clear old arrivals")}
}