package dev.ada.assistant.data

import kotlin.math.*

/** Feasibility boundary. No watch listener, pairing, sensor permission or cloud transport. */
internal data class RestGate(
    val initiated:Boolean,val paired:Boolean,val connected:Boolean,val authenticated:Boolean,
    val local:Boolean,val permission:Boolean,
){
    fun ready()=initiated && paired && connected && authenticated && local && permission
}

internal data class RestBatch(
    val elapsed:Long,val worn:Boolean,val resting:Boolean,val valid:Boolean,val intervals:List<Int>,
){ override fun toString()="RestBatch(redacted)" }

internal data class RestSummary(
    val beats:Int,val variationMs:Int,val report:Int?,val uncertain:Boolean=true,
){
    override fun toString()="RestSummary(redacted)"
    fun differenceFrom(earlier:List<RestSummary>):Int?{
        val prior=earlier.takeLast(7).map{it.variationMs}.sorted()
        return if(prior.size<3)null else variationMs-prior[prior.size/2]
    }
}

/** Normalize ordered batches at the trusted endpoint before calling. Retain only running totals. */
internal class RestWindow {
    private var seconds=0
    private var previous=0
    private var beats=0
    private var span=0
    private var sum=0L
    private fun stop():Boolean{
        seconds=-1;previous=0;beats=0;sum=0;span=0
        return false
    }
    fun append(g:RestGate,b:RestBatch):Boolean{
        if(!g.ready() || seconds !in 0..59 || !b.worn || !b.resting || !b.valid ||
            abs(b.elapsed-1000L*seconds)>150 || b.elapsed<0 || b.intervals.size>4)return stop()
        for(ms in b.intervals){
            if(ms !in 300..2000)return stop()
            if(previous>0)sum+=(ms-previous).toLong()*(ms-previous)
            span+=ms;beats++;previous=ms
        }
        seconds++
        if(abs(seconds*1000-span)>2000)return stop()
        return true
    }
    fun review(g:RestGate,selected:Boolean,report:Int?):RestSummary?{
        val approved=g.ready() && selected && seconds==60 && beats>=30 &&
            (report==null || report in 1..5) && span in 58000..62000
        val value=if(approved)RestSummary(beats,sqrt(sum.toDouble()/(beats-1)).roundToInt(),report)else null
        stop()
        return value
    }
}