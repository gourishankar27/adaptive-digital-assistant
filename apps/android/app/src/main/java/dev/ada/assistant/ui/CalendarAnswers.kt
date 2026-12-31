package dev.ada.assistant.ui

import android.app.KeyguardManager
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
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

/** Where a calendar or mail question in Chat stands. Nothing here is ever written to storage. */
enum class CalendarStep { Idle, Asking, Answered, Off, VoiceOff, Unclear, Elsewhere, Long, Failed }

/** An earlier question and ADA's words, kept in memory while the chat stays open. */
data class CalendarTurn(val id:UUID,val after:UUID?,val question:String,val reply:String) {
    override fun toString()="CalendarTurn(redacted)"
}

data class CalendarAnswerState(
    val step:CalendarStep=CalendarStep.Idle,val busy:Boolean=false,val scope:UUID?=null,val question:String="",
    val grant:ConnectedGrant?=null,val answer:CalendarAnswer?=null,val mail:Boolean=false,
    /** Changes with every new answer, so that one is read aloud once. */
    val id:UUID?=null,val spoken:Boolean=false,
    /** The chat message this question follows. */
    val after:UUID?=null,
    /** The only account a tap in Chat could allow. */
    val account:UUID?=null,
    val earlier:List<CalendarTurn> = emptyList(),
    /** The last thing said in this chat was about the calendar, so "and Friday?" is too. */
    val open:Boolean=false,
) { override fun toString()="CalendarAnswerState($step)" }

private const val MOST_DAYS=31

