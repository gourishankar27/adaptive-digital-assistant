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
    private inner class MailApi(private val mail:ConnectedGrant):Api(mail) {
        override suspend fun calendarGrant(c:ConnectionCredential,id:UUID,b:ConnectedChoice?):ApiResult<ConnectedGrant> =error("Mail must not open the calendar")
        override suspend fun mailGrant(c:ConnectionCredential,id:UUID,b:ConnectedChoice?):ApiResult<ConnectedGrant>{
            assertNull("Asking must never change a permission",b)
            return ApiResult.Success(mail)
        }
        override suspend fun mailAsk(c:ConnectionCredential,id:UUID,b:CalendarQuestion):ApiResult<CalendarAnswer>{
            asked+=b
            val now=System.currentTimeMillis()
            return ApiResult.Success(change(CalendarAnswer(id,b.operation_id,b.account_id,"partial","Demo",b.timezone,now,now+110000,
                "2026-12-28",4,4,lines=listOf("Message 1 · x"),partial=true,sender="Ana")))
        }
    }
    @Test fun aMailQuestionUsesOnlyTheMailPermission()=runTest{
        val on=grant().copy(source="gmail")
        val api=MailApi(on)
        val ctrl=controller(api)
        assertFalse("Mail stays off until the server offers it",ctrl.ask(scope,"Any mail from Ana this week?",false))
        ctrl.attach(ConnectionCredential.parse("https://cards.example/","fixture",false)!!.also{it.dataEpoch=0},true,mail=true)
        assertTrue(ctrl.ask(scope,"Any mail from Ana this week?",false));runCurrent()
        val state=ctrl.state.value
        assertEquals(CalendarStep.Answered,state.step)
        assertTrue(state.mail)
        assertEquals("Ana",state.answer!!.sender)
        // A reply about the calendar permission is not accepted for mail.
        val wrong=controller(MailApi(grant()))
        wrong.attach(ConnectionCredential.parse("https://cards.example/","fixture",false)!!.also{it.dataEpoch=0},true,mail=true)
        wrong.ask(scope,"Check my inbox",false);runCurrent()
        assertEquals(CalendarStep.Failed,wrong.state.value.step)
    }
    @Test fun onlyQuestionsAboutReceivedMailAreTaken(){
        for(text in listOf("Any mail from Ana this week?","Do I have any new emails?","What did my professor email me yesterday?","Check my inbox",
            "Hey Ada, show mail from the bank","Is there an email about the lab schedule?","can you read my email","Did any mail come today?"))
            assertTrue(text,mailQuestion(text))
        for(text in listOf("I got an email from my boss that upset me","Write an email to my professor","How do I answer the email from Sam?",
            "What should I say in my email?","Send an email to Ana","Delete all mail from Amazon","What is e-mail?","Is Gmail better than Outlook?",
            "Compare my calendar with my inbox","My email is not working","What do I have today?"))
            assertFalse(text,mailQuestion(text))
    }
    @Test fun aMailLineIsReadableAndAnythingElseIsShownUnchanged(){
        val e=mailEntry("Message 1 · 2026-12-29T10:05-07:00 · Ana <ana@example.invalid> · Trip · plan\nExtract · We leave at 9. Bring food.",Locale.UK)
        assertEquals(listOf("Ana <ana@example.invalid>","Trip · plan","We leave at 9. Bring food."),listOf(e.sender,e.subject,e.extract))
        assertTrue(e.time!!.startsWith("Tuesday, 29 December"))
        assertEquals("Message 1 · odd",mailEntry("Message 1 · odd").subject)
    }
}

private fun unexpected():AdaApi=java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader,arrayOf(AdaApi::class.java)){_,_,_->error("Unexpected call")} as AdaApi
