package dev.ada.assistant.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.*
import androidx.compose.ui.unit.dp
import kotlin.math.*

internal enum class Symbol {
    Target, Clock, Pen, Camera, Wave, Spark, Layers, Check, People, Page, Book, Compass, Desktop,
    Calendar, Grid, Code, Chat, Moon, Pulse, Search, Arrow, Chevron
}

/** A single optical grid for the directory, quick actions and active workspace. */
@Composable internal fun Mark(
    symbol: Symbol, modifier: Modifier = Modifier, tint: Color = MaterialTheme.colorScheme.primary
) {
    Canvas(modifier.size(23.dp)) {
        val u = size.minDimension / 24
        val outline = Stroke(1.65f, cap = StrokeCap.Round, join = StrokeJoin.Round)
        fun line(x: Int, y: Int, a: Int, b: Int) = drawLine(tint, Offset(x.toFloat(), y.toFloat()),
            Offset(a.toFloat(), b.toFloat()), 1.65f, StrokeCap.Round)
        fun ring(x:Int, y:Int, r:Int) = drawCircle(tint, r.toFloat(), Offset(x.toFloat(),y.toFloat()),style=outline)
        fun rect(x:Int,y:Int,w:Int,h:Int,r:Float=2f) = drawRoundRect(tint, Offset(x.toFloat(),y.toFloat()),
            Size(w.toFloat(),h.toFloat()),CornerRadius(r),style=outline)
        fun path(block: Path.()->Unit) = drawPath(Path().apply(block), tint, style = outline)
        scale(u, u, pivot=Offset.Zero) {
            when (symbol) {
                Symbol.Target -> { ring(12,12,9); ring(12,12,5); drawCircle(tint,1.7f,Offset(12f,12f)) }
                Symbol.Clock -> { ring(12,12,9); line(12,7,12,12); line(12,12,16,14) }
                Symbol.Pen -> {
                    path { moveTo(4f,20f);lineTo(5f,15f);lineTo(17f,3f);lineTo(21f,7f);lineTo(9f,19f);close() }
                    line(14,6,18,10);line(13,20,21,20)
                }
                Symbol.Camera -> {
                    path { moveTo(4f,7f);lineTo(8f,7f);lineTo(10f,4f);lineTo(14f,4f);lineTo(16f,7f)
                        lineTo(20f,7f);quadraticTo(22f,7f,22f,9f);lineTo(22f,18f);quadraticTo(22f,20f,20f,20f)
                        lineTo(4f,20f);quadraticTo(2f,20f,2f,18f);lineTo(2f,9f);quadraticTo(2f,7f,4f,7f) }
                    ring(12,13,4)
                }
                Symbol.Wave -> listOf(2,6,9,4,7,2).forEachIndexed { i,d -> line(2+4*i,12-d,2+4*i,12+d) }
                Symbol.Spark -> {
                    path { moveTo(10f,4f);quadraticTo(10f,13f,2f,13f);quadraticTo(10f,13f,10f,22f)
                        quadraticTo(10f,13f,18f,13f);quadraticTo(10f,13f,10f,4f) }
                    line(19,2,19,8);line(16,5,22,5)
                }
                Symbol.Layers -> {
                    path { moveTo(2f,8f);lineTo(12f,3f);lineTo(22f,8f);lineTo(12f,13f);close() }
                    for(y in listOf(12,16)){line(2,y,12,y+5);line(12,y+5,22,y)}
                }
                Symbol.Check -> { ring(12,12,9); line(8,12,11,15);line(11,15,16,9) }
                Symbol.People -> {
                    ring(9,8,4); path {moveTo(2f,20f);cubicTo(2f,12f,16f,12f,16f,20f)
                        moveTo(16f,5f);cubicTo(20f,5f,20f,11f,16f,11f)
                        moveTo(18f,15f);quadraticTo(22f,16f,22f,20f)}
                }
                Symbol.Page -> {rect(5,3,14,18); line(9,9,15,9);line(9,13,15,13);line(9,17,12,17)}
                Symbol.Book -> {rect(4,3,16,18);line(8,3,8,21);line(12,8,16,8)}
                Symbol.Compass -> {ring(12,12,10);path {moveTo(16f,8f);lineTo(14f,14f);lineTo(8f,16f);lineTo(10f,10f);close()}}
                Symbol.Desktop -> {rect(2,4,20,13);line(12,17,12,21);line(8,21,16,21)}
                Symbol.Calendar -> {rect(3,5,18,16);line(7,3,7,7);line(17,3,17,7);line(3,10,21,10);line(8,15,11,15)}
                Symbol.Grid -> {rect(3,3,7,7);rect(14,3,7,7);rect(3,14,7,7);ring(17,17,3)}
                Symbol.Code -> {line(7,7,2,12);line(2,12,7,17);line(17,7,22,12);line(22,12,17,17);line(14,4,10,20)}
                Symbol.Chat -> {
                    path { moveTo(4f,16f);cubicTo(-3f,1f,23f,-2f,21f,13f)
                        quadraticTo(20f,21f,9f,19f);lineTo(3f,21f);close() }
                }
                Symbol.Moon -> path {moveTo(9f,3f);cubicTo(-1f,6f,1f,22f,13f,21f)
                    quadraticTo(19f,20f,21f,15f);quadraticTo(9f,16f,9f,3f)}
                Symbol.Pulse -> path {moveTo(2f,12f);lineTo(6f,12f);lineTo(10f,4f);lineTo(14f,20f);lineTo(18f,12f);lineTo(22f,12f)}
                Symbol.Search -> {ring(10,10,7);line(15,15,21,21)}
                Symbol.Arrow -> {line(4,12,20,12);line(14,6,20,12);line(20,12,14,18)}
                Symbol.Chevron -> {line(9,6,15,12);line(15,12,9,18)}
            }
        }
    }
}

