package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.time.LocalDate
import java.util.Locale
import java.util.UUID
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class CalendarAnswersTest {
    private val scope=UUID.randomUUID()
    private val account=UUID.randomUUID()
    private val question="What’s on my calendar on Friday? Sensitive"

    private open inner class Api(val grant:ConnectedGrant):AdaApi by unexpected() {
        val asked=mutableListOf<CalendarQuestion>()
        val dismissed=mutableListOf<UUID>()
        var change:(CalendarAnswer)->CalendarAnswer={it}
        var failure:ApiFailure?=null
        var gate:CompletableDeferred<Unit>?=null
        override suspend fun calendarGrant(c:ConnectionCredential,id:UUID,b:ConnectedChoice?):ApiResult<ConnectedGrant>{
            assertNull("Asking must never change a permission",b)
            return ApiResult.Success(grant)
        }
        override suspend fun calendarAsk(c:ConnectionCredential,id:UUID,b:CalendarQuestion):ApiResult<CalendarAnswer>{
            asked+=b
            gate?.await()
            failure?.let{return ApiResult.Failure(it)}
            val now=System.currentTimeMillis()
            return ApiResult.Success(change(CalendarAnswer(id,b.operation_id,b.account_id,"read","Demo",b.timezone,now,now+110000,
                "2027-01-01",1,1,lines=listOf("2027-01-01T09:00-07:00 to 2027-01-01T10:00-07:00 · confirmed · Sensitive"))))
        }
        override suspend fun dismissCard(c:ConnectionCredential,id:UUID,op:UUID):ApiResult<PrivateCard>{
            dismissed+=op
            return ApiResult.Failure(ApiFailure.NotFound)
        }
    }
    private fun grant(on:Boolean=true,voice:Boolean=false)=ConnectedGrant(CONNECTED,scope,"calendar",0,0,3,on,"",account,7,voice,
        System.currentTimeMillis()+200000,"Demo")
    private fun TestScope.controller(api:AdaApi,on:Boolean=true)=CalendarAnswers(api,this){fail()}.also{
        val c=ConnectionCredential.parse("https://cards.example/","fixture",false)!!
        c.dataEpoch=0
        it.attach(c,on)
    }

    @Test fun oneQuestionShowsOneAnswerAndClears()=runTest{
        val api=Api(grant())
        val ctrl=controller(api)
        assertTrue(ctrl.ask(scope,"  $question ",false,"America/Phoenix"));runCurrent()
        val body=api.asked.single()
        assertEquals(listOf(question,"typed","America/Phoenix",3),listOf(body.question,body.origin,body.timezone,body.expected_revision))
        assertEquals(CalendarStep.Answered,ctrl.state.value.step)
        assertFalse(ctrl.state.value.busy)
        assertFalse((ctrl.state.value.toString()+body+ctrl.state.value.answer).contains("Sensitive"))
        ctrl.clear();runCurrent()
        assertEquals(CalendarAnswerState(),ctrl.state.value)
        assertTrue(api.dismissed.isEmpty())
    }
    @Test fun permissionIsNeededBeforeTheQuestionLeavesThePhone()=runTest{
        val off=Api(grant(on=false))
        val first=controller(off)
        assertTrue(first.ask(scope,question,false));runCurrent()
        assertEquals(CalendarStep.Off,first.state.value.step)
        val quiet=Api(grant())
        val second=controller(quiet)
        assertTrue(second.ask(scope,question,true));runCurrent()
        assertEquals(CalendarStep.VoiceOff,second.state.value.step)
        assertTrue(off.asked.isEmpty() && quiet.asked.isEmpty())
        val spoken=Api(grant(voice=true))
        val third=controller(spoken)
        assertTrue(third.ask(scope,question,true));runCurrent()
        assertEquals("voice",spoken.asked.single().origin)
        assertFalse(controller(spoken,on=false).ask(scope,question,false))
    }
    @Test fun onlyCalendarQuestionsAreTaken()=runTest{
        val ctrl=controller(Api(grant()))
        for(text in listOf("","Tell me a story","Read my inbox","Compare my calendar with Gmail","What are my e-mails about?","my calendar "+"x".repeat(500)))
            assertFalse(text,ctrl.ask(scope,text,false))
        assertEquals(CalendarStep.Idle,ctrl.state.value.step)
        assertTrue(calendarQuestion("When is my next meeting?"))
    }
    @Test fun wrongOrUnclearRepliesShowNoEvents()=runTest{
        val changes=listOf<(CalendarAnswer)->CalendarAnswer>(
            {it.copy(account_id=UUID.randomUUID())},{it.copy(operation_id=UUID.randomUUID())},{it.copy(scope_id=UUID.randomUUID())},
            {it.copy(days=8,asked_days=8)},{it.copy(days=3)},{it.copy(day="Friday")},{it.copy(timezone="UTC+1")},
            {it.copy(expires_at=it.observed_at+130000)},{it.copy(state="created")},{it.copy(state="approval")},{it.copy(lines=List(21){"x"})})
        for(change in changes){
            val api=Api(grant()).apply{this.change=change}
            val ctrl=controller(api)
            ctrl.ask(scope,question,false);runCurrent()
            assertEquals(CalendarStep.Failed,ctrl.state.value.step)
            assertNull(ctrl.state.value.answer)
        }
        val api=Api(grant()).apply{failure=ApiFailure.Validation}
        val ctrl=controller(api)
        ctrl.ask(scope,question,false);runCurrent()
        assertEquals(CalendarStep.Unclear,ctrl.state.value.step)
        api.failure=ApiFailure.Busy(null)
        ctrl.ask(scope,question,false);runCurrent()
        assertEquals(CalendarStep.Failed,ctrl.state.value.step)
    }
    @Test fun stoppingDropsALateAnswerAndTellsTheServer()=runTest{
        val api=Api(grant()).apply{gate=CompletableDeferred()}
        val ctrl=controller(api)
        ctrl.ask(scope,question,false);runCurrent()
        assertTrue(ctrl.state.value.busy)
        ctrl.clear()
        api.gate!!.complete(Unit);runCurrent()
        assertEquals(CalendarAnswerState(),ctrl.state.value)
        assertEquals(listOf(api.asked.single().operation_id),api.dismissed)
    }
    @Test fun googleApprovalNeedsASafeTap()=runTest{
        val prompt=ProviderPrompt(UUID.randomUUID(),"Check","Allow?")
        var decisions=0
        val api=object:Api(grant()){
            override suspend fun providerAnswer(c:ConnectionCredential,id:UUID,op:UUID,b:ProviderChoice):ApiResult<PrivateCard>{
                decisions++
                assertEquals("allow_once",b.choice)
                val now=System.currentTimeMillis()
                return ApiResult.Success(PrivateCard(id,op,account,"read","Demo","UTC",now,now+90000,listOf("done")))
            }
        }
        api.change={it.copy(state="approval",challenge=prompt,lines=emptyList())}
        val ctrl=controller(api)
        ctrl.ask(scope,question,false);runCurrent()
        val shown=ctrl.state.value.answer!!
        ctrl.decide(shown,true){false};runCurrent()
        assertEquals(0,decisions)
        ctrl.decide(shown,true){true};runCurrent()
        assertEquals(1,decisions)
        assertEquals(listOf("done"),ctrl.state.value.answer!!.lines)
        assertNull(ctrl.state.value.answer!!.challenge)
    }
    @Test fun eventLinesReadNaturally(){
        fun plain(line:String)=calendarEntry(line,Locale.UK)
        assertEquals(CalendarEntry(LocalDate.parse("2027-01-01"),"09:00 to 10:30","Dentist · room 2"),
            plain("2027-01-01T09:00-07:00 to 2027-01-01T10:30-07:00 · confirmed · Dentist · room 2"))
        assertEquals("09:00 to Saturday, 2 January, 01:00",plain("2027-01-01T09:00-07:00 to 2027-01-02T01:00-07:00 · confirmed · Trip").time)
        assertEquals("09:00",plain("2027-01-01T09:00Z to 2027-01-01T09:00Z · confirmed · Pill").time)
        assertEquals(CalendarEntry(LocalDate.parse("2027-01-01"),"All day","Holiday (tentative)"),plain("2027-01-01 to 2027-01-02 · tentative · Holiday"))
        assertEquals("All day until Sunday, 3 January",plain("2027-01-01 to 2027-01-04 · confirmed · Trip").time)
        assertEquals(CalendarEntry(null,null,"something else"),plain("something else"))
    }
}

private fun unexpected():AdaApi=java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader,arrayOf(AdaApi::class.java)){_,_,_->error("Unexpected call")} as AdaApi
