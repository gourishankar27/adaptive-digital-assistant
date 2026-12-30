package dev.ada.assistant

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.lifecycle.ViewModelProvider
import androidx.test.platform.app.InstrumentationRegistry
import dev.ada.assistant.ui.ChatViewModel
import dev.ada.assistant.ui.ChatDestination
import dev.ada.assistant.data.CHAT_LIBRARY
import dev.ada.assistant.data.AndroidSessionStore
import java.io.File
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

/** Separate emulator application, loopback fixture only. */
class ConversationLibraryHttpTest {
    @get:Rule val compose = createAndroidComposeRule<MainActivity>()
    @Test fun privateAndIncognitoStayOutOfNormalChat() {
        val context=InstrumentationRegistry.getInstrumentation().targetContext
        val file=File(context.filesDir,"foundation-test-token")
        assumeTrue(file.isFile && context.packageName.startsWith("dev.ada.validation."))
        val vm=ViewModelProvider(compose.activity)[ChatViewModel::class.java]
        compose.runOnIdle {vm.connect(fixtureOrigin(),file.readText().trim())}
        compose.waitUntil(30000){vm.state.value.capabilities?.conversation_library==CHAT_LIBRARY}
        compose.onNodeWithText("Chat library",substring=true).performClick()
        compose.waitUntil(20000){vm.library.value?.page?.protocol==1}
        listOf("Normal", "Private", "Incognito").forEach {
            compose.onNodeWithText(it).assertIsDisplayed().assertHasClickAction().assertHeightIsAtLeast(androidx.compose.ui.unit.Dp(48f))
        }
        compose.onNodeWithText("Manage groups").performClick()
        compose.onNodeWithContentDescription("Share memory for new chats").performScrollTo().assertIsToggleable()
        compose.onNodeWithText("Manage groups").performScrollTo().performClick()
        compose.onNodeWithText("Incognito").performScrollTo()
        compose.onNodeWithText("Incognito").performClick()
        compose.onNodeWithText("Message · Incognito").performTextInput("synthetic temporary")
        compose.onNodeWithText("Send").performClick()
        compose.waitUntil(20000){vm.library.value?.history?.size==1}
        compose.runOnIdle {
            assertNull(vm.state.value.pending)
            assertTrue(vm.library.value!!.history.single().assistant.contains("synthetic temporary"))
        }
        compose.activityRule.scenario.moveToState(androidx.lifecycle.Lifecycle.State.CREATED)
        assertFalse(vm.libraryVisible.value)
        compose.activityRule.scenario.moveToState(androidx.lifecycle.Lifecycle.State.RESUMED)
        compose.waitUntil(10000){vm.libraryVisible.value}
        assertEquals(1,vm.library.value!!.history.size)
        compose.onNodeWithText("End chat").performClick()
        compose.waitUntil(20000){vm.library.value?.busy==false}
        compose.onNodeWithText("Private").performClick()
        compose.waitUntil(20000){vm.library.value?.active!=null}
        compose.onNodeWithText("Message · Private").performTextInput("synthetic private")
        compose.onNodeWithText("Send").performClick()
        compose.waitUntil(20000){vm.library.value?.history?.size==1}
        val id=vm.library.value!!.active
        compose.runOnIdle {vm.closeLibrary();vm.openLibrary()}
        compose.waitUntil(20000){vm.library.value?.page?.items?.any {it.id==id}==true}
        compose.runOnIdle {val library=vm.library.value!!;library.open(library.page!!.items.first {it.id==id})}
        compose.waitUntil(20000){vm.library.value?.history?.size==1}
        compose.runOnIdle {
            assertEquals("synthetic private",vm.library.value!!.history.single().user)
            assertNull(vm.state.value.pending)
            vm.library.value!!.end()
        }
        compose.waitUntil(20000){vm.library.value?.busy==false}
        compose.runOnIdle {
            val lib=vm.library.value!!
            lib.groupName="Testing group"
            lib.share=true
            lib.saveGroup(false)
        }
        compose.waitUntil(20000){vm.library.value?.group?.shared==true && vm.library.value?.busy==false}
        compose.runOnIdle {vm.library.value!!.create("private")}
        compose.waitUntil(20000){vm.library.value?.active!=null && vm.library.value?.busy==false}
        val added=vm.library.value!!.active!!
        compose.runOnIdle { vm.library.value!!.end() }
        compose.waitUntil(20000){vm.library.value?.page?.items?.any {it.id==added}==true}
        compose.runOnIdle {
            val lib=vm.library.value!!
            assertEquals(lib.group?.scope_id,lib.page!!.items.first {it.id==added}.scope_id)
            lib.all=true
            lib.preview()
        }
        compose.waitUntil(20000){vm.library.value?.review!=null}
        compose.runOnIdle {
            val lib=vm.library.value!!
            assertEquals(listOf(added),lib.review!!.ids)
            assertTrue(lib.review!!.blockers.isEmpty())
            lib.confirm()
        }
        compose.waitUntil(20000){vm.library.value?.busy==false && vm.library.value?.review==null}
        compose.runOnIdle {
            val lib=vm.library.value!!
            assertEquals(0,lib.page!!.total)
            lib.folder=null
            lib.search()
        }
        compose.waitUntil(20000){vm.library.value?.page?.items?.any {it.id==id}==true}
        compose.runOnIdle {vm.closeLibrary()}
        manageSpacesAndChats(vm)
    }

