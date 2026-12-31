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
            if(b==null)return ApiResult.Success(grant)
            choices+=b
            return ApiResult.Success(grant.copy(enabled=b.enabled,revision=b.expected_revision+1,account_id=b.account_id,days=b.days,voice=b.voice,
                expires_at=b.expires_at,last_operation=b.operation_id))
        }
        val choices=mutableListOf<ConnectedChoice>()
        var accounts=listOf(ConnectedAccount(account,"calendar","Demo"))
        override suspend fun accounts(c:ConnectionCredential,id:UUID):ApiResult<List<ConnectedAccount>> =ApiResult.Success(accounts)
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
        assertTrue("Asking must never change a permission",off.choices.isEmpty() && quiet.choices.isEmpty())
        val spoken=Api(grant(voice=true))
        val third=controller(spoken)
        assertTrue(third.ask(scope,question,true));runCurrent()
        assertEquals("voice",spoken.asked.single().origin)
        assertFalse(controller(spoken,on=false).ask(scope,question,false))
    }
    @Test fun onlyCalendarQuestionsAreTaken()=runTest{
        val ctrl=controller(Api(grant()))
        for(text in listOf("","Tell me a story","What is up today?","What is happening in the world this week?","What about Friday?","I have a lot on my plate today"))
            assertFalse(text,ctrl.ask(scope,text,false))
        assertEquals(CalendarStep.Idle,ctrl.state.value.step)
        for(text in listOf("When is my next meeting?","Hey, what’s in for tomorrow?","what's in for day after tomorrow","What’s my schedule for next 15 days?",
            "Hey Ada, what is on for this weekend","What do I have on Friday?","Do I have anything planned next week?","Am I free on Saturday afternoon?","what's coming up in the next 10 days"))
            assertTrue(text,calendarQuestion(text))
    }
    @Test fun everyQuestionGetsAReplyInWordsEvenWhenAdaCannotLook()=runTest{
        val api=Api(grant())
        val ctrl=controller(api)
        for((text,step) in listOf("Read my inbox" to CalendarStep.Elsewhere,"Compare my calendar with Gmail" to CalendarStep.Elsewhere,
            "my calendar "+"x".repeat(500) to CalendarStep.Long)){
            assertTrue(ctrl.ask(scope,text,false));runCurrent()
            assertEquals(step,ctrl.state.value.step)
            assertEquals("The words are kept, so they can still be sent",text,ctrl.state.value.question)
            assertTrue(calendarReply(ctrl.state.value).isNotBlank())
        }
        assertTrue(api.asked.isEmpty())
        api.failure=ApiFailure.Validation
        ctrl.ask(scope,"Add lunch to my calendar",false);runCurrent()
        assertTrue(calendarReply(ctrl.state.value).startsWith("I can’t add, move or delete events yet"))
        api.failure=ApiFailure.Busy(null)
        ctrl.ask(scope,question,true.not());runCurrent()
        assertEquals(CalendarStep.Failed,ctrl.state.value.step)
        api.failure=null
        ctrl.again();runCurrent()
        assertEquals(CalendarStep.Answered,ctrl.state.value.step)
        assertEquals(question,ctrl.state.value.question)
    }
    @Test fun oneSafeTapInChatAllowsReadingAndAnswersTheSameQuestion()=runTest{
        for((start,spoken) in listOf(grant(on=false) to false,grant() to true)){
            val api=Api(start)
            val ctrl=controller(api)
            ctrl.ask(scope,question,spoken);runCurrent()
            assertTrue(ctrl.canAllow())
            ctrl.allow{false};runCurrent()
            assertTrue(api.choices.isEmpty() && api.asked.isEmpty())
            ctrl.allow{true};runCurrent()
            val choice=api.choices.single()
            assertEquals(listOf(true,true,31,3,account),listOf(choice.enabled,choice.voice,choice.days,choice.expected_revision,choice.account_id))
            assertTrue(choice.expires_at<=System.currentTimeMillis()+30*OBS_DAY)
            assertEquals(CalendarStep.Answered,ctrl.state.value.step)
            assertEquals(listOf(question,4,if(spoken)"voice" else "typed"),api.asked.single().let{listOf(it.question,it.expected_revision,it.origin)})
        }
        // Without exactly one calendar account the choice belongs on its own page.
        val none=Api(grant(on=false)).apply{accounts=listOf(ConnectedAccount(account,"gmail","Demo"))}
        val ctrl=controller(none)
        ctrl.ask(scope,question,false);runCurrent()
        assertEquals(CalendarStep.Off,ctrl.state.value.step)
        assertFalse(ctrl.canAllow())
        ctrl.allow{true};runCurrent()
        assertTrue(none.choices.isEmpty())
    }
    @Test fun aLongerPeriodKeepsTheVoiceChoiceAsItWas()=runTest{
        val api=Api(grant()).apply{change={it.copy(days=minOf(15,if(choices.isEmpty())7 else 31),asked_days=15)}}
        val ctrl=controller(api)
        ctrl.ask(scope,"What’s my schedule for next 15 days?",false);runCurrent()
        assertTrue(calendarReply(ctrl.state.value).contains("the first 7 of the 15 days"))
        assertTrue(ctrl.canAllow())
        ctrl.allow{true};runCurrent()
        assertFalse(api.choices.single().voice)
        assertEquals(15,ctrl.state.value.answer!!.days)
        assertFalse(ctrl.canAllow())
    }
    @Test fun answersStayInTheChatAndAShortFollowUpIsUnderstood()=runTest{
        val api=Api(grant())
        val ctrl=controller(api)
        val before=UUID.randomUUID()
        ctrl.ask(scope,question,false,after=before);runCurrent()
        assertTrue(ctrl.ask(scope,"And what about Friday?",false,after=before));runCurrent()
        val kept=ctrl.state.value.earlier.single()
        assertEquals(before to question,kept.after to kept.question)
        assertTrue(kept.reply.contains("Sensitive"))
        assertFalse((ctrl.state.value.toString()+kept).contains("Sensitive"))
        // An ordinary message in between ends the subject but keeps the answers.
        ctrl.settle()
        assertEquals(2,ctrl.state.value.earlier.size)
        assertFalse(ctrl.ask(scope,"What about Friday?",false))
        ctrl.clear()
        assertEquals(CalendarAnswerState(),ctrl.state.value)
    }
    @Test fun repliesAreNormalSentences(){
        val today=LocalDate.parse("2026-12-31")
        fun reply(day:String,days:Int,vararg lines:String,change:(CalendarAnswer)->CalendarAnswer={it})=calendarReply(CalendarAnswerState(CalendarStep.Answered,
            answer=change(CalendarAnswer(scope,account,account,"read","Demo","UTC",0,1,day,days,days,lines=lines.toList()))),today,Locale.UK)
        val dentist="2027-01-01T09:00Z to 2027-01-01T10:30Z · confirmed · Dentist"
        val holiday="2027-01-01 to 2027-01-02 · confirmed · Holiday"
        val trip="2027-01-04T08:00Z to 2027-01-04T09:00Z · confirmed · Bus"
        assertEquals("You have nothing on your calendar tomorrow.",reply("2027-01-01",1,"No matching events in the returned data."))
        assertEquals("You have one thing tomorrow: Dentist, 09:00 to 10:30.",reply("2027-01-01",1,dentist))
        assertEquals("You have 2 things tomorrow:\n• Holiday, all day\n• Dentist, 09:00 to 10:30",reply("2027-01-01",1,holiday,dentist))
        val many=reply("2026-12-31",15,dentist,trip)
        assertEquals("You have 2 things in the next 15 days.\n\nTomorrow:\n• Dentist, 09:00 to 10:30\n\nMonday, 4 January:\n• Bus, 08:00 to 09:00",many)
        assertEquals("You have 2 things in the next 15 days. Tomorrow: Dentist, 09:00 to 10:30. Monday, 4 January: Bus, 08:00 to 09:00.",spokenCalendarReply(many))
        assertEquals("You have 2 things in the next 15 days. Tomorrow: Dentist, 09:00 to 10:30. The rest is on your screen.",spokenCalendarReply(many,1))
        assertEquals("You had one thing yesterday: Bus, 08:00 to 09:00.",reply("2026-12-30",1,"2026-12-30T08:00Z to 2026-12-30T09:00Z · confirmed · Bus"))
        assertEquals("I found nothing about “Ana” on your calendar on Friday, 8 January.",reply("2027-01-08",1){it.copy(words="Ana")})
        assertTrue("A partial read never claims a free day",reply("2027-01-01",1){it.copy(partial=true)}.startsWith("I couldn’t read everything"))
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
        ctrl.settle()
        assertTrue("Mail is never kept",ctrl.state.value.earlier.isEmpty())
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
