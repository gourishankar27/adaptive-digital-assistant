package dev.ada.assistant.ui

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import dev.ada.assistant.data.*
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId
import java.util.UUID
import kotlinx.coroutines.CoroutineScope

/** What the reminder card in Chat is showing. */
enum class ReminderStep { Idle, Asking, Choose, Saving, Saved, Waiting, Unconfirmed, Unclear, Failed }

data class ReminderAnswerState(
    val step:ReminderStep=ReminderStep.Idle,val busy:Boolean=false,val scope:UUID?=null,val message:String="",
    val text:String="",val zone:String="",val day:String?=null,val start:String="",val past:Boolean=false,
    val frequency:String="once",val count:Int=1,val notice:String?=null,
) { override fun toString()="ReminderAnswerState($step)" }

/** One reminder asked for in Chat. The server suggests it, and only the owner's tap saves it. */
class ReminderAnswers(api:AdaApi,tasks:CoroutineScope,expired:()->Unit,
    private val save:(UUID,ScheduleDefinitionDto,(RemindResult)->Unit)->Unit):
    PrivateScreen<ReminderAnswerState>(api,tasks,expired,{ReminderAnswerState()}) {
    private var bound=false
    private var attempt=0L
    fun attach(c:ConnectionCredential?,enabled:Boolean){bind(c,enabled);bound=c!=null && enabled}
    override fun clear(){attempt++;super.clear()}
    /** Clears a finished card. One that still waits for the owner stays. */
    fun done(){if(s.step!in setOf(ReminderStep.Choose,ReminderStep.Saving))clear()}
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=s.copy(step=ReminderStep.Failed)}

    /** Returns whether the request was taken. It is then not sent as a chat message. */
    fun ask(scope:UUID,message:String,zone:String=ZoneId.systemDefault().id):Boolean{
        val words=message.trim()
        if(!bound || s.step==ReminderStep.Saving || !reminderRequest(words) || words.codePointCount(0,words.length)>1000)return false
        clear()
        s=ReminderAnswerState(ReminderStep.Asking,true,scope,words,zone=zone)
        request{c,n->
            val reply=api.reminderSuggest(c,scope,ReminderQuestion(zone,words))
            if(current(n) && reply is ApiResult.Failure && reply.reason==ApiFailure.Validation){
                s=s.copy(step=ReminderStep.Unclear);return@request
            }
            val r=read(n,reply)
            require(r.version==REMINDER_ASK && r.scope_id==scope && r.timezone==zone && r.text.isNotBlank() &&
                r.text.codePointCount(0,r.text.length)<=1000 && r.frequency in setOf("once","daily","weekly") &&
                r.count in 1..100 && (r.frequency!="once" || r.count==1) &&
                (r.start_local!=null)==(r.needs==null) && r.needs in setOf(null,"time","past"))
            r.day?.let(LocalDate::parse)
            r.start_local?.let{requireNotNull(ReminderTimes.parse(it))}
            s=s.copy(step=ReminderStep.Choose,text=r.text,day=r.day,start=r.start_local.orEmpty(),past=r.needs=="past",
                frequency=r.frequency,count=r.count)
        }
        return true
    }
    fun edit(text:String){if(s.step==ReminderStep.Choose)s=s.copy(text=text,notice=null)}
    fun at(time:LocalDateTime){if(s.step==ReminderStep.Choose)s=s.copy(start=time.format(ReminderTimes.wire),past=false,notice=null)}
    fun ready()=s.step==ReminderStep.Choose && ReminderTimes.parse(s.start)!=null && s.text.isNotBlank() && s.text.codePointCount(0,s.text.length)<=1000

    /** The owner's tap. Exactly the shown text and time are saved. */
    fun set(now:Instant=Instant.now()){
        val scope=s.scope
        if(!ready() || s.busy || scope==null)return
        val at=requireNotNull(ReminderTimes.parse(s.start))
        val first=at.atZone(ZoneId.of(s.zone)).toInstant()
        if(first<=now){s=s.copy(notice="That time has already passed. Choose a later one.");return}
        val (from,until)=ReminderTimes.hours(at.toLocalTime(),480,1320)
        val definition=ScheduleDefinitionDto(text=s.text.trim(),timezone=s.zone,start_local=s.start,frequency=s.frequency,count=s.count,
            allowed_start=from,allowed_end=until,expires_at=ReminderTimes.expiry(now.plusSeconds(30*86400L),first,s.frequency,s.count,now))
        val mine=++attempt
        s=s.copy(step=ReminderStep.Saving,busy=true,notice=null)
        save(scope,definition){result->
            if(mine==attempt)s=when(result){
                RemindResult.Saved->s.copy(step=ReminderStep.Saved,busy=false)
                RemindResult.Waiting->s.copy(step=ReminderStep.Waiting,busy=false)
                RemindResult.Unconfirmed->s.copy(step=ReminderStep.Unconfirmed,busy=false)
                RemindResult.Off->s.copy(step=ReminderStep.Choose,busy=false,notice="Reminders are turned off. Turn them on, then tap Set reminder.")
                RemindResult.Rejected->s.copy(step=ReminderStep.Choose,busy=false,notice="ADA could not use that time. Choose another. Nothing was saved.")
                RemindResult.Failed->s.copy(step=ReminderStep.Choose,busy=false,notice="ADA could not save this reminder. Nothing was saved. Try again in a moment.")
            }
        }
    }
}

