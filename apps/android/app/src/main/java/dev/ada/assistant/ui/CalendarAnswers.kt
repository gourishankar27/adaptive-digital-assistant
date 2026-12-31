package dev.ada.assistant.ui

import android.app.KeyguardManager
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import dev.ada.assistant.data.*
import java.time.LocalDate
import java.time.LocalTime
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.Locale
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** What the calendar or mail card in Chat is showing. Nothing here is ever written to storage. */
enum class CalendarStep { Idle, Asking, Answered, Off, VoiceOff, Unclear, Failed }

data class CalendarAnswerState(
    val step:CalendarStep=CalendarStep.Idle,val busy:Boolean=false,val scope:UUID?=null,val question:String="",
    val grant:ConnectedGrant?=null,val answer:CalendarAnswer?=null,val mail:Boolean=false,
) { override fun toString()="CalendarAnswerState($step)" }

/** One calendar or mail question from Chat. The question and the answer stay in memory only. */
class CalendarAnswers(api:AdaApi,private val tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<CalendarAnswerState>(api,tasks,expired,{CalendarAnswerState()}) {
    private var cancelRemote:(()->Unit)?=null
    private var bound=false
    private var mailBound=false
    fun attach(c:ConnectionCredential?,enabled:Boolean,mail:Boolean=false){bind(c,enabled);bound=c!=null && enabled;mailBound=bound && mail}
    fun wantsMail(text:String)=mailBound && mailQuestion(text)
    override fun clear(){
        val cancel=cancelRemote
        cancelRemote=null
        super.clear()
        cancel?.invoke()
    }
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){cancelRemote=null;s=s.copy(step=CalendarStep.Failed,answer=null)}

    /** Returns whether the question was taken. It is then never saved or sent as a chat message. */
    fun ask(scope:UUID,question:String,spoken:Boolean,zone:String=ZoneId.systemDefault().id):Boolean{
        val text=question.trim()
        val mail=wantsMail(text)
        if(!bound || text.isEmpty() || text.codePointCount(0,text.length)>500 || !mail && !calendarQuestion(text))return false
        clear()
        s=CalendarAnswerState(CalendarStep.Asking,true,scope,text,mail=mail)
        request{c,n->
            val g=read(n,if(mail)api.mailGrant(c,scope,null) else api.calendarGrant(c,scope,null))
            require(g.version==CONNECTED && g.scope_id==scope && g.epoch==c.dataEpoch && g.source==(if(mail)"gmail" else "calendar"))
            val account=g.account_id
            if(!g.enabled || account==null || g.expires_at<=System.currentTimeMillis()){s=s.copy(step=CalendarStep.Off);return@request}
            if(spoken && !g.voice){s=s.copy(step=CalendarStep.VoiceOff);return@request}
            val b=CalendarQuestion(UUID.randomUUID(),g.epoch,g.revision,account,zone,text,if(spoken)"voice" else "typed")
            cancelRemote={tasks.launch{runCatching{api.dismissCard(c,scope,b.operation_id)}}}
            val reply=if(mail)api.mailAsk(c,scope,b) else api.calendarAsk(c,scope,b)
            if(current(n) && reply is ApiResult.Failure && reply.reason==ApiFailure.Validation){
                cancelRemote=null
                s=s.copy(step=CalendarStep.Unclear);return@request
            }
            val a=read(n,reply)
            require(a.days in 1..g.days && a.asked_days>=a.days && a.timezone==zone && runCatching{LocalDate.parse(a.day)}.isSuccess)
            accept(g,b.operation_id,a)
        }
        return true
    }
    private fun accept(g:ConnectedGrant,op:UUID,a:CalendarAnswer){
        require(a.scope_id==g.scope_id && a.account_id==g.account_id && a.operation_id==op &&
            a.expires_at>System.currentTimeMillis() && a.expires_at-a.observed_at in 1L..120000L &&
            a.state in setOf("approval","read","partial","denied") && (a.challenge!=null)==(a.state=="approval") &&
            a.lines.size<=20 && a.lines.all{it.length<=1024})
        if(a.challenge==null)cancelRemote=null
        s=s.copy(step=CalendarStep.Answered,grant=g,answer=a)
    }
    /** Google may ask for approval of one read. Only a tap on an unlocked screen answers it. */
    fun decide(shown:CalendarAnswer,allow:Boolean,safe:()->Boolean){
        val g=s.grant ?: return
        val prompt=shown.challenge ?: return
        if(s.busy || shown!==s.answer || !safe() || System.currentTimeMillis()>=shown.expires_at)return
        request{c,n->
            require(safe())
            val r=read(n,api.providerAnswer(c,g.scope_id,shown.operation_id,
                ProviderChoice(prompt.challenge_id,if(allow)"allow_once" else "deny_once",true,true)))
            require(safe())
            accept(g,shown.operation_id,shown.copy(scope_id=r.scope_id,operation_id=r.operation_id,account_id=r.account_id,state=r.state,
                observed_at=r.observed_at,expires_at=r.expires_at,lines=r.lines,partial=r.partial,challenge=r.challenge))
        }
    }
}