    private fun manageSpacesAndChats(vm: ChatViewModel) {
        assertEquals(true, vm.state.value.capabilities?.space_management)
        compose.runOnIdle { vm.navigate(ChatDestination.Documents) }
        compose.waitUntil(15000) { vm.documents.state.value.enabled && !vm.documents.state.value.scopes.loading }
        compose.onNodeWithTag("space-new").performScrollTo().performClick()
        compose.onNodeWithTag("space-name").performTextInput("Synthetic project")
        compose.onNodeWithTag("space-create").performClick()
        compose.waitUntil(15000) { vm.state.value.newSpace != null && vm.documents.state.value.scopeId == vm.state.value.newSpace }
        val space = requireNotNull(vm.state.value.newSpace)
        compose.onNodeWithTag("delete-selected-space").performScrollTo().performClick()
        compose.waitUntil(15000) { vm.library.value?.review?.space?.id == space.toString() }
        compose.onNodeWithText("Cancel").performClick()
        compose.waitUntil(10000) { vm.library.value == null }
        assertEquals(space, vm.documents.state.value.scopeId)
        compose.runOnIdle {
            val docs = vm.documents
            docs.beginUpload()
            docs.updateDraft(docs.state.value.draft.copy(text = "Only a synthetic test document."))
            docs.preview()
            docs.savePreview()
        }
        compose.waitUntil(20000) { vm.documents.state.value.detail != null && vm.documents.state.value.uploads.items.isNotEmpty() }
        val upload = requireNotNull(vm.documents.state.value.detail)
        compose.runOnIdle { vm.documents.back() }
        compose.onNodeWithTag("documents-list").performScrollToNode(hasTestTag("delete-document-${upload.id}"))
        compose.onNodeWithTag("delete-document-${upload.id}").performScrollTo().performClick()
        compose.waitUntil(15000) { vm.library.value?.review?.document_versions?.singleOrNull()?.source_id == upload.source_id.toString() }
        compose.onNodeWithText("Delete permanently").assertIsEnabled().performClick()
        compose.waitUntil(15000) { vm.library.value == null && vm.documents.state.value.uploads.items.isEmpty() && !vm.documents.state.value.uploads.loading }
        assertEquals(space, vm.documents.state.value.scopeId)
        compose.onNodeWithTag("documents-list").performScrollToNode(hasTestTag("delete-selected-space"))
        compose.onNodeWithTag("delete-selected-space").performScrollTo().performClick()
        compose.waitUntil(15000) { vm.library.value?.review?.space?.id == space.toString() }
        compose.onNodeWithText("Delete permanently").assertIsEnabled().performClick()
        compose.waitUntil(15000) { vm.library.value == null && vm.documents.state.value.scopeId != space }
        assertFalse(vm.state.value.scopes.items.any { it.id == space })
        compose.runOnIdle { vm.navigate(ChatDestination.Memory) }
        compose.waitUntil(15000) { vm.memory.state.value.enabled && !vm.memory.state.value.scopes.loading }
        compose.onNodeWithTag("space-new").performScrollTo().assertIsEnabled()
        assertFalse(vm.memory.state.value.scopes.items.any { it.id == space })
        compose.runOnIdle { vm.navigate(ChatDestination.Conversations) }
        val existing = vm.state.value.conversations.items.map { it.id }
        compose.onNodeWithTag("new-conversation").performScrollTo().performClick()
        compose.waitUntil(15000) { vm.state.value.conversation?.id?.let { it !in existing } == true }
        val chat = requireNotNull(vm.state.value.conversation).id
        compose.runOnIdle { vm.navigate(ChatDestination.Conversations) }
        compose.waitUntil(15000) { vm.state.value.conversations.items.any { it.id == chat } }
        compose.onNodeWithTag("conversation-list").performScrollToNode(hasTestTag("delete-chat-$chat"))
        compose.onNodeWithTag("delete-chat-$chat").performClick()
        compose.waitUntil(15000) { vm.library.value?.review?.ids == listOf(chat.toString()) }
        compose.onNodeWithText("Delete permanently").assertIsEnabled().performClick()
        compose.waitUntil(15000) { vm.library.value == null && vm.state.value.conversations.items.none { it.id == chat } }
    }

