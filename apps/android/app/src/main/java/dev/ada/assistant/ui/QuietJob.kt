package dev.ada.assistant.ui

import android.Manifest
import android.app.*
import android.app.job.*
import android.content.*
import android.content.pm.PackageManager
import android.media.AudioManager
import android.os.Build
import android.os.PersistableBundle
import android.util.Base64
import androidx.core.app.NotificationCompat
import dev.ada.assistant.BuildConfig
import dev.ada.assistant.MainActivity
import dev.ada.assistant.R
import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.*

/** Explicit per-install job. No credentials, scope names or notification content in scheduler metadata. */
internal object QuietNotices {
    private const val CHANNEL="ada-quiet-v1"
    private const val ID=4161
    private const val KEY="sealed"
    private fun cipher(context:Context)=AesGcmSessionCipher(AndroidSessionKeys(context.packageName+".quiet.v1"))
    private fun jobs(c:Context)=requireNotNull(c.getSystemService(JobScheduler::class.java))
    fun scheduled(c:Context)=runCatching { jobs(c).getPendingJob(ID)!=null }.getOrDefault(false)
    fun stop(c:Context){
        jobs(c).cancel(ID)
        c.getSystemService(NotificationManager::class.java)?.cancel(ID)
        runCatching {cipher(c).deleteKey()}
    }
    fun allowed(c:Context):Boolean {
        if(Build.VERSION.SDK_INT>=33 && c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)return false
        val a=c.getSystemService(AudioManager::class.java)?:return false
        val n=c.getSystemService(NotificationManager::class.java)?:return false
        val channel=n.getNotificationChannel(CHANNEL)?:return false
        return n.areNotificationsEnabled() && channel.importance in 1..NotificationManager.IMPORTANCE_LOW &&
            channel.sound==null && !channel.shouldVibrate() && a.mode==AudioManager.MODE_NORMAL
    }
    private fun binding(s:StoredCredential,area:UUID)=listOf(area,s.identity.server,s.identity.owner,s.dataEpoch,s.loginSessionId).joinToString("\n")
    suspend fun start(c:Context,owner:AccountSummary,m:ModeChoice):Boolean=withContext(Dispatchers.IO){
        val saved=AndroidSessionStore(c).readCredential()?:return@withContext false
        if(saved.identity!=SessionIdentity(owner.server,owner.owner) || saved.dataEpoch!=m.epoch ||
            saved.refreshPending || !m.notices)return@withContext false
        c.getSystemService(NotificationManager::class.java)?.createNotificationChannel(
            NotificationChannel(CHANNEL,"Quiet inbox",NotificationManager.IMPORTANCE_LOW).apply{
                setSound(null,null)
                enableVibration(false)
                setShowBadge(false)
                lockscreenVisibility=Notification.VISIBILITY_SECRET
            })
        if(!allowed(c))return@withContext false
        val blob=Base64.encodeToString(cipher(c).encrypt(binding(saved,m.scope_id).toByteArray()),Base64.NO_WRAP)
        val spec=JobInfo.Builder(ID,ComponentName(c,QuietJob::class.java))
            .setExtras(PersistableBundle().apply{putString(KEY,blob)})
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
            .setPeriodic(15*60*1000L).build()
        jobs(c).schedule(spec)==JobScheduler.RESULT_SUCCESS
    }

    suspend fun poll(c:Context,scope:UUID?=null,job:JobParameters?=null){
        val envelope=jobs(c).getPendingJob(ID)?.extras?.getString(KEY)?:return
        if(job!=null && envelope!=job.extras.getString(KEY))return
        if(!allowed(c))return
        val decoded=String(cipher(c).decrypt(Base64.decode(envelope,Base64.NO_WRAP)),Charsets.UTF_8)
        val area=UUID.fromString(decoded.substringBefore('\n'))
        if(scope!=null && scope!=area)return
        val store=AndroidSessionStore(c)
        val saved=store.readCredential()?:return
        if(saved.refreshPending || decoded!=binding(saved,area))return
        val api=HttpAdaApi(6000)
        val token=if(saved.passwordSession){
            val access=PasswordRefreshCoordinator.forStore(store).refresh(api,store,saved,BuildConfig.DEBUG,background=true).checked()
            if(access.session_id!=saved.loginSessionId)return
            access.access_token
        }else saved.token
        val connection=ConnectionCredential.parse(saved.identity.server,token,BuildConfig.DEBUG)?:return
        connection.dataEpoch=saved.dataEpoch
        val me=api.me(connection).checked()
        if(me.id!=saved.identity.owner || me.data_epoch!=saved.dataEpoch)return
        val cap=api.capabilities(connection).checked()
        if(cap.outreach_protocol!=OUTREACH || !cap.outreach_notifications)return
        val mode=api.outreachMode(connection,area,null).checked()
        if(!mode.valid(area,null) || mode.epoch!=saved.dataEpoch || !mode.notices)return
        val duration=deliverChecked(api,connection,mode,"notice"){
            currentCoroutineContext().ensureActive()
            val current=store.readCredential()
            current!=null && !current.refreshPending && decoded==binding(current,area) &&
                jobs(c).getPendingJob(ID)?.extras?.getString(KEY)==envelope && allowed(c)
        }?:return
        currentCoroutineContext().ensureActive()
        if(Build.VERSION.SDK_INT>=33 && c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)return
        val launch=PendingIntent.getActivity(c,ID,Intent(c,MainActivity::class.java),PendingIntent.FLAG_IMMUTABLE)
        val notice=NotificationCompat.Builder(c,CHANNEL).setSmallIcon(R.drawable.ic_ada_notification)
            .setContentTitle("ADA").setContentText(NOTICE_TEXT).setSilent(true).setOnlyAlertOnce(true)
            .setVisibility(NotificationCompat.VISIBILITY_SECRET).setLocalOnly(true).setAutoCancel(true)
            .setContentIntent(launch).setTimeoutAfter(duration).build()
        if(allowed(c) && jobs(c).getPendingJob(ID)?.extras?.getString(KEY)==envelope)
            c.getSystemService(NotificationManager::class.java)?.notify(ID,notice)
    }
}

class QuietJob:JobService(){
    private var task:Job?=null
    override fun onStartJob(params:JobParameters):Boolean{
        task=CoroutineScope(Dispatchers.Main.immediate).launch{
            try{withTimeout(30000){withContext(Dispatchers.IO){QuietNotices.poll(applicationContext,job=params)}}}
            catch(_:Exception){ /* Inbox survives. No immediate retries. */ }
            finally{if(isActive)jobFinished(params,false)}
        }
        return true
    }
    override fun onStopJob(params:JobParameters):Boolean{ task?.cancel(); return false }
    override fun onDestroy(){task?.cancel();super.onDestroy()}
}
