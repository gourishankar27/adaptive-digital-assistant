package dev.ada.assistant

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Surface
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.UriHandler
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.text.LinkAnnotation
import dev.ada.assistant.ui.AdaTheme
import dev.ada.assistant.ui.SafeChatText
import dev.ada.assistant.ui.ThemePalette
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class ChatTextSafetyTest {
    @get:Rule val compose = createComposeRule()

    @Test fun sourceMarkupAndCommandsStayLiteralAndOnlySafeExplicitLinksAppear() {
        val literal = "<script>synthetic</script> javascript:alert(1)\n```sh\nsynthetic-command\n```\n" +
            "https://example.com/source https://user:password@example.com/private"
        val opened = mutableListOf<String>()
        val handler = object : UriHandler {
            override fun openUri(uri: String) { opened.add(uri) }
        }
        compose.setContent {
            AdaTheme(ThemePalette.OliveGreen, dark = true) {
                Surface(Modifier.fillMaxSize()) {
                    CompositionLocalProvider(LocalUriHandler provides handler) {
                        Column(Modifier.verticalScroll(rememberScrollState())) { SafeChatText(literal) }
                    }
                }
            }
        }
        compose.onNodeWithText(literal).assertIsDisplayed()
        val rendered = compose.onNodeWithText(literal).fetchSemanticsNode()
            .config[SemanticsProperties.Text].single()
        assertEquals(literal, rendered.text)
        val links = rendered.getLinkAnnotations(0, rendered.length)
        assertEquals(1, links.size)
        val span = links.single()
        val destination = "https://example.com/source"
        assertEquals(destination, rendered.text.substring(span.start, span.end))
        val link = span.item as LinkAnnotation.Url
        assertEquals(destination, link.url)
        assertEquals(emptyList<String>(), opened)
        compose.runOnIdle { requireNotNull(link.linkInteractionListener).onClick(link) }
        assertEquals(listOf(destination), opened)
        assertEquals(0, compose.onAllNodesWithText("Run", substring = false).fetchSemanticsNodes().size)
    }
}