/** Calendar and mail questions from Chat. Questions and answers stay in memory only. */
class CalendarAnswers(api:AdaApi,private val tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<CalendarAnswerState>(api,tasks,expired,{CalendarAnswerState()}) {
    private var cancelRemote:(()->Unit)?=null
    private var bound=false
    private var mailBound=false
    fun attach(c:ConnectionCredential?,enabled:Boolean,mail:Boolean=false){bind(c,enabled);bound=c!=null && enabled;mailBound=bound && mail}
    fun wantsMail(text:String)=mailBound && mailQuestion(text)
    /** A short "and tomorrow?" that only makes sense after a calendar answer. */
    fun follows(text:String)=bound && s.open && calendarFollowUp(text)
    override fun clear(){
        val cancel=cancelRemote
        cancelRemote=null
        super.clear()
        cancel?.invoke()
    }
    /** Ends the current question. A calendar answer stays readable, in its place in the chat. */
    fun settle(open:Boolean=false){
        val old=s
        val kept=if(old.id==null || old.mail || old.busy || old.step!=CalendarStep.Answered || old.answer?.challenge!=null)old.earlier
            else (old.earlier+CalendarTurn(old.id,old.after,old.question,calendarReply(old))).takeLast(20)
        clear()
        s=CalendarAnswerState(earlier=kept,open=open && old.open)
    }
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){cancelRemote=null;s=s.copy(step=CalendarStep.Failed,answer=null)}

    /** Returns whether the question was taken. It is then never saved or sent as a chat message. */
    fun ask(scope:UUID,question:String,spoken:Boolean,zone:String=ZoneId.systemDefault().id,after:UUID?=null):Boolean{
        val text=question.trim()
        val mail=wantsMail(text)
        if(!bound || text.isEmpty() || !mail && !temporaryIntent(text) && !follows(text))return false
        settle()
        s=s.copy(step=CalendarStep.Asking,scope=scope,question=text,mail=mail,id=UUID.randomUUID(),spoken=spoken,after=after,open=!mail)
        when{
            !mail && temporaryIntent(text) && !calendarQuestion(text)->s=s.copy(step=CalendarStep.Elsewhere,open=false)
            text.codePointCount(0,text.length)>500->s=s.copy(step=CalendarStep.Long,open=false)
            else->request{c,n->look(c,n,scope,zone,read(n,if(mail)api.mailGrant(c,scope,null) else api.calendarGrant(c,scope,null)))}
        }
        return true
    }
    private suspend fun look(c:ConnectionCredential,n:Long,scope:UUID,zone:String,g:ConnectedGrant){
        val now=s
        val mail=now.mail
        val spoken=now.spoken
        require(g.version==CONNECTED && g.scope_id==scope && g.epoch==c.dataEpoch && g.source==(if(mail)"gmail" else "calendar"))
        val account=g.account_id
        if(!g.enabled || account==null || g.expires_at<=System.currentTimeMillis()){
            val only=if(mail)null else (api.accounts(c,scope) as? ApiResult.Success)?.value?.filter{it.purpose=="calendar"}?.singleOrNull()
            if(current(n))s=s.copy(step=CalendarStep.Off,grant=g,account=only?.account_id)
            return
        }
        if(spoken && !g.voice){s=s.copy(step=CalendarStep.VoiceOff,grant=g,account=account.takeUnless{mail});return}
        val b=CalendarQuestion(UUID.randomUUID(),g.epoch,g.revision,account,zone,now.question,if(spoken)"voice" else "typed")
        cancelRemote={tasks.launch{runCatching{api.dismissCard(c,scope,b.operation_id)}}}
        val reply=if(mail)api.mailAsk(c,scope,b) else api.calendarAsk(c,scope,b)
        if(current(n) && reply is ApiResult.Failure && reply.reason==ApiFailure.Validation){
            cancelRemote=null
            s=s.copy(step=CalendarStep.Unclear);return
        }
        val a=read(n,reply)
        require(a.days in 1..g.days && a.asked_days>=a.days && a.timezone==zone && runCatching{LocalDate.parse(a.day)}.isSuccess)
        accept(g,b.operation_id,a)
    }
    /** What one tap in Chat may allow: reading, spoken questions, or a longer period. Never a change to the calendar. */
    fun canAllow(now:CalendarAnswerState=s)=!now.busy && !now.mail && now.grant!=null && now.account!=null && when(now.step){
        CalendarStep.Off,CalendarStep.VoiceOff->true
        CalendarStep.Answered->now.answer?.let{it.challenge==null && it.asked_days>it.days && now.grant.days<MOST_DAYS}==true
        else->false
    }
    /** The owner's tap on an unlocked screen allows reading for 30 days, then answers the same question. */
    fun allow(safe:()->Boolean){
        val now=s
        if(!canAllow(now) || !safe())return
        val g=now.grant ?: return
        val scope=now.scope ?: return
        val voice=now.step!=CalendarStep.Answered || g.voice
        val b=ConnectedChoice(UUID.randomUUID(),g.epoch,g.sequence,g.revision,true,now.account ?: return,MOST_DAYS,voice,
            System.currentTimeMillis()+30*OBS_DAY)
        s=now.copy(step=CalendarStep.Asking,answer=null,id=UUID.randomUUID())
        request{c,n->
            require(safe())
            val next=read(n,api.calendarGrant(c,scope,b))
            require(next.last_operation==b.operation_id && next.enabled && next.revision==g.revision+1 &&
                next.account_id==b.account_id && next.days==b.days && next.voice==b.voice)
            look(c,n,scope,ZoneId.systemDefault().id,next)
        }
    }
    fun again(){
        val now=s
        if(now.busy || now.step!=CalendarStep.Failed)return
        ask(now.scope ?: return,now.question,now.spoken,after=now.after)
    }
    private fun accept(g:ConnectedGrant,op:UUID,a:CalendarAnswer){
        require(a.scope_id==g.scope_id && a.account_id==g.account_id && a.operation_id==op &&
            a.expires_at>System.currentTimeMillis() && a.expires_at-a.observed_at in 1L..120000L &&
            a.state in setOf("approval","read","partial","denied") && (a.challenge!=null)==(a.state=="approval") &&
            a.lines.size<=20 && a.lines.all{it.length<=1024})
        if(a.challenge==null)cancelRemote=null
        s=s.copy(step=CalendarStep.Answered,grant=g,answer=a,account=g.account_id)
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

/** What ADA says about the current question, for the chat bubble. Made on the phone: no model sees an event. */
internal fun calendarReply(s:CalendarAnswerState,today:LocalDate=LocalDate.now(),locale:Locale=Locale.getDefault()):String=when(s.step){
    CalendarStep.Idle,CalendarStep.Asking->""
    CalendarStep.Off->if(s.account!=null)"I can’t see your calendar in this chat’s space yet. If you allow it, I’ll read up to $MOST_DAYS days at a time when you ask, typed or by voice. I can’t change anything in it. The permission lasts 30 days."
        else "I can’t see your calendar in this chat’s space yet. You can choose the account on the Calendar page, then ask me again."
    CalendarStep.VoiceOff->"I can read your calendar when you type, but not yet when you ask by voice. If you allow it, I’ll answer spoken questions too, up to $MOST_DAYS days at a time, for 30 days."
    CalendarStep.Unclear->if(calendarChange(s.question))"I can’t add, move or delete events yet, so nothing has changed. I can tell you what’s on your calendar, though. Try “What do I have on Friday?”"
        else "I wasn’t sure which days you meant, so I didn’t look anything up. Try “What do I have on Friday?”"
    CalendarStep.Elsewhere->"I can’t look at your mail or Google Drive from this chat, so I haven’t looked anything up."
    CalendarStep.Long->"That mentions your calendar, but it’s too long for me to use as a calendar question. Ask me a short one, or send it as a normal message."
    CalendarStep.Failed->"Sorry, I couldn’t read your calendar just now. Nothing was changed. Shall I try again?"
    CalendarStep.Answered->s.answer?.let{answerWords(it,today,locale)}.orEmpty()
}

private fun answerWords(a:CalendarAnswer,today:LocalDate,locale:Locale):String{
    if(a.state=="denied")return "Google’s request was declined, so I didn’t read anything."
    if(a.challenge!=null)return "Google wants your approval before I can read this."
    val first=LocalDate.parse(a.day)
    val last=first.plusDays(a.days-1L)
    fun named(day:LocalDate)=when(day){today->"today";today.plusDays(1)->"tomorrow";today.minusDays(1)->"yesterday";else->"on ${dayName(day,locale)}"}
    val period=when{
        a.days==1->named(first)
        first==today->"in the next ${a.days} days"
        else->"from ${dayName(first,locale)} to ${dayName(last,locale)}"
    }
    val have=if(last<today)"had" else "have"
    val about=a.words?.let{" about “$it”"}.orEmpty()
    val partial=a.partial || a.state=="partial"
    val entries=if(a.lines.singleOrNull()==NO_EVENTS)emptyList() else a.lines.map{calendarEntry(it,locale)}
    fun words(e:CalendarEntry)=e.title+(e.time?.let{", "+it.replaceFirst("All day","all day")} ?: "")
    val main=when{
        entries.isEmpty() && partial->"I couldn’t read everything, so I can’t say for sure what you $have $period."
        entries.isEmpty()->if(a.words==null)"You $have nothing on your calendar $period." else "I found nothing$about on your calendar $period."
        entries.size==1->"You $have one thing$about $period: "+entries[0].let{e->
            if(a.days>1 && e.day!=null)"${words(e)}, ${named(e.day)}" else words(e)}+"."
        a.days==1->"You $have ${entries.size} things$about $period:\n"+entries.joinToString("\n"){"• "+words(it)}
        else->"You $have ${entries.size} things$about $period."+entries.groupBy{it.day}.entries.joinToString(""){(day,rows)->
            "\n\n"+(day?.let{when(it){today->"Today";today.plusDays(1)->"Tomorrow";else->dayName(it,locale)}} ?: "Other")+":\n"+
                rows.joinToString("\n"){"• "+words(it)}}
    }
    return main+(if(a.asked_days>a.days)"\n\nI may only read ${a.days} days at a time, so this covers the first ${a.days} of the ${a.asked_days} days you asked about." else "")+
        (if(partial)"\n\nThere may be more than I could list. Ask about fewer days to see everything." else "")
}

/** The same reply for listening. A long list is cut short, because all of it is on the screen. */
internal fun spokenCalendarReply(reply:String,most:Int=6):String{
    val lines=reply.lines().filter{it.isNotBlank()}
    val events=lines.count{it.startsWith("• ")}
    var read=0
    val said=if(events<=most)lines else lines.takeWhile{!it.startsWith("• ") || ++read<=most}.dropLastWhile{it.endsWith(":")}+"The rest is on your screen"
    return said.joinToString(" "){line->line.removePrefix("• ").trim().let{if(it.last() in ".:?!")it else "$it."}}
}

/** One mail line from the server. A line in another form is shown unchanged. */
internal data class MailEntry(val time:String?,val sender:String?,val subject:String,val extract:String?)

internal fun mailEntry(line:String,locale:Locale=Locale.getDefault()):MailEntry=runCatching{
    val (head,body)=line.split("\nExtract · ",limit=2)
    val (_,at,sender,subject)=head.split(" · ",limit=4)
    val time=OffsetDateTime.parse(at)
    val clock=DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT).withLocale(locale).format(time)
    MailEntry("${dayName(time.toLocalDate(),locale)}, $clock",sender,subject,body)
}.getOrElse{MailEntry(null,null,line,null)}

/** Clears everything when the phone locks, and a mail answer or an open approval at its expiry. Keep outside the scrolling list. */
@Composable internal fun CalendarAnswerExpiry(ctrl:CalendarAnswers,s:CalendarAnswerState){
    val lock=LocalContext.current.getSystemService(KeyguardManager::class.java)
    val end=s.answer?.takeIf{s.mail || it.challenge!=null}?.expires_at ?: Long.MAX_VALUE
    LaunchedEffect(s.id,end,s.earlier.isEmpty()){
        if(s.step==CalendarStep.Idle && s.earlier.isEmpty())return@LaunchedEffect
        while(!lock.isDeviceLocked && !lock.isKeyguardLocked){
            if(System.currentTimeMillis()>=end){ctrl.settle();return@LaunchedEffect}
            delay(250)
        }
        ctrl.clear()
    }
}

@Composable private fun ChatBubble(user:Boolean,content:@Composable ()->Unit)=AdaMessageSurface(user){
    Column(Modifier.padding(AdaSpacing.medium),verticalArrangement=Arrangement.spacedBy(AdaSpacing.small)){
        Text(if(user)"You" else "ADA",style=MaterialTheme.typography.labelLarge)
        content()
    }
}

private const val NOT_SAVED="From your Google Calendar. Not saved: it goes away when you leave this chat or lock the phone."

/** Earlier calendar turns, shown where they happened. */
@Composable internal fun CalendarTurns(turns:List<CalendarTurn>)=Column(Modifier.testTag("calendar-earlier"),verticalArrangement=Arrangement.spacedBy(AdaSpacing.medium)){
    turns.forEach{turn->
        ChatBubble(true){Text(turn.question)}
        ChatBubble(false){Text(turn.reply);AdaHint(NOT_SAVED)}
    }
}

/** The current question and ADA's reply, as ordinary chat bubbles. */
@Composable internal fun CalendarAnswerCard(ctrl:CalendarAnswers,s:CalendarAnswerState,safe:()->Boolean,openCalendar:(UUID)->Unit,sendAsMessage:(String)->Unit){
    if(s.step==CalendarStep.Idle)return
    Column(Modifier.testTag("calendar-answer").semantics{liveRegion=LiveRegionMode.Polite},verticalArrangement=Arrangement.spacedBy(AdaSpacing.medium)){
        ChatBubble(true){Text(s.question)}
        ChatBubble(false){
            if(s.busy)AdaBusy(if(s.mail)"Looking in your inbox" else "Looking at your calendar")
            else if(s.mail)MailReply(s)
            else Text(calendarReply(s),Modifier.testTag("calendar-reply"))
            s.answer?.challenge?.let{prompt->
                Text(prompt.title,style=MaterialTheme.typography.titleSmall)
                Text(prompt.message)
            }
            AdaActions {
                val answer=s.answer
                if(s.busy)AdaTextButton({ctrl.settle()},Modifier.testTag("calendar-answer-clear")){Text("Stop")}
                else if(answer?.challenge!=null){
                    AdaButton({ctrl.decide(answer,true,safe)}){Text("Allow once at Google")}
                    AdaTextButton({ctrl.decide(answer,false,safe)}){Text("Deny once")}
                }
                else if(ctrl.canAllow(s))AdaButton({ctrl.allow(safe)},Modifier.testTag("calendar-allow")){
                    Text(if(s.step==CalendarStep.Answered)"Allow $MOST_DAYS days" else "Allow and answer")}
                else if(s.step in setOf(CalendarStep.Off,CalendarStep.VoiceOff))
                    AdaOutlinedButton({s.scope?.let(openCalendar)}){Text(if(s.mail)"Open Gmail" else "Open Calendar")}
                else if(s.step==CalendarStep.Failed)AdaOutlinedButton(ctrl::again){Text("Try again")}
                if(!s.busy && s.step in setOf(CalendarStep.Unclear,CalendarStep.Elsewhere,CalendarStep.Long))
                    AdaOutlinedButton({sendAsMessage(s.question)},Modifier.testTag("calendar-as-message")){Text("Send as a normal message")}
            }
            if(s.answer!=null)AdaHint(if(s.mail)"Not saved in this chat. It clears after two minutes or when you leave." else NOT_SAVED)
        }
    }
}

@Composable private fun MailReply(s:CalendarAnswerState){
    val a=s.answer
    when(s.step){
        CalendarStep.Off->Text("I can’t read your mail in this chat’s space yet. You can allow it on the Gmail page, then ask me again.")
        CalendarStep.VoiceOff->Text("I can’t answer spoken mail questions yet. Type the question, or allow voice on the Gmail page.")
        CalendarStep.Unclear->Text("I couldn’t tell which mail to look up, so I read nothing. Try a sender or a time, such as mail from Ana this week. I can only read your inbox, not send or change mail.")
        CalendarStep.Failed->Text("Sorry, I couldn’t read your mail just now. Nothing was changed. Shall I try again?")
        CalendarStep.Long->Text(calendarReply(s).replace("calendar","mail"))
        else->Unit
    }
    if(a==null || a.challenge!=null)return
    if(a.state=="denied"){Text("Google’s request was declined, so nothing was read.");return}
    val first=remember(a.day){LocalDate.parse(a.day)}
    AdaHint((if(a.days==1)dayName(first) else "${dayName(first)} to ${dayName(first.plusDays(a.days-1L))}")+(a.sender?.let{" · from “$it”"} ?: "")+(a.words?.let{" · subject has “$it”"} ?: ""))
    if(a.asked_days>a.days)AdaCallout("You asked about ${a.asked_days} days. Your permission covers ${a.days} at a time, so this is only the newest part.",tone=AdaTone.Caution,icon=AdaIcon.Alert)
    MailLines(a)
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