    @Test fun readBackWindowsChanges() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val file = File(context.filesDir,"foundation-test-token")
        assumeTrue(file.isFile && context.packageName.startsWith("dev.ada.validation.") &&
            InstrumentationRegistry.getArguments().getString("jointTest") == "yes")
        val vm = ViewModelProvider(compose.activity)[ChatViewModel::class.java]
        compose.waitUntil(30000) { vm.state.value.capabilities?.conversation_library == CHAT_LIBRARY }
        compose.runOnIdle { vm.openLibrary() }
        compose.waitUntil(20000) { vm.library.value?.page?.protocol == 1 && vm.library.value?.busy == false }
        compose.runOnIdle {
            val lib = vm.library.value!!
            val folder = lib.page!!.groups.single { it.name == "Desktop group" }
            assertTrue(folder.shared)
            val item = lib.page!!.items.single { it.mode == "private" }
            lib.open(item)
        }
        compose.waitUntil(20000) { vm.library.value?.history?.size == 2 }
        compose.runOnIdle {
            val lib = vm.library.value!!
            assertEquals("synthetic private", lib.history.first().user)
            assertEquals("synthetic desktop", lib.history.last().user)
            assertNull(vm.state.value.pending)
            vm.closeLibrary()
        }
        val password = File(context.filesDir, "fixture-password")
        val secret = password.readText().trim()
        assertTrue(password.delete())
        val store = AndroidSessionStore(context)
        compose.runOnIdle { vm.passwordLogin(fixtureOrigin(), "synthetic-owner", secret) }
        compose.waitUntil(30000) {
            vm.state.value.account != null && vm.state.value.conversations.items.any { it.title == "Offline B" }
        }
        val session = requireNotNull(runBlocking { store.readCredential() })
        assertTrue(session.passwordSession)
        val rows = vm.state.value.conversations.items
        val a = rows.single { it.title == "Offline A" }
        val b = rows.single { it.title == "Offline B" }
        compose.runOnIdle { vm.openConversation(a.id) }
        compose.waitUntil(15000) { vm.state.value.conversation?.id == a.id }
        compose.runOnIdle { vm.editOffline(null, "Synthetic draft A") }
        compose.waitUntil(15000) { vm.state.value.offlineDraft?.target?.conversation == a.id }
        compose.runOnIdle { vm.openConversation(b.id) }
        compose.waitUntil(15000) { vm.state.value.conversation?.id == b.id }
        compose.runOnIdle { vm.updateDraft("Synthetic draft B") }
        compose.waitUntil(15000) {
            runBlocking { store.composerDraft(session.identity, session.dataEpoch)?.conversation == b.id }
        }
    }

    private fun jointModel(): ChatViewModel {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        assumeTrue(context.packageName.startsWith("dev.ada.validation.") &&
            InstrumentationRegistry.getArguments().getString("jointTest") == "yes")
        return ViewModelProvider(compose.activity)[ChatViewModel::class.java]
    }

    @Test fun offlineRestartHidesSavedDrafts() {
        val vm = jointModel()
        compose.waitUntil(30000) { !vm.state.value.connecting && vm.state.value.canRetryConnection }
        assertNull(vm.state.value.account)
        assertNull(vm.state.value.offlineDraft)
        assertTrue(vm.state.value.draft.isEmpty())
        val store = AndroidSessionStore(compose.activity)
        runBlocking {
            val session = requireNotNull(store.readCredential())
            assertFalse(session.refreshPending)
            assertEquals("Synthetic draft A", store.offlineState()?.draft?.text)
            assertEquals("Synthetic draft B", store.composerDraft(session.identity, session.dataEpoch)?.text)
        }
    }

    @Test fun reconnectReconcilesBeforeReopeningUnrelatedDraft() {
        val vm = jointModel()
        compose.waitUntil(30000) { vm.state.value.conversations.items.any { it.title == "Offline C" } }
        val rows = vm.state.value.conversations.items
        assertTrue(rows.none { it.title == "Offline A" })
        assertNull(vm.state.value.offlineDraft)
        val store = AndroidSessionStore(compose.activity)
        assertNull(runBlocking { store.offlineState() })
        val b = rows.single { it.title == "Offline B" }
        compose.runOnIdle { vm.openConversation(b.id) }
        compose.waitUntil(15000) { vm.state.value.conversation?.id == b.id }
        assertEquals("Synthetic draft B", vm.state.value.draft)
        compose.runOnIdle { vm.openLibrary() }
        compose.waitUntil(15000) { vm.library.value?.page != null && vm.library.value?.busy == false }
        val c = rows.single { it.title == "Offline C" }
        val d = vm.library.value!!.page!!.items.single { it.title == "Offline D" && it.mode == "private" }
        compose.onNodeWithContentDescription("Select Offline D").performScrollTo().performClick()
        compose.onNodeWithContentDescription("Select Offline C").performScrollTo().performClick()
        compose.onNodeWithText("Review deletion").assertIsDisplayed().performClick()
        compose.waitUntil(15000) { vm.library.value?.review != null && vm.library.value?.busy == false }
        assertEquals(setOf(c.id.toString(), d.id), vm.library.value!!.review!!.ids.toSet())
        assertEquals(1, vm.library.value!!.review!!.private_turns)
        compose.onNodeWithText("Delete permanently").assertIsDisplayed().assertIsEnabled().performClick()
        compose.waitUntil(15000) { vm.library.value?.busy == false && vm.library.value?.review == null }
        assertTrue(vm.state.value.conversations.items.none { it.id == c.id })
        assertEquals("Synthetic draft B", vm.state.value.draft)
        compose.runOnIdle { vm.closeLibrary() }
    }

    @Test fun actualScreenOffEndsIncognito() {
        val inst=InstrumentationRegistry.getInstrumentation()
        val context=inst.targetContext
        val file=File(context.filesDir,"foundation-test-token")
        assumeTrue(file.isFile && context.packageName.startsWith("dev.ada.validation.") &&
            InstrumentationRegistry.getArguments().getString("testScreenOff")=="yes")
        val vm=ViewModelProvider(compose.activity)[ChatViewModel::class.java]
        compose.runOnIdle {vm.connect(fixtureOrigin(), file.readText().trim())}
        compose.waitUntil(30000){vm.state.value.capabilities?.conversation_library==CHAT_LIBRARY}
        compose.runOnIdle {vm.openLibrary()}
        compose.waitUntil(20000){vm.library.value?.page?.protocol==1 && vm.library.value?.busy==false}
        compose.runOnIdle {vm.library.value!!.create("incognito")}
        compose.waitUntil(10000){vm.library.value?.mode=="Incognito"}
        val lib=vm.library.value!!
        compose.runOnIdle {lib.input="temporary unsent"}
        fun key(code:String) {
            android.os.ParcelFileDescriptor.AutoCloseInputStream(inst.uiAutomation.executeShellCommand("input keyevent $code")).use { it.readBytes() }
        }
        try {
            key("KEYCODE_SLEEP")
            val deadline=android.os.SystemClock.elapsedRealtime()+10000L
            while(vm.library.value!=null && android.os.SystemClock.elapsedRealtime()<deadline) Thread.sleep(100)
            assertNull(vm.library.value)
            assertEquals("",lib.input)
            assertTrue(lib.history.isEmpty())
        } finally {key("KEYCODE_WAKEUP")}
    }
}
