package dev.ada.assistant.ui

import dev.ada.assistant.audio.clipDigest
import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import org.junit.Test

private fun closedStudyApi(): AdaApi = java.lang.reflect.Proxy.newProxyInstance(
    AdaApi::class.java.classLoader, arrayOf(AdaApi::class.java),
) { _, method, _ -> error("Unexpected test call: ${method.name}") } as AdaApi

private class StudyApi(val area: UUID, val document: DocumentUploadDto, val chunk: DocumentChunkDto) : AdaApi by closedStudyApi() {
    var reply: ApiResult<StudySuggestions> = ApiResult.Failure(ApiFailure.Busy(null), "study_unavailable")
    val asked = mutableListOf<SuggestQuestions>()
    val added = mutableListOf<NewCard>()
    override suspend fun studyAccess(c: ConnectionCredential, id: UUID, b: SourceConsent?) =
        ApiResult.Success(SourceAccess(STUDY, "study", area, 0, 1, 1, true, "review"))
    override suspend fun studyCards(c: ConnectionCredential, id: UUID) = ApiResult.Success(StudyCards(emptyList()))
    override suspend fun documentUploads(connection: ConnectionCredential, scope: UUID, limit: Int, offset: Int) = ApiResult.Success(listOf(document))
    override suspend fun documentChunks(connection: ConnectionCredential, id: UUID, limit: Int, offset: Int) = ApiResult.Success(listOf(chunk))
    override suspend fun studySuggest(c: ConnectionCredential, id: UUID, b: SuggestQuestions): ApiResult<StudySuggestions> { asked += b; return reply }
    override suspend fun studyAdd(c: ConnectionCredential, id: UUID, b: NewCard): ApiResult<StudyCard> {
        added += b
        return ApiResult.Success(StudyCard(UUID.randomUUID(), 1, b.topic, 1, 1, 2, "new", true, b.question))
    }
}

@OptIn(ExperimentalCoroutinesApi::class)
class StudyQuestionsTest {
    private val quote = "Mitosis makes 2 cells. Meiosis makes four cells."
    private val good = StudySuggestion("Cells", "How many cells does meiosis make?", "four")

    private fun TestScope.opened(): Pair<StudyController, StudyApi> {
        val area = UUID.randomUUID(); val source = UUID.randomUUID(); val version = UUID.randomUUID(); val upload = UUID.randomUUID()
        val document = DocumentUploadDto(upload, source, area, version, 1, "cells.txt", "text/plain", "h", 1, 0, null, "ready", null, 0, 0, chunk_count = 1)
        val chunk = DocumentChunkDto(UUID.randomUUID(), source, version, area, upload, 1, 0, quote.length, quote, "h", clipDigest(quote.toByteArray()), 1, 1)
        val api = StudyApi(area, document, chunk)
        val study = StudyController(api, this) { fail("Session must stay signed in") }
        study.bind(ConnectionCredential.parse("https://study.example/", "synthetic", false)!!, true)
        study.open(area); runCurrent()
        val access = study.state.value.a!!
        study.documents(access); runCurrent()
        study.pages(access, document, 0); runCurrent()
        assertEquals(listOf(chunk), study.state.value.chunks)
        return study to api
    }
    private fun answer(api: StudyApi, vararg items: StudySuggestion) =
        ApiResult.Success(StudySuggestions(api.chunk.id, api.chunk.quote_hash, items.toList()))

    @Test fun questionsAreAskedForByTapAndSavedOnlyAsAConfirmedCard() = runTest {
        val (study, api) = opened()
        val access = study.state.value.a!!
        study.suggest(access, api.chunk); runCurrent()
        assertTrue("A server without the feature is never asked", api.asked.isEmpty())
        study.writing = true
        api.reply = answer(api, good)
        study.suggest(access, api.chunk); runCurrent()
        assertEquals(listOf(good), study.state.value.suggestions)
        assertEquals(api.chunk.id, study.state.value.asked)
        assertTrue("A suggestion alone saves nothing", api.added.isEmpty())
        study.add(access, api.chunk, good.topic, 14, good.answer, false, good.question); runCurrent()
        assertEquals(good.question, api.added.single().question)
        assertFalse(adaJson.encodeToString(NewCard.serializer(), api.added.single().copy(question = null)).contains("question"))
    }

    @Test fun aFailureKeepsTheExcerptOpen() = runTest {
        val (study, api) = opened()
        study.writing = true
        for (reply in listOf(
            ApiResult.Failure(ApiFailure.Busy(null), "study_unavailable"), ApiResult.Failure(ApiFailure.Validation, "study_unclear"),
            ApiResult.Failure(ApiFailure.Conflict, "study_nothing_new"),
        )) {
            api.reply = reply
            study.suggest(study.state.value.a!!, api.chunk); runCurrent()
            val state = study.state.value
            assertNotNull(reply.code, state.notice)
            assertEquals(listOf(api.chunk), state.chunks)
            assertFalse(state.busy || state.failed)
        }
    }

    @Test fun aSuggestionThatIsNotInTheExcerptOrGivesItselfAwayIsRefused() = runTest {
        for (bad in listOf(good.copy(answer = "eight"), good.copy(answer = "cells"), good.copy(question = "Does it make four cells?"))) {
            val (study, api) = opened()
            study.writing = true
            api.reply = answer(api, good, bad)
            study.suggest(study.state.value.a!!, api.chunk); runCurrent()
            assertTrue(study.state.value.failed)
            assertTrue(study.state.value.suggestions.isEmpty())
        }
    }
}