/** The server's line for a read that found nothing. */
private const val NO_EVENTS="No matching events in the returned data."

/** One event line, worded for reading. A line in another form is shown unchanged. */
internal data class CalendarEntry(val day:LocalDate?,val time:String?,val title:String)

internal fun calendarEntry(line:String,locale:Locale=Locale.getDefault()):CalendarEntry=runCatching{
    val (span,status,title)=line.split(" · ",limit=3)
    val (left,right)=span.split(" to ",limit=2)
    val name=if(status=="confirmed")title else "$title ($status)"
    if(!left.contains('T')){
        val first=LocalDate.parse(left)
        // Google gives the day after an all-day event as its end.
        val last=LocalDate.parse(right).minusDays(1)
        return@runCatching CalendarEntry(first,if(last>first)"All day until ${dayName(last,locale)}" else "All day",name)
    }
    val start=OffsetDateTime.parse(left)
    val end=OffsetDateTime.parse(right)
    val short=DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT).withLocale(locale)
    fun clock(t:LocalTime)=short.format(t)
    val time=when{
        start==end->clock(start.toLocalTime())
        start.toLocalDate()==end.toLocalDate()->"${clock(start.toLocalTime())} to ${clock(end.toLocalTime())}"
        else->"${clock(start.toLocalTime())} to ${dayName(end.toLocalDate(),locale)}, ${clock(end.toLocalTime())}"
    }
    CalendarEntry(start.toLocalDate(),time,name)
}.getOrElse{CalendarEntry(null,null,line)}

internal fun dayName(day:LocalDate,locale:Locale=Locale.getDefault()):String=
    DateTimeFormatter.ofPattern("EEEE, d MMMM",locale).format(day)

/** One mail line from the server. A line in another form is shown unchanged. */
internal data class MailEntry(val time:String?,val sender:String?,val subject:String,val extract:String?)

internal fun mailEntry(line:String,locale:Locale=Locale.getDefault()):MailEntry=runCatching{
    val (head,body)=line.split("\nExtract · ",limit=2)
    val (_,at,sender,subject)=head.split(" · ",limit=4)
    val time=OffsetDateTime.parse(at)
    val clock=DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT).withLocale(locale).format(time)
    MailEntry("${dayName(time.toLocalDate(),locale)}, $clock",sender,subject,body)
}.getOrElse{MailEntry(null,null,line,null)}

/** Clears the answer at its expiry or when the phone locks. Keep outside the scrolling list. */
@Composable internal fun CalendarAnswerExpiry(ctrl:CalendarAnswers,s:CalendarAnswerState){
    val lock=LocalContext.current.getSystemService(KeyguardManager::class.java)
    LaunchedEffect(s.answer){
        val end=s.answer?.expires_at ?: return@LaunchedEffect
        while(System.currentTimeMillis()<end && !lock.isDeviceLocked && !lock.isKeyguardLocked)delay(250)
        ctrl.clear()
    }
}

@Composable internal fun CalendarAnswerCard(ctrl:CalendarAnswers,s:CalendarAnswerState,safe:()->Boolean,openCalendar:(UUID)->Unit){
    if(s.step==CalendarStep.Idle)return
    val answer=s.answer
    val place=if(s.mail)"Gmail" else "Calendar"
    AdaCard(if(s.mail)"Your mail" else "Your calendar",s.question,if(s.mail)AdaIcon.Sources else AdaIcon.Calendar,Modifier.testTag("calendar-answer").semantics{liveRegion=LiveRegionMode.Polite},highlighted=true){
        if(s.busy)AdaBusy(if(s.mail)"Checking your inbox" else "Checking your calendar")
        when(s.step){
            CalendarStep.Off->Text("$place reading is off for this space. Turn it on, then ask again.")
            CalendarStep.VoiceOff->Text("Spoken ${if(s.mail)"mail" else "calendar"} questions are off for this space. Type the question, or allow voice on the $place page.")
            CalendarStep.Unclear->Text(if(s.mail)"I couldn’t tell which mail to look up, so I read nothing. Try a sender or a time, such as mail from Ana this week. I can only read your inbox, not send or change mail." else "I couldn’t tell which days to read, so I read nothing. Try naming a day, such as Friday or next week. Changes are made on the Calendar page.")
            CalendarStep.Failed->Text("I couldn’t read your ${if(s.mail)"mail" else "calendar"} this time. Nothing was changed. Try again in a moment.")
            else->Unit
        }
        if(answer!=null)AnswerLines(ctrl,s,answer,safe)
        AdaActions {
            if(s.step in setOf(CalendarStep.Off,CalendarStep.VoiceOff,CalendarStep.Unclear))
                AdaOutlinedButton({s.scope?.let(openCalendar)}){Text("Open $place")}
            AdaTextButton(ctrl::clear,Modifier.testTag("calendar-answer-clear")){Text(if(s.busy)"Stop" else "Clear")}
        }
        if(answer!=null)AdaHint("Not saved in this chat. It clears after two minutes or when you leave.")
    }
}

