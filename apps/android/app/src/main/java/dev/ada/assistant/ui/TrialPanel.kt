package dev.ada.assistant.ui

import androidx.compose.material3.*
import androidx.compose.runtime.*
import dev.ada.assistant.data.*
import java.time.LocalDate

@Composable private fun PlanText(plan:Routine){
    Text(plan.question)
    Text("Baseline from "+plan.baseline+" · trial "+plan.start+" to "+plan.end+" · "+plan.timezone)
    Text("One change · "+plan.change)
    Text("Outcome · "+plan.outcome)
    Text("Stop when · "+plan.stop_rule)
    Text("Review · "+plan.review_day)
}

@Composable private fun PlanForm(ctrl:LifeController,zone:String){
    val today=remember{LocalDate.now()}
    val fields=listOf("My question","One reversible change","Outcome I will log","Stop rule","Baseline from","Trial starts","Trial ends","Review on")
    val data=remember{mutableStateListOf("","","","",today.minusDays(7).toString(),today.toString(),
        today.plusDays(6).toString(),today.plusDays(7).toString())}
    Text("Use the time zone above. Enter dates as YYYY-MM-DD. No goals or settings will change.")
    fields.forEachIndexed{i,label->
        OutlinedTextField(data[i],{data[i]=it.take(if(i<4)120 else 10)},label={Text(label)})
    }
    AdaTextButton({ctrl.prepareTrial(plan=Routine(data[0],zone,data[4],data[5],data[6],data[1],data[2],data[3],data[7]))},
        enabled=data.none{it.isBlank()}){Text("Review experiment")}
}

@Composable private fun LogPanel(ctrl:LifeController,s:LifeState,item:RoutineItem){
    PlanText(item.plan)
    Text(item.summary)
    if(item.review_due)Text("Review date reached")
    item.log.toSortedMap().forEach{(day,result)->Text(day+" · "+result)}
    if(item.stopped)Text("Stopped")
    else{
        var day by remember(item.record_id){mutableStateOf(LocalDate.now().toString())}
        OutlinedTextField(day,{day=it.take(10)},label={Text("Log or correct this day")})
        listOf("met","missed","unchanged","worse").forEach{result->
            AdaTextButton({ctrl.prepareTrial(item=item,day=day,outcome=result)}){Text("Review · "+result)}
        }
        AdaTextButton({ctrl.prepareTrial(item=item)}){Text("Review stopping")}
    }
    AdaTextButton({ctrl.eraseReport(item.record_id,source="trials")}){Text("Review erasing trial and log")}
    s.remove?.takeIf{it.first.target_id==item.record_id}?.second?.let{v->
        v.matches.forEach{Text(it.title+" · "+it.id)}
        v.exclusions.forEach{Text(it)}
        AdaButton({ctrl.eraseReport(item.record_id,true,"trials")}){Text("Erase reviewed records")}
        AdaTextButton(ctrl::trials){Text("Cancel removal")}
    }
}

@Composable internal fun TrialPanel(ctrl:LifeController,s:LifeState,q:LifeQuery){
    AdaSectionHeading("What works for me")
    var minutes by remember{mutableStateOf("420")}
    var weekends by remember{mutableStateOf(false)}
    Text("Uses only reviewed feeling ratings and sleep on the dates above. Choose a comparison threshold in minutes.")
    OutlinedTextField(minutes,{minutes=it.filter(Char::isDigit).take(4)},label={Text("Recorded interval length")})
    AdaToggle(weekends,"Compare weekends instead of weekdays",{weekends=it})
    val b=DayPattern(q.start,q.end,q.timezone,if(weekends)"weekends" else "weekdays",minutes.toIntOrNull()?:0)
    AdaTextButton({ctrl.compare(b)},enabled=!s.busy && b.minutes in 1..1440){Text("Compare sleep and ratings")}
    if(s.comparing==b)s.compared?.let{v->
        Text(v.summary)
        Text(v.caution)
        Text("Eligible · "+v.eligible+" · missing nights · "+v.missing_nights)
        Text("Unpaired · "+v.unmatched.joinToString())
        v.pairs.forEach{x->Text(x.day+" · "+x.minutes+" min · "+x.rating+"/5\n"+x.sleep_id+" v"+x.sleep_revision+"\n"+x.note_id+" v"+x.note_revision)}
        v.proposal?.let{Text(it)}
        AdaTextButton({s.access?.let{ctrl.open(it.scope_id)}}){Text("Dismiss this comparison")}
    }
    AdaSectionHeading("Optional experiment")
    AdaTextButton(ctrl::trials){Text("Open my log")}
    var creating by remember{mutableStateOf(false)}
    val edit=s.reviewing
    if(edit!=null){
        val prior=s.trials.firstOrNull{it.record_id==edit.record_id}
        (edit.plan?:prior?.plan)?.let{PlanText(it)}
        Text("Confirm · "+edit.action)
        edit.day?.let{Text(it+" · "+(prior?.log?.get(it)?:"no entry")+" → "+edit.result)}
        if(edit.action=="stop")Text("Stop and keep the log. No further observations will be added.")
        AdaButton({ctrl.saveTrial(edit);creating=false}){Text("Confirm this change")}
        AdaTextButton(ctrl::trials){Text("Cancel")}
    }else{
        AdaToggle(creating,"Prepare a new trial",{creating=it})
        if(creating)PlanForm(ctrl,q.timezone)
        s.trials.forEach{item->key(item.record_id){LogPanel(ctrl,s,item)}}
    }
}