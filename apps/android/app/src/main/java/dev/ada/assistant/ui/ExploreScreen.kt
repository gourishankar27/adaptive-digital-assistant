package dev.ada.assistant.ui

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import java.time.LocalTime
import java.util.UUID

@Composable internal fun Eyebrow(text: String) {
    Text(text.uppercase(), style = MaterialTheme.typography.labelSmall,
        color = MaterialTheme.colorScheme.primary, letterSpacing = 1.65.sp, fontWeight = FontWeight.SemiBold)
}

@Composable internal fun HeroPanel(
    label: String, title: String, description: String? = null, actions: @Composable () -> Unit = {}
) {
    val c = MaterialTheme.colorScheme
    val dark = LocalAdaVisuals.current.dark
    val shape = RoundedCornerShape(28.dp)
    val gradient = Brush.linearGradient(listOf(c.primaryContainer, c.surfaceContainerLow,
        c.primary.copy(if (dark) .18f else .13f)))
    BoxWithConstraints(Modifier.fillMaxWidth().clip(shape).background(gradient)
        .border(1.dp,c.primary.copy(.2f),shape)) {
        val art = maxWidth >= 300.dp && LocalDensity.current.fontScale <= 1.32f
        if (art) Aurora(Modifier.size((maxWidth * .48f).coerceAtMost(205.dp)).align(Alignment.CenterEnd))
        Column(Modifier.fillMaxWidth(if (art) .61f else 1f).padding(start=20.dp,top=22.dp,end=8.dp,bottom=22.dp),
            verticalArrangement=Arrangement.spacedBy(9.dp)) {
            Eyebrow(label)
            Text(title, style=MaterialTheme.typography.headlineMedium, fontWeight=FontWeight.SemiBold,
                letterSpacing=(-.65).sp, maxLines=3,overflow=TextOverflow.Ellipsis, modifier=Modifier.semantics { heading() })
            description?.let { Text(it,style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant) }
            actions()
        }
    }
}

@Composable internal fun FeatureHeading(feature: Feature, title: String) {
    Row(Modifier.fillMaxWidth().padding(vertical=10.dp), verticalAlignment=Alignment.CenterVertically,
        horizontalArrangement=Arrangement.spacedBy(14.dp)) {
        SymbolTile(feature.symbol,feature.section)
        Text(title,Modifier.weight(1f).semantics { heading() }, style=MaterialTheme.typography.headlineSmall)
    }
}

@Composable internal fun StudioHomeHeader(state: ChatState, create: () -> Unit, select: (Feature) -> Unit) {
    val name = state.account?.name?.trim()?.substringBefore(' ')?.takeIf { it.isNotBlank() }
    val greeting = when (LocalTime.now().hour) {
        in 5..11 -> "Good morning"
        in 12..16 -> "Good afternoon"
        in 17..21 -> "Good evening"
        else -> "Welcome back"
    }
    HeroPanel("ADA  /  Chat", if (name == null) greeting else "$greeting,\n$name") {
        AdaButton(create, Modifier.testTag("new-conversation")) {
            AdaIconGlyph(AdaIcon.Add)
            Text("New chat", Modifier.padding(start = 6.dp))
        }
    }
    Spacer(Modifier.height(18.dp))
    val shortcuts = listOf(Feature.Voice, Feature.Goals, Feature.Journal, Feature.Camera)
    val labels = mapOf(Feature.Voice to "Voice", Feature.Goals to "Goals",
        Feature.Journal to "Journal", Feature.Camera to "Camera")
    BoxWithConstraints {
        val columns = if (maxWidth < 305.dp || LocalDensity.current.fontScale > 1.3f) 2 else 4
        Column(verticalArrangement=Arrangement.spacedBy(8.dp)) {
            shortcuts.chunked(columns).forEach { row ->
                Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min),horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                    row.forEach { tile ->
                        val available = tile.offered(state.capabilities)
                        Surface(onClick={select(tile)}, modifier=Modifier.weight(1f).fillMaxHeight().testTag("quick-${tile.name}")
                            .semantics { if (!available) stateDescription = "Setup needed" },
                            shape=RoundedCornerShape(20.dp), color=LocalAdaVisuals.current.glass,
                            border=BorderStroke(1.dp,LocalAdaVisuals.current.edge)) {
                            Column(horizontalAlignment=Alignment.CenterHorizontally,
                                modifier=Modifier.padding(vertical=11.dp),verticalArrangement=Arrangement.spacedBy(6.dp,Alignment.CenterVertically)) {
                                Mark(tile.symbol,tint=when(tile){
                                    Feature.Voice -> LocalAdaVisuals.current.listening
                                    Feature.Journal -> LocalAdaVisuals.current.warmth
                                    else -> MaterialTheme.colorScheme.primary
                                })
                                Text(labels.getValue(tile),style=MaterialTheme.typography.labelMedium)
                                if (!available) Text("Set up",style=MaterialTheme.typography.labelSmall,
                                    color=MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
            }
        }
    }
}

/** Search stays in composition, never in saved state, logs or a network request. */
@Composable internal fun ExploreScreen(state: ChatState, select: (Feature) -> Unit) {
    val colors = MaterialTheme.colorScheme
    val focus = LocalFocusManager.current
    var query by remember(state.account) { mutableStateOf("") }
    var category by remember(state.account) { mutableStateOf<Section?>(null) }
    val rows = Feature.entries.filter { (category == null || category == it.section) && it.matches(query) }
    val ready = rows.filter { it.offered(state.capabilities) }
    val setup = rows - ready.toSet()
    val list = rememberLazyListState()
    LaunchedEffect(query,category) { list.scrollToItem(0) }
    LazyColumn(Modifier.fillMaxSize().testTag("explore-list"),state=list,
        contentPadding=PaddingValues(18.dp),verticalArrangement=Arrangement.spacedBy(9.dp)) {
        item {
            Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Explore",style=MaterialTheme.typography.headlineLarge,
                        modifier=Modifier.semantics { heading() })
                    Text("${ready.size} available  ·  ${setup.size} need setup",
                        color=colors.onSurfaceVariant,style=MaterialTheme.typography.bodyMedium)
                }
                Aurora(Modifier.size(76.dp))
            }
        }
        item {
            OutlinedTextField(query,{query=it.take(120)},singleLine=true,
                placeholder={Text("Search features")}, leadingIcon={ Mark(Symbol.Search) },
                trailingIcon=if(query.isEmpty()) null else {{ AdaIconButton(AdaIcon.Close,"Clear search",{query=""}) }},
                modifier=Modifier.fillMaxWidth().testTag("explore-query"), shape=RoundedCornerShape(20.dp))
        }
        item {
            Row(Modifier.horizontalScroll(rememberScrollState()),horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                AdaChoiceChip(category==null,"All",{category=null})
                Section.entries.forEach { s -> AdaChoiceChip(category==s,s.label,{category=s}) }
            }
        }
        if(rows.isEmpty()) item {
            Text("No matching features. Try another word or show all categories.")
            AdaTextButton({query="";category=null}) { Text("Clear filters") }
        }
        fun LazyListScope.group(title: String, options: List<Feature>) {
            if(options.isEmpty()) return
            item { Column(Modifier.padding(top=8.dp,bottom=3.dp)) { Eyebrow(title) } }
            items(options,key={it.name}) { feature ->
                FeatureRow(feature,state,Modifier.testTag("feature-${feature.key}")) {
                    focus.clearFocus()
                    select(feature)
                }
            }
        }
        Section.entries.forEach { section -> group(section.label,ready.filter { it.section==section }) }
        group("Setup needed", setup)
    }
}

