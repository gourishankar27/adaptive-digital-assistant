package dev.ada.assistant.ui

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import dev.ada.assistant.data.*
import java.time.LocalDate

@Composable private fun PlanText(plan:Routine){
    Text(plan.question,style=MaterialTheme.typography.titleSmall)
    AdaFact("One change",plan.change)
    AdaFact("Outcome",plan.outcome)
    AdaFact("Stop when",plan.stop_rule)
    AdaFact("Baseline from",plan.baseline)
    AdaFact("Trial",plan.start+" to "+plan.end+" · "+plan.timezone)
    AdaFact("Review",plan.review_day)
}

@Composable private fun PlanForm(ctrl:LifeController,zone:String){
    val today=remember{LocalDate.now()}
    val fields=listOf("My question","One reversible change","Outcome I will log","Stop rule","Baseline from","Trial starts","Trial ends","Review on")
    val data=remember{mutableStateListOf("","","","",today.minusDays(7).toString(),today.toString(),
        today.plusDays(6).toString(),today.plusDays(7).toString())}
    AdaHint("Use the time zone above. Enter dates as YYYY-MM-DD. No goals or settings will change.")
    fields.forEachIndexed{i,label->
        AdaField(data[i],{data[i]=it.take(if(i<4)120 else 10)},label={Text(label)},singleLine=i>3)
    }
    AdaButton({ctrl.prepareTrial(plan=Routine(data[0],zone,data[4],data[5],data[6],data[1],data[2],data[3],data[7]))},Modifier.fillMaxWidth(),
        enabled=data.none{it.isBlank()}){Text("Review experiment")}
}

@Composable private fun LogPanel(ctrl:LifeController,s:LifeState,item:RoutineItem){
    AdaCard("Experiment",item.summary,AdaIcon.Loop,status=if(item.stopped)"Stopped" else if(item.review_due)"Review due" else "Running",
        tone=if(item.stopped)AdaTone.Quiet else if(item.review_due)AdaTone.Caution else AdaTone.Success){
        PlanText(item.plan)
        if(item.review_due)AdaCallout("Review date reached",icon=AdaIcon.Calendar)
        item.log.toSortedMap().forEach{(day,result)->AdaFact(day,result)}
        if(!item.stopped){
            var day by remember(item.record_id){mutableStateOf(LocalDate.now().toString())}
            AdaField(day,{day=it.take(10)},label={Text("Log or correct this day")},singleLine=true)
            AdaActions{listOf("met","missed","unchanged","worse").forEach{result->
                AdaOutlinedButton({ctrl.prepareTrial(item=item,day=day,outcome=result)}){Text("Review · "+result)}
            }}
            AdaTextButton({ctrl.prepareTrial(item=item)}){Text("Review stopping")}
        }
        AdaTextButton({ctrl.eraseReport(item.record_id,source="trials")}){Text("Review erasing trial and log")}
        s.remove?.takeIf{it.first.target_id==item.record_id}?.second?.let{v->
            v.matches.forEach{Text(it.title+" · "+it.id)}
            v.exclusions.forEach{AdaHint(it)}
            AdaButton({ctrl.eraseReport(item.record_id,true,"trials")},Modifier.fillMaxWidth()){Text("Erase reviewed records")}
            AdaTextButton(ctrl::trials){Text("Cancel removal")}
        }
    }
}

@Composable internal fun TrialPanel(ctrl:LifeController,s:LifeState,q:LifeQuery){
    var minutes by remember{mutableStateOf("420")}
    var weekends by remember{mutableStateOf(false)}
    val b=DayPattern(q.start,q.end,q.timezone,if(weekends)"weekends" else "weekdays",minutes.toIntOrNull()?:0)
    AdaCard("What works for me","Uses only reviewed feeling ratings and sleep on the dates above. Choose a comparison threshold in minutes.",AdaIcon.Pulse){
        AdaField(minutes,{minutes=it.filter(Char::isDigit).take(4)},label={Text("Recorded interval length")},singleLine=true)
        AdaToggle(weekends,"Compare weekends instead of weekdays",{weekends=it})
        AdaOutlinedButton({ctrl.compare(b)},Modifier.fillMaxWidth(),enabled=!s.busy && b.minutes in 1..1440){Text("Compare sleep and ratings")}
        if(s.comparing==b)s.compared?.let{v->
            Text(v.summary,style=MaterialTheme.typography.titleSmall)
            AdaCallout(v.caution,tone=AdaTone.Caution)
            AdaFact("Eligible",v.eligible.toString())
            AdaFact("Missing nights",v.missing_nights.toString())
            if(v.unmatched.isNotEmpty())AdaFact("Unpaired",v.unmatched.joinToString())
            v.pairs.forEach{x->AdaHint(x.day+" · "+x.minutes+" min · "+x.rating+"/5\n"+x.sleep_id+" v"+x.sleep_revision+"\n"+x.note_id+" v"+x.note_revision)}
            v.proposal?.let{Text(it)}
            AdaTextButton({s.access?.let{ctrl.open(it.scope_id)}}){Text("Dismiss this comparison")}
        }
    }
    var creating by remember{mutableStateOf(false)}
    val edit=s.reviewing
    if(edit!=null)AdaCard("Confirm · "+edit.action,icon=AdaIcon.Review,highlighted=true){
        val prior=s.trials.firstOrNull{it.record_id==edit.record_id}
        (edit.plan?:prior?.plan)?.let{PlanText(it)}
        edit.day?.let{Text(it+" · "+(prior?.log?.get(it)?:"no entry")+" → "+edit.result)}
        if(edit.action=="stop")AdaCallout("Stop and keep the log. No further observations will be added.",tone=AdaTone.Caution)
        AdaButton({ctrl.saveTrial(edit);creating=false},Modifier.fillMaxWidth()){Text("Confirm this change")}
        AdaTextButton(ctrl::trials){Text("Cancel")}
    }else{
        AdaCard("Optional experiment","Try one small change and log what happens.",AdaIcon.Loop){
            AdaTextButton(ctrl::trials){Text("Open my log")}
            AdaToggle(creating,"Prepare a new trial",{creating=it},switch=true)
            if(creating)PlanForm(ctrl,q.timezone)
        }
        s.trials.forEach{item->key(item.record_id){LogPanel(ctrl,s,item)}}
    }
}
