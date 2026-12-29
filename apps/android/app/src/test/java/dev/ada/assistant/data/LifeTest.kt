package dev.ada.assistant.data

import java.util.UUID
import org.junit.Test
import org.junit.Assert.*

class LifeTest {
    @Test fun trialLogMustMatchReviewedDay(){
        val plan=Routine("Question","UTC","2026-01-01","2026-01-02","2026-01-03","Step","Count","Stop","2026-01-04")
        val id=UUID.randomUUID()
        val change=RoutineWrite(UUID.randomUUID(),0,0,1,"record",1,id,day=plan.start,result="unchanged")
        val trial=RoutineItem(id,2,plan,false,false,mapOf(plan.start to "unchanged"),"Evidence")
        assertTrue(trial.matches(change))
        assertFalse(trial.matches(change.copy(result="met")))
        assertFalse(trial.matches(change.copy(revision=2)))
        assertFalse(trial.toString().contains("Question"))
    }

    @Test fun noReportExportForAnotherDraft(){
        val r=Recap("e".repeat(64),"Synthetic",listOf(),listOf())
        val id=UUID.randomUUID()
        val preview=ExportReview("folder/summary-$id.txt","Synthetic","Warning",1,"f".repeat(64))
        assertTrue(preview.matches(r,id))
        assertFalse(preview.copy(text="Changed").matches(r,id))
        assertFalse(preview.matches(r,UUID.randomUUID()))
        assertFalse(r.toString().contains("Synthetic"))
    }

    @Test fun pageBoundToSourcesAndSnapshot(){
        val q=LifeQuery("2024-01-01","2024-01-01","UTC",listOf("notes"))
        val fact=LifeFact("notes",UUID.randomUUID(),1,1,q.start,"owner","Hidden","sample")
        val page=LifePage(listOf(fact),listOf(q.start),emptyList(),emptyList(),mapOf("notes" to Coverage(1,1,0)),"e".repeat(64))
        assertTrue(page.matches(q))
        assertFalse(page.matches(q.copy(expected_snapshot="f".repeat(64))))
        assertFalse(page.matches(q.copy(sources=listOf("energy"))))
        assertFalse(page.toString().contains("sample"))
    }

    @Test fun cardMustMatchSelection(){
        val id=UUID.randomUUID()
        val q=MeetingRequest("Test",id)
        val item=HistoryObservation(id,"people",1,"Test","private",true,1)
        val card=MeetingCard(profile=item,notes_enabled=false)
        assertTrue(card.matches(q))
        assertFalse(card.matches(q.copy(person_id=null)))
        assertFalse(card.copy(profile=item.copy(record_id=UUID.randomUUID())).matches(q))
        assertFalse(card.copy(commitments=listOf(item)).matches(q))
        assertFalse(card.toString().contains("private"))
    }
}