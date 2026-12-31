package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.time.Instant
import java.time.LocalDateTime
import java.util.UUID
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import org.junit.Test

private fun unexpectedReminder():AdaApi=java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader,arrayOf(AdaApi::class.java)){_,_,_->error("Unexpected call")} as AdaApi

@OptIn(ExperimentalCoroutinesApi::class)
class ReminderAnswersTest {
    private val scope=UUID.randomUUID()
    private val message="Remind me to call Mom tomorrow at 5"
    private val now=Instant.parse("2026-12-31T16:20:00Z")
    private val good=ReminderSuggestion(REMINDER_ASK,scope,"Call Mom","UTC","2027-01-01","2027-01-01T17:00",null,"once",1)

    private class Api(var reply:ApiResult<ReminderSuggestion>):AdaApi by unexpectedReminder() {
        val asked=mutableListOf<ReminderQuestion>()
        override suspend fun reminderSuggest(c:ConnectionCredential,id:UUID,b:ReminderQuestion):ApiResult<ReminderSuggestion>{asked+=b;return reply}
    }
    private val saved=mutableListOf<ScheduleDefinitionDto>()
    private var finish:((RemindResult)->Unit)?=null
    private fun TestScope.controller(api:AdaApi,on:Boolean=true)=ReminderAnswers(api,this,{fail()}){id,definition,done->
        assertEquals(scope,id);saved+=definition;finish=done
    }.also{it.attach(ConnectionCredential.parse("https://cards.example/","fixture",false)!!,on)}

    @Test fun nothingIsSavedUntilTheTapAndThenExactlyWhatIsShown()=runTest{
        val api=Api(ApiResult.Success(good))
        val ctrl=controller(api)
        assertTrue(ctrl.ask(scope," $message ","UTC"));runCurrent()
        assertEquals(ReminderQuestion("UTC",message),api.asked.single())
        assertEquals(ReminderStep.Choose,ctrl.state.value.step)
        assertTrue(saved.isEmpty())
        ctrl.edit("Call Mom about dinner")
        ctrl.set(now);ctrl.set(now)
        val d=saved.single()
        assertEquals(listOf("Call Mom about dinner","2027-01-01T17:00","UTC","once",1),listOf(d.text,d.start_local,d.timezone,d.frequency,d.count))
        assertEquals(480 to 1320,d.allowed_start to d.allowed_end)
        assertEquals(ReminderStep.Saving,ctrl.state.value.step)
        finish!!(RemindResult.Saved)
        assertEquals(ReminderStep.Saved,ctrl.state.value.step)
        assertFalse(ctrl.state.value.busy)
        assertFalse((ctrl.state.value.toString()+good+api.asked).contains("Mom"))
    }
    @Test fun aMissingOrPassedTimeMustBeChosen()=runTest{
        for((needs,past) in listOf("time" to false,"past" to true)){
            val ctrl=controller(Api(ApiResult.Success(good.copy(start_local=null,needs=needs))))
            ctrl.ask(scope,message,"UTC");runCurrent()
            assertEquals(past,ctrl.state.value.past)
            assertFalse(ctrl.ready());ctrl.set(now);assertTrue(saved.isEmpty())
        }
        val ctrl=controller(Api(ApiResult.Success(good.copy(start_local=null,needs="time"))))
        ctrl.ask(scope,message,"UTC");runCurrent()
        ctrl.at(LocalDateTime.parse("2026-12-31T16:00"));ctrl.set(now)
        assertTrue(saved.isEmpty() && ctrl.state.value.notice!!.contains("passed"))
        // Someone who picks 11 PM gets 11 PM.
        ctrl.at(LocalDateTime.parse("2027-01-01T23:00"));ctrl.set(now)
        assertEquals(1440,saved.single().allowed_end)
    }
    @Test fun aRefusedSaveKeepsTheReminderAndAnUnconfirmedOneCannotBeRepeated()=runTest{
        val ctrl=controller(Api(ApiResult.Success(good)))
        ctrl.ask(scope,message,"UTC");runCurrent()
        for(result in listOf(RemindResult.Off,RemindResult.Rejected,RemindResult.Failed)){
            ctrl.set(now);finish!!(result)
            assertEquals(ReminderStep.Choose,ctrl.state.value.step)
            assertNotNull(ctrl.state.value.notice);assertEquals("Call Mom",ctrl.state.value.text)
        }
        ctrl.set(now);ctrl.done();assertEquals(ReminderStep.Saving,ctrl.state.value.step)
        assertFalse(ctrl.ask(scope,message,"UTC"))
        finish!!(RemindResult.Unconfirmed)
        val before=saved.size
        ctrl.set(now);assertEquals(before,saved.size)
        ctrl.done();assertEquals(ReminderAnswerState(),ctrl.state.value)
    }
    @Test fun aLateSaveCannotReturnToAClearedCard()=runTest{
        val ctrl=controller(Api(ApiResult.Success(good)))
        ctrl.ask(scope,message,"UTC");runCurrent();ctrl.set(now)
        ctrl.clear();finish!!(RemindResult.Saved)
        assertEquals(ReminderAnswerState(),ctrl.state.value)
    }
    @Test fun wrongOrUnclearRepliesOfferNothingToSave()=runTest{
        val wrong=listOf(good.copy(scope_id=UUID.randomUUID()),good.copy(timezone="Asia/Tokyo"),good.copy(version="x"),good.copy(text=" "),
            good.copy(start_local="tomorrow"),good.copy(start_local=null),good.copy(needs="time"),good.copy(frequency="hourly"),good.copy(count=2),good.copy(day="Friday"))
        for(reply in wrong){
            val ctrl=controller(Api(ApiResult.Success(reply)))
            ctrl.ask(scope,message,"UTC");runCurrent()
            assertEquals(ReminderStep.Failed,ctrl.state.value.step)
            ctrl.set(now)
        }
        val ctrl=controller(Api(ApiResult.Failure(ApiFailure.Validation)))
        ctrl.ask(scope,message,"UTC");runCurrent()
        assertEquals(ReminderStep.Unclear,ctrl.state.value.step)
        assertFalse(controller(Api(ApiResult.Success(good)),on=false).ask(scope,message,"UTC"))
        assertTrue(saved.isEmpty())
    }
    @Test fun onlyRequestsForNewRemindersAreRecognised(){
        for(text in listOf(message,"Hey Ada, can you please remind me about the dentist on Friday","remind me in 20 minutes to stretch","Set a reminder for 8 pm",
            "Don’t let me forget the keys","Every Monday at 9 remind me to water the plants","Tomorrow remind me to call Bob","Remind me about my meeting tomorrow"))
            assertTrue(text,reminderRequest(text))
        for(text in listOf("Remind me what we decided","Remind me about what I said on Friday","Did you remind me to call Bob?","How do reminders work?",
            "Remind me why this matters","She asked me to remind her","Tell me a story",""))
            assertFalse(text,reminderRequest(text))
        assertEquals("Every day, 30 times",repeatLabel("daily",30));assertNull(repeatLabel("once",1))
    }
}
