package dev.ada.assistant.data

import android.content.Context
import android.content.pm.PackageManager
import android.health.connect.*
import android.health.connect.changelog.*
import android.health.connect.datatypes.*
import android.os.Build
import android.os.OutcomeReceiver
import androidx.annotation.RequiresApi
import java.time.Instant
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.suspendCancellableCoroutine

fun sensorPermission(source:String):String=when(source){
    "sleep"->"android.permission.health.READ_SLEEP"
    "steps"->"android.permission.health.READ_STEPS"
    "heart"->"android.permission.health.READ_HEART_RATE"
    else->error("Unknown reading")
}
fun canReadHealth(ctx:Context,source:String)=Build.VERSION.SDK_INT>=34 &&
    ctx.checkSelfPermission(sensorPermission(source))==PackageManager.PERMISSION_GRANTED

@RequiresApi(34)
class DeviceHealth(private val context:Context) {
    private val manager=requireNotNull(context.getSystemService(HealthConnectManager::class.java))
    private suspend fun <T> awaitResult(call:(OutcomeReceiver<T,HealthConnectException>)->Unit):T=
        suspendCancellableCoroutine { task->
            call(object:OutcomeReceiver<T,HealthConnectException> {
                override fun onResult(result:T){if(task.isActive)task.resume(result)}
                override fun onError(error:HealthConnectException){if(task.isActive)task.resumeWithException(error)}
            })
        }
    suspend fun read(a:SensorAccess,restart:Boolean)=when(a.source) {
        "sleep"->page(a,SleepSessionRecord::class.java,restart)
        "steps"->page(a,StepsRecord::class.java,restart)
        "heart"->page(a,HeartRateRecord::class.java,restart)
        else->error("Unsupported type")
    }
    private suspend fun <T:IntervalRecord> page(a:SensorAccess,type:Class<T>,restart:Boolean):SensorPage {
        require(a.enabled && canReadHealth(context,a.source))
        val origin=requireNotNull(a.origin)
        val filter=DataOrigin.Builder().setPackageName(origin).build()
        val old=if(restart)null else HealthCursor.parse(a.next_cursor)
        require(old!=null || restart || a.next_cursor==null)
        // Leave a short margin for device clock skew. No partial, still-open intervals.
        val now=System.currentTimeMillis()-60_000L
        val to=if(old==null || old.page<0)now else old.end
        val from=if(old==null || old.page<0)to-7*OBS_DAY else old.start
        require(to<=now && from>=now-30*OBS_DAY)
        val records=mutableListOf<SensorReading>()
        fun add(r:IntervalRecord){
            require(r.metadata.dataOrigin.packageName==origin && type.isInstance(r))
            val start=r.startTime.toEpochMilli()
            val end=r.endTime.toEpochMilli()
            // A source update arriving inside the clock margin must not be lost by advancing its token.
            if(old?.page==-1L && end>to)error("Wait for the next sync window")
            if(start<from || end>to || start>=end)return
            val heart=(r as? HeartRateRecord)?.samples
            if(heart?.isEmpty()==true)return
            val value=when(r){
                is StepsRecord->Math.toIntExact(r.count)
                is HeartRateRecord->(r.samples.sumOf { it.beatsPerMinute } / r.samples.size).toInt()
                else->null
            }
            val method=when(r.metadata.recordingMethod){
                Metadata.RECORDING_METHOD_MANUAL_ENTRY->"manual"
                Metadata.RECORDING_METHOD_UNKNOWN->"unknown"
                else->"observed"
            }
            records.add(SensorReading(r.metadata.id,r.metadata.lastModifiedTime.toEpochMilli(),
                start=start,end=end,offset=r.startZoneOffset.totalSeconds/60,end_offset=r.endZoneOffset.totalSeconds/60,
                quality=method,value=value,sample_count=heart?.size))
        }
        val next:HealthCursor
        val more:Boolean
        if(old==null || old.page>=0) {
            val token=old?.changes ?: awaitResult<ChangeLogTokenResponse> { cb ->
                val req=ChangeLogTokenRequest.Builder().addDataOriginFilter(filter).addRecordType(type).build()
                manager.getChangeLogToken(req,context.mainExecutor,cb)
            }.token
            val builder=ReadRecordsRequestUsingFilters.Builder(type).setPageSize(20).addDataOrigins(filter)
                .setTimeRangeFilter(TimeInstantRangeFilter.Builder().setStartTime(Instant.ofEpochMilli(from))
                    .setEndTime(Instant.ofEpochMilli(to)).build())
            if(old!=null)builder.setPageToken(old.page)
            val response=awaitResult<ReadRecordsResponse<T>>{cb->manager.readRecords(builder.build(),context.mainExecutor,cb)}
            response.records.forEach(::add)
            next=HealthCursor(from,to,response.nextPageToken,token)
            more=response.nextPageToken!=-1L
        } else {
            val changes=awaitResult<ChangeLogsResponse> { cb ->
                manager.getChangeLogs(ChangeLogsRequest.Builder(old.changes).setPageSize(20).build(),context.mainExecutor,cb)
            }
            changes.upsertedRecords.forEach{add(it as IntervalRecord)}
            changes.deletedLogs.forEach {
                records.add(SensorReading(it.deletedRecordId,it.deletedTime.toEpochMilli(),true))
            }
            next=HealthCursor(from,to,-1,changes.nextChangesToken)
            more=changes.hasMorePages()
        }
        require(canReadHealth(context,a.source))
        val latest=records.groupBy {it.external_id}.values.map {group->group.maxWith(compareBy({it.source_version},{it.deleted}))}
        return SensorPage(from,to,latest,next.encode(),a.source,origin,more)
    }
}