@Composable internal fun FeatureRow(feature: Feature, state: ChatState, modifier: Modifier, onClick: () -> Unit) {
    val availability = feature.stateFor(state.capabilities, state.conversation != null)
    val enabled = availability == FeatureState.Ready || availability == FeatureState.NeedsChat
    val c = MaterialTheme.colorScheme
    Surface(onClick=onClick, modifier=modifier.fillMaxWidth(),
        color=LocalAdaVisuals.current.glass, border=BorderStroke(1.dp,LocalAdaVisuals.current.edge),
        shape=RoundedCornerShape(20.dp)) {
        Row(Modifier.padding(14.dp), verticalAlignment=Alignment.CenterVertically,
            horizontalArrangement=Arrangement.spacedBy(12.dp)) {
            SymbolTile(feature.symbol,feature.section)
            Column(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(3.dp)) {
                Text(feature.title,style=MaterialTheme.typography.titleSmall)
                Text(feature.availability(state.capabilities),style=MaterialTheme.typography.bodySmall,color=c.onSurfaceVariant)
                if (availability == FeatureState.NeedsChat)
                    Text("Choose a chat",color=c.primary,style=MaterialTheme.typography.labelSmall)
            }
            Mark(if (enabled) Symbol.Chevron else Symbol.Grid,Modifier.size(18.dp),c.onSurfaceVariant)
        }
    }
}

@Composable internal fun FeaturePrompt(
    feature: Feature, state: ChatState, dismiss: () -> Unit, open: (UUID) -> Unit,
    create: () -> Unit, more: () -> Unit
) {
    val enabled = feature.offered(state.capabilities)
    Dialog(onDismissRequest = dismiss) {
        AdaGlassSurface(Modifier.fillMaxWidth().testTag("feature-closed-dialog")) {
            LazyColumn(contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(10.dp)) {
                item {
                    Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                        SymbolTile(feature.symbol,feature.section)
                        Spacer(Modifier.weight(1f))
                        AdaIconButton(AdaIcon.Close,"Close",dismiss)
                    }
                    Text(feature.title,style=MaterialTheme.typography.titleLarge)
                    Text(feature.summary,style=MaterialTheme.typography.bodyMedium)
                    Text(if(enabled) "Choose a conversation to keep its context and privacy settings."
                        else feature.availability(state.capabilities),color=MaterialTheme.colorScheme.onSurfaceVariant)
                }
                if (enabled) {
                    items(state.conversations.items,key={it.id}) { chat ->
                        AdaOutlinedButton({open(chat.id)},Modifier.fillMaxWidth()) {
                            Text(chat.title,Modifier.weight(1f));Mark(Symbol.Chevron)
                        }
                    }
                    if(state.conversations.hasMore) item {
                        AdaTextButton(more, enabled=!state.conversations.loading) {Text("Load more chats")}
                    }
                    item { AdaButton(create,Modifier.fillMaxWidth()) { Text("New conversation") } }
                } else item {
                    feature.setting?.let { AdaFact("Server setting", it) }
                    Text("Availability comes from the signed-in server. Opening this guide changes no permissions.",
                        style=MaterialTheme.typography.bodySmall)
                    AdaButton(dismiss,Modifier.fillMaxWidth()){Text("Done")}
                }
            }
        }
    }
}
