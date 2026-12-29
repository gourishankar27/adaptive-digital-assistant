package dev.ada.assistant.data

import org.junit.Assert.*
import org.junit.Test

class LocalListeningTest {
    private val sample=LocalTrack("fixture1","Example","Synthetic")
    private val meter=ListeningMeter()
    @Test fun allowedActiveOnlyAndGapsDoNotCount(){
        var reads=0
        fun tick(t:Long,valid:Boolean=true,play:Boolean=true,seek:Boolean=false){
            meter.tick(t,100000+t,valid,play,seek){reads++;sample}
        }
        tick(0,false);tick(100,play=false);tick(200,seek=true)
        assertEquals(0,reads)
        tick(300);tick(800);tick(1300,play=false)
        tick(1600);tick(1800);tick(1900,seek=true);tick(2000);tick(7000);tick(7200)
        tick(7300,false)
        val page=meter.finish()!!
        assertEquals(listOf(500L,200L,200L),page.rows.map{it.played_ms})
        assertEquals(LOCAL_PLAYER,page.origin)
        assertNull(meter.finish())
    }
    @Test fun changeClockMissingOrRevoked(){
        meter.tick(0,11000,true,true){sample}
        meter.tick(100,11100,true,true){sample.copy(id="next")}
        meter.tick(200,9100,true,true){sample}
        meter.tick(300,9200,true,true){null}
        assertNull(meter.finish())
        meter.tick(400,9300,true,true){sample}
        meter.tick(500,9400,true,true){sample}
        meter.clear()
        assertNull(meter.finish())
        assertFalse(sample.toString().contains("Example"))
    }
    @Test fun syntheticArchiveMinimizesBeforeReview(){
        val fixture="""{"format":"ada-local-fixture-v1","rows":[{"end_ms":82000,"played_ms":12000,"title":"Example","artist":"Synthetic","track_id":"fixture1","device":"trap","location":"trap"}]}"""
        val r=localArchive(fixture,85000)!!
        assertEquals(70000L,r.from)
        assertEquals("archive",r.rows.single().input_kind)
        assertEquals(r,localArchive(fixture,85000))
        assertFalse(adaJson.encodeToString(SensorReading.serializer(),r.rows.single()).contains("trap"))
        assertNull(localArchive(fixture.replace("ada-local-fixture-v1","unrelated"),85000))
        assertNull(localArchive(fixture.replace("12000","120000"),85000))
        assertNull(localArchive(fixture,50000))
    }
}