internal fun repeatLabel(frequency:String,count:Int)=when(frequency){
    "daily"->"Every day, $count ${if(count==1)"time" else "times"}"
    "weekly"->"Every week, $count ${if(count==1)"time" else "times"}"
    else->null
}

@Composable internal fun ReminderAnswerCard(ctrl:ReminderAnswers,s:ReminderAnswerState,scheduling:ScheduleState,canSend:Boolean,
    turnOn:()->Unit,openReminders:()->Unit,sendAsMessage:(String)->Unit){
    if(s.step==ReminderStep.Idle)return
    val clock24=android.text.format.DateFormat.is24HourFormat(LocalContext.current)
    val chosen=s.start.isNotEmpty()
    var changing by remember(s.message,s.scope){mutableStateOf(false)}
    AdaCard("Reminder",if(s.step==ReminderStep.Choose)null else s.text.ifEmpty{s.message},AdaIcon.Bell,
        Modifier.testTag("reminder-answer").semantics{liveRegion=LiveRegionMode.Polite},highlighted=true){
        if(s.busy)AdaBusy(if(s.step==ReminderStep.Saving)"Setting your reminder" else "Preparing your reminder")
        when(s.step){
            ReminderStep.Choose->{
                AdaField(s.text,ctrl::edit,label={Text("Remind me about")},modifier=Modifier.fillMaxWidth().testTag("reminder-answer-text"))
                if(chosen)Text(ReminderTimes.label(s.start,clock24),style=MaterialTheme.typography.titleMedium)
                else Text(if(s.past)"That time has already passed. Choose another." else "When should I remind you?")
                repeatLabel(s.frequency,s.count)?.let{AdaHint(it)}
                if(!chosen || changing)ReminderTimePicker(s.start,s.zone,s.day?.let(LocalDate::parse)){ctrl.at(it);changing=true}
                if(scheduling.policy?.enabled==false)AdaCallout("Reminders are turned off. Turning them on lets ADA deliver the reminders you set.",icon=AdaIcon.Bell)
                s.notice?.let{AdaNotice(it)}
            }
            ReminderStep.Saved->Text("Set for ${ReminderTimes.label(s.start,clock24)}.${repeatLabel(s.frequency,s.count)?.let{" $it."}.orEmpty()}")
            ReminderStep.Waiting->Text("Saved, but reminders are not running on your ADA computer, so this one won’t arrive until they are.")
            ReminderStep.Unconfirmed->Text("I couldn’t confirm that this was saved. Open Reminders to check it before you set it again.")
            ReminderStep.Unclear->Text("I couldn’t turn that into one reminder, so nothing was saved. Ask for one thing at a time, or set it up under Reminders.")
            ReminderStep.Failed->Text("I couldn’t prepare this reminder. Nothing was saved. Try again in a moment.")
            else->Unit
        }
        AdaActions {
            if(s.step==ReminderStep.Choose){
                if(scheduling.policy?.enabled==false)AdaButton(turnOn,Modifier.testTag("reminder-answer-on"),enabled=!scheduling.busy){Text("Turn on reminders")}
                else AdaButton({ctrl.set()},Modifier.testTag("reminder-answer-set"),enabled=ctrl.ready() && !s.busy){Text("Set reminder")}
                if(chosen && !changing)AdaTextButton({changing=true}){Text("Change time")}
            }
            if(s.step in setOf(ReminderStep.Saved,ReminderStep.Waiting,ReminderStep.Unconfirmed,ReminderStep.Unclear))
                AdaOutlinedButton(openReminders){Text("Open Reminders")}
            if(s.step in setOf(ReminderStep.Choose,ReminderStep.Unclear,ReminderStep.Failed))
                AdaTextButton({sendAsMessage(s.message)},Modifier.testTag("reminder-answer-send"),enabled=canSend){Text("Send as a message")}
            if(s.step!=ReminderStep.Saving)AdaTextButton(ctrl::clear,Modifier.testTag("reminder-answer-clear")){
                Text(when(s.step){ReminderStep.Asking->"Stop";ReminderStep.Choose->"Not now";else->"Close"})
            }
        }
        if(s.step==ReminderStep.Choose)AdaHint("Nothing is saved until you tap Set reminder.")
    }
}
