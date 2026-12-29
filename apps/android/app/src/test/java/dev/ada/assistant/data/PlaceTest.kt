package dev.ada.assistant.data

import java.util.UUID
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

private class PlaceDisk:SessionDisk {
    var data:ByteArray?=null
    override fun read(maxBytes:Int)=data?.copyOf()
    override fun write(bytes:ByteArray){data=bytes.copyOf()}
    override fun delete(){data=null}
}
private class PlaceKey:SessionKeys {
    private var key:SecretKey?=null
    override fun existing()=key
    override fun create()=KeyGenerator.getInstance("AES").apply{init(256)}.generateKey().also{key=it}
    override fun delete(){key=null}
}
class PlaceTest {
    private val area=NamedPlace("A","Demo","home",0.0,0.0,125)
    @Test fun noActionFromAnArrival(){
        val shop=area.copy(kind="shop",items=listOf("First","Second"))
        assertNull(shop.prompt(false,false))
        assertEquals("First",shop.prompt(true,false))
        assertEquals("Second",shop.complete().prompt(true,false))
        assertNull(shop.complete().complete().prompt(true,false))
        assertNull(area.copy(kind="sensitive").prompt(true,false))
        assertNotNull(area.copy(kind="sensitive",neutral=true).prompt(true,false))
        assertNull(area.copy(kind="work").prompt(true,true))
        assertNull(area.copy(kind="gym").prompt(true,false))
        assertNotNull(area.copy(kind="gym").prompt(true,true))
        assertNotNull(area.copy(kind="study").prompt(true,false))
        assertNull(area.copy(kind="travel").prompt(true,false))
    }
    @Test fun driftOverlapAndNoSignal(){
        val only=PlaceBook(true,true,listOf(area))
        val fix=LocalFix(0.0,0.0,10.0,500)
        assertEquals("A",only.within(fix,510))
        assertNull(only.within(fix,30501))
        assertNull(only.within(fix.copy(accuracy=140.0),510))
        assertNull(only.within(fix.copy(lat=0.0011),510))
        assertNull(only.copy(places=listOf(area,area.copy(id="B",label="Other"))).within(fix,510))
        assertNull(only.copy(enabled=false).within(fix,510))
    }
    @Test fun repeatedCluesNeverSubstituteForIndependentEvidence(){
        val inference=PlaceInference()
        val signals=listOf(Clue("place","home",0),Clue("network","home",0))
        assertEquals("public",inference.sample(signals,0,false).mode)
        for(i in 1..5)assertEquals("public",inference.sample(signals.map{it.copy(at=i*10000L)},i*10000L,false).mode)
        val current=signals.map{it.copy(at=60000L)}
        assertEquals("home",inference.sample(current,60000,false).mode)
        assertEquals("public",inference.sample(current,60001,true).mode)
        assertEquals("public",inference.sample(listOf(current.first(),current.first()),60002,false).mode)
        assertEquals("public",inference.sample(current+Clue("network","work",60000),60003,false).mode)
        assertEquals("public",inference.sample(current,160000,false).mode)
    }
    @Test fun encryptedBookDiesWithOwnerAndDeletionClearsHistory()=runTest{
        val disk=PlaceDisk()
        val crypto=AesGcmSessionCipher(PlaceKey())
        val store=EncryptedSessionStore(disk,crypto,true)
        val owner=SessionIdentity("https://fixture.invalid/",UUID.randomUUID())
        store.saveCredential(StoredCredential(owner,"fixture"))
        val book=PlaceBook(true,true,listOf(area)).visit("A",800)
        store.savePlaces(owner,0,null,book)
        assertFalse(String(disk.data!!).contains("Demo"))
        val restored=EncryptedSessionStore(disk,crypto,true)
        assertEquals(book,restored.places(owner,0))
        assertNull(restored.places(owner,1))
        try { restored.savePlaces(owner,0,null,book);fail() }catch(_:SessionStorageException){}
        val empty=book.remove("A")
        assertTrue(empty.visits.isEmpty())
        restored.savePlaces(owner,0,book,empty)
        restored.saveCredential(StoredCredential(owner.copy(owner=UUID.randomUUID()),"other"))
        assertNull(restored.places(owner,0))
    }
}