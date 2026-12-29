package dev.ada.assistant.ui

import android.app.KeyguardManager
import android.content.Context
import android.media.*
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.SystemClock
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import dev.ada.assistant.data.*
import kotlinx.coroutines.delay

/** A closed local fixture player. Never enumerate media sessions, files or notifications. */
private class FixturePlayer(private val ctx:Context) {
    private val meter=ListeningMeter()
    private val manager=ctx.getSystemService(AudioManager::class.java)
    private val attrs=AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).build()
    private val focus=AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
        .setAudioAttributes(attrs).setOnAudioFocusChangeListener {if(it<0)pause()}.build()
    private var session:MediaSession?=null
    private var audio:AudioTrack?=null
    private var focused=false
    private var previousHead=0
    var active by mutableStateOf(false)
        private set
    var selected by mutableStateOf<LocalTrack?>(null)
        private set
    var failed by mutableStateOf(false)
        private set
    /** Deliberately handle the search within this app. Never resolve external players. */
    fun search(intent:android.content.Intent):Boolean {
        if(intent.action!=android.provider.MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH ||
            intent.`package`!=ctx.packageName || intent.data!=null || intent.component!=null ||
            intent.extras?.keySet()!=setOf(android.app.SearchManager.QUERY))return false
        val chosen=localSearch(intent.getStringExtra(android.app.SearchManager.QUERY))?:return false
        play(chosen)
        return !failed
    }
    fun play(t:LocalTrack){
        pause()
        failed=false
        runCatching {
            check(manager.requestAudioFocus(focus)==AudioManager.AUDIOFOCUS_REQUEST_GRANTED)
            focused=true
            if(selected!=t || audio==null){
                audio?.release()
                val pcm=ShortArray(8000*30)
                audio=AudioTrack.Builder().setAudioAttributes(attrs)
                    .setAudioFormat(AudioFormat.Builder().setSampleRate(8000).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                    .setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(pcm.size*2).build()
                check(audio!!.write(pcm,0,pcm.size)==pcm.size)
                selected=t
            }
            val a=checkNotNull(audio)
            if(a.playbackHeadPosition>=240000) check(a.setPlaybackHeadPosition(0)==AudioTrack.SUCCESS)
            previousHead=a.playbackHeadPosition
            session=MediaSession(ctx,"ADA local validation")
            session!!.setCallback(object:MediaSession.Callback(){
                override fun onPause()=pause()
                override fun onStop()=pause()
            })
            session!!.isActive=true
            session!!.setPlaybackState(PlaybackState.Builder().setActions(PlaybackState.ACTION_PAUSE or PlaybackState.ACTION_STOP)
                .setState(PlaybackState.STATE_PLAYING,previousHead/8L,1f).build())
            a.play()
            active=true
            meter.tick(SystemClock.elapsedRealtime(),System.currentTimeMillis(),true,true){selected}
        }.onFailure { clear();failed=true }
    }
    fun pulse(){
        val a=audio ?: return
        val head=a.playbackHeadPosition
        val verified=session?.isActive==true && a.playState==AudioTrack.PLAYSTATE_PLAYING
        meter.tick(SystemClock.elapsedRealtime(),System.currentTimeMillis(),verified,head>previousHead){selected}
        previousHead=head
        if(!verified || head>=240000 || meter.full)pause()
    }
    fun pause(){
        meter.tick(SystemClock.elapsedRealtime(),System.currentTimeMillis(),false,false){null}
        runCatching{audio?.pause()}
        session?.release();session=null
        if(focused)manager.abandonAudioFocusRequest(focus)
        focused=false
        active=false
    }
    fun rewind(){pause();audio?.setPlaybackHeadPosition(0)}
    fun clear(){pause();audio?.release();audio=null;selected=null;meter.clear()}
    fun finish():SensorPage? {pause();return meter.finish().also{clear()}}
}