@Composable internal fun SymbolTile(symbol: Symbol, section: Section? = null) {
    val visuals = LocalAdaVisuals.current
    val tint = when(section) {
        Section.Voice -> visuals.listening
        Section.Life -> visuals.warmth
        Section.Work -> if (visuals.dark) Color(0xFF94DAD1) else Color(0xFF006961)
        Section.Knowledge -> if (visuals.dark) Color(0xFFF4CA93) else Color(0xFF834D08)
        else -> MaterialTheme.colorScheme.primary
    }
    Box(Modifier.size(44.dp).background(tint.copy(alpha=.12f), RoundedCornerShape(15.dp)),
        contentAlignment = Alignment.Center) { Mark(symbol, tint=tint) }
}

/** Fine loops of light drawn at the device resolution. No bitmap, network or idle animation. */
@Composable internal fun Aurora(modifier: Modifier) {
    val colors = MaterialTheme.colorScheme
    val visual = LocalAdaVisuals.current
    val light = colors.primary
    val accent = visual.warmth
    val ice = visual.listening
    Box(modifier.drawWithCache {
        val r = size.minDimension * .36f
        val c = size.center
        val brush = Brush.linearGradient(listOf(ice,light,accent,light,ice),
            c - Offset(r, r), c + Offset(.8f*r, r))
        val loops = (0..56).map { k ->
            val t = k / 56f
            Path().apply {
                for (i in 0..160) {
                    val a = 2*PI*i/160
                    val d = r * (.83 + .17*sin(3*a + t*3) + .07*cos(2*a - t*5))
                    val x = c.x + (d*cos(a) + r*.28*sin(2*a+t*5)).toFloat()
                    val y = c.y + (d*sin(a) - r*.22*cos(2*a+t*4)).toFloat()
                    if (i == 0) moveTo(x,y) else lineTo(x,y)
                }
                close()
            }
        }
        val aura = Brush.radialGradient(listOf(light.copy(.05f),light.copy(.24f), Color.Transparent),c,r*1.48f)
        onDrawBehind {
            drawCircle(aura, r*1.48f, c)
            loops.forEachIndexed { index, path ->
                drawPath(path, brush, alpha = if (index % 14 == 0) .90f else .38f, style=Stroke(.56.dp.toPx()))
            }
            for (i in 0..34) {
                val a = i * 2.39996
                val radius = r * (1.22f + (i%7) * .075f)
                drawCircle(light.copy(.67f), if (i%6==0) 1.25.dp.toPx() else .55.dp.toPx(),
                    c + Offset(cos(a).toFloat(),sin(a).toFloat()) * radius)
            }
        }
    }, contentAlignment = Alignment.Center) { Mark(Symbol.Spark, Modifier.size(29.dp)) }
}