@Composable private fun AnswerLines(ctrl:CalendarAnswers,s:CalendarAnswerState,a:CalendarAnswer,safe:()->Boolean){
    val first=remember(a.day){LocalDate.parse(a.day)}
    val last=first.plusDays(a.days-1L)
    AdaHint((if(a.days==1)dayName(first) else "${dayName(first)} to ${dayName(last)}")+(a.sender?.let{" · from “$it”"} ?: "")+(a.words?.let{(if(s.mail)" · subject has “" else " · matching “")+it+"”"} ?: ""))
    if(a.asked_days>a.days)AdaCallout("You asked about ${a.asked_days} days. Your permission covers ${a.days} at a time, so this is only the ${if(s.mail)"newest" else "first"} part.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
    a.challenge?.let{prompt->
        Text("Google asks for your approval",style=MaterialTheme.typography.titleSmall)
        Text(prompt.title)
        Text(prompt.message)
        AdaButton({ctrl.decide(a,true,safe)},Modifier.fillMaxWidth(),enabled=!s.busy){Text("Allow once at Google")}
        AdaTextButton({ctrl.decide(a,false,safe)},enabled=!s.busy){Text("Deny once")}
        return
    }
    if(a.state=="denied"){Text("Google’s request was declined, so nothing was read.");return}
    if(s.mail){MailLines(a);return}
    if(a.partial || a.state=="partial")AdaCallout("This list is incomplete. Ask about fewer days to see everything.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
    if(a.lines.isEmpty() || a.lines.singleOrNull()==NO_EVENTS){
        if(!a.partial && a.state=="read")Text(if(a.words==null)"Nothing on your calendar." else "No matching events.")
        return
    }
    val entries=remember(a){a.lines.map{calendarEntry(it)}}
    Column(verticalArrangement=Arrangement.spacedBy(10.dp)){
        var shown:LocalDate?=null
        entries.forEach{e->
            if(a.days>1 && e.day!=null && e.day!=shown){shown=e.day;Text(dayName(e.day),style=MaterialTheme.typography.titleSmall)}
            Column{
                Text(e.title,style=MaterialTheme.typography.bodyLarge)
                e.time?.let{AdaHint(it)}
            }
        }
    }
}

@Composable private fun MailLines(a:CalendarAnswer){
    val entries=remember(a){a.lines.filter{it.startsWith("Message ")}.map{mailEntry(it)}}
    if(entries.isEmpty())Text("I found no matching mail in your inbox.")
    Column(verticalArrangement=Arrangement.spacedBy(14.dp)){
        entries.forEach{e->
            Column{
                Text(e.subject,style=MaterialTheme.typography.bodyLarge)
                AdaHint(listOfNotNull(e.sender,e.time).joinToString(" · "))
                e.extract?.let{Text(it)}
            }
        }
    }
    AdaHint("I look at the newest three matches at most and show short parts of each."+
        if(a.partial || a.state=="partial")" There may be more, so check Gmail for the full messages." else "")
}

/** Whether ADA is in front on an unlocked phone at the moment of a tap. */
@Composable internal fun calendarScreen():()->Boolean{
    val lifecycle=androidx.lifecycle.compose.LocalLifecycleOwner.current.lifecycle
    val lock=LocalContext.current.getSystemService(KeyguardManager::class.java)
    val view=androidx.compose.ui.platform.LocalView.current
    return {view.isShown && view.hasWindowFocus() && lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.RESUMED) &&
        !lock.isDeviceLocked && !lock.isKeyguardLocked}
}