@Composable internal fun LocalPlayerPanel(ctrl:ObservationController,a:SensorAccess,s:SensorState) {
    val ctx=LocalContext.current
    val life=LocalLifecycleOwner.current.lifecycle
    val player=remember(a){FixturePlayer(ctx)}
    val keyguard=ctx.getSystemService(KeyguardManager::class.java)
    fun allowed()=life.currentState.isAtLeast(Lifecycle.State.RESUMED) &&
        !keyguard.isDeviceLocked && !keyguard.isKeyguardLocked && ctrl.state.value.access===a &&
        a.enabled && a.origin==LOCAL_PLAYER
    DisposableEffect(life,player){
        val observer=LifecycleEventObserver{_,event->if(event==Lifecycle.Event.ON_PAUSE){player.clear();ctrl.discard()}}
        life.addObserver(observer)
        onDispose{life.removeObserver(observer);player.clear()}
    }
    LaunchedEffect(player,player.active){
        while(player.active){
            delay(250)
            if(!allowed())player.clear() else if(player.active)player.pulse()
        }
    }
    AdaCallout("Local test player only. Each clip contains 30 seconds of silence. Other players, casting and notifications are excluded.",icon=AdaIcon.Music)
    if(s.page==null && !s.busy) {
        MusicChoices(player,s,a,::allowed)
        if(player.failed) AdaNotice("Local audio unavailable. Session discarded.",error=true)
        AdaCard("Player",if(player.active)"Measuring · ${player.selected?.title}" else "Stopped or paused",AdaIcon.Music,
            status=if(player.active)"Playing" else null,tone=AdaTone.Success){
            listOf("First sample","Second sample").forEachIndexed { i,label->
                AdaOutlinedButton({if(allowed())player.play(LocalTrack("demo$i",label,"ADA fixture"))},Modifier.fillMaxWidth()){Text("Play or resume · $label")}
            }
            AdaActions{
                AdaTextButton(player::pause,enabled=player.active){Text("Pause")}
                AdaTextButton(player::rewind,enabled=player.selected!=null){Text("Seek to start and pause")}
                AdaTextButton(player::clear){Text("Discard session")}
            }
            AdaButton({player.finish()?.let{ctrl.stage(a,it,::allowed)}},Modifier.fillMaxWidth()){Text(if(a.automatic)"Stop and sync intervals" else "Stop and review intervals")}
        }
        if(player.selected==null)AdaTextButton({
            val now=System.currentTimeMillis()
            val demo="""{"format":"ada-local-fixture-v1","rows":[{"end_ms":${now-60000},"played_ms":12000,"track_id":"demo0","title":"First sample","artist":"ADA fixture"}]}"""
            localArchive(demo,now)?.let{ctrl.stage(a,it,::allowed)}
        }){Text("Preview invented local archive")}
    }
    ReviewSensorPage(ctrl,s,a,::allowed)
}

@Composable private fun MusicChoices(player:FixturePlayer,s:SensorState,a:SensorAccess,allowed:()->Boolean){
    val ctx=LocalContext.current
    var goal by remember{mutableStateOf("")}
    var favorite by remember{mutableStateOf<String?>(null)}
    var history by remember{mutableStateOf(false)}
    var pick by remember{mutableStateOf<MusicPick?>(null)}
    var handoff by remember{mutableStateOf("")}
    var engine by remember{mutableStateOf(MusicChoice())}
    val recent=s.timeline?.takeIf{it.source=="listening" && it.scope_id==a.scope_id && s.query?.manage!=true}
        ?.items.orEmpty().filter{it.source=="listening" && it.origin==LOCAL_PLAYER && it.item.artist=="ADA fixture" &&
            it.correction==null && it.item.input_kind=="session"}.mapNotNull{it.item.track_id}
    fun offer(){
        handoff=""
        pick=engine.select(goal,favorite,if(history)recent else emptyList())
        if(pick==null)handoff="No other permitted sample. Choose another activity."
    }
    AdaCard("Pick for an activity","Invented silent tracks only.",AdaIcon.Spark){
        if(recent.isNotEmpty())AdaToggle(history,"Use this page of local plays",{history=it;pick=null})
        AdaOptions(fixtureChoices.map{it.id to it.title},favorite,label="Prefer for this session"){favorite=if(favorite==it)null else it;pick=null}
        AdaOptions(listOf("calm","focus","workout").map{it to it.replaceFirstChar{c->c.uppercase()}},goal.ifBlank{null},label="Suggest for"){value->
            goal=value;engine=MusicChoice();offer()
        }
        pick?.let{option->
            AdaCallout(option.track.title+" · "+option.reason,icon=AdaIcon.Music)
            AdaButton({
                val request=android.content.Intent(android.provider.MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH)
                    .setPackage(ctx.packageName).putExtra(android.app.SearchManager.QUERY,option.query)
                handoff=if(allowed() && player.search(request))"Search accepted locally. Only measured progress counts." else "No playback confirmed."
            },Modifier.fillMaxWidth()){Text("Request this sample from the local player")}
            AdaActions{
                AdaTextButton({engine.reject(option);offer()}){Text("Different choice")}
                AdaTextButton({engine.reject(option);favorite=null;pick=null;handoff="Excluded for this request."}){Text("Wrong fit · clear preference")}
            }
        }
        if(handoff.isNotEmpty())AdaHint(handoff)
    }
}
