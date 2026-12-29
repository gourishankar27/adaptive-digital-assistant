package dev.ada.assistant.ui

import android.Manifest
import android.app.KeyguardManager
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Matrix
import android.os.SystemClock
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.*
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.draw.clip
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.*
import dev.ada.assistant.audio.clipDigest
import dev.ada.assistant.data.*
import java.util.*
import kotlinx.coroutines.*

data class VisionState(val id:UUID?=null,val busy:Boolean=false,val notice:String?=null,val answer:FrameAnswer?=null,val review:NoteChange?=null)
class VisionController(api:AdaApi,tasks:CoroutineScope,expired:()->Unit):
    PrivateScreen<VisionState>(api,tasks,expired,{VisionState()}) {
    private val device=UUID.randomUUID()
    private var cancel:(()->Unit)?=null
    override fun clear(){cancel?.invoke();cancel=null;super.clear()}
    override fun busy(value:Boolean){s=s.copy(busy=value)}
    override fun failed(){s=VisionState(notice="No verified result. Try a typed description instead.")}
    fun start(id:UUID){
        clear()
        request{c,n->
            require(c.server.isHttps)
            read(n,api.me(c))
            s=VisionState(id=id)
        }
    }
    internal fun previewNote(id:UUID,title:String,where:String,sample:String?,safe:()->Boolean){
        if(!safe() || s.id!=id || s.busy)return
        request{c,n->
            val a=read(n,api.sourceAccess(c,id,"objects",null))
            require(a.enabled && a.scope_id==id && a.source=="objects" && a.epoch==c.dataEpoch && safe())
            val note=NoteChange(UUID.randomUUID(),a.epoch,a.sequence,a.revision,UUID.randomUUID(),
                "objects",System.currentTimeMillis(),title,where,object_event="camera_review",
                crop_rgb=sample,crop_consent=sample?.let{"retain_encrypted"})
            s=VisionState(id=id,review=note)
        }
    }
    internal fun saveNote(id:UUID,note:NoteChange,safe:()->Boolean){
        if(!safe() || s.id!=id || s.busy || note!=s.review)return
        request{c,n->
            check(safe())
            val saved=read(n,api.privateSave(c,id,note))
            require(saved.record_id==note.record_id && saved.source=="objects" && saved.reviewed &&
                saved.has_crop==(note.crop_rgb!=null) && saved.text==note.text && saved.title==note.title && safe())
            s=VisionState(notice="Reviewed observation saved in Where I left it.")
        }
    }
    internal fun submit(id:UUID,img:PreviewRGB,text:String,processor:String,safe:()->Boolean){
        if(!safe() || s.id!=id || s.busy)return
        val copy=img.rgb.copyOf()
        img.clear()
        request{c,n->
            try{
                val started=SystemClock.elapsedRealtime()
                check(safe() && c.server.isHttps)
                val t=read(n,api.openFrame(c,id,FrameOpening(device,requireNotNull(c.dataEpoch),"camera",
                    img.width,img.height,clipDigest(copy),true,true,true,processor=processor.takeIf{it=="asu"})))
                val binding=FrameBinding(device,t.capture_id)
                val scope=CoroutineScope(currentCoroutineContext()+NonCancellable)
                cancel={scope.launch{runCatching{api.cancelFrame(c,id,binding)}}}
                require(t.device_id==device && t.ttl_ms==30000L && safe() && SystemClock.elapsedRealtime()-started<t.ttl_ms)
                val answer=read(n,api.inspectFrame(c,id,FrameUpload(device,t.capture_id,text,Base64.getEncoder().encodeToString(copy),true,true)))
                require(answer.capture_id==t.capture_id && answer.uncertain && answer.basis==processor && safe() &&
                    SystemClock.elapsedRealtime()-started<t.ttl_ms)
                cancel=null
                s=VisionState(answer=answer)
            }finally{copy.fill(0);cancel?.invoke();cancel=null}
        }
    }
}

private fun reduceImage(input:ImageProxy):PreviewRGB{
    require(input.width.toLong()*input.height<=24000000)
    val original=input.toBitmap()
    try{
        val scale=minOf(1f,224f/maxOf(original.width,original.height))
        val matrix=Matrix().apply{postScale(scale,scale);postRotate(input.imageInfo.rotationDegrees.toFloat())}
        val small=Bitmap.createBitmap(original,0,0,original.width,original.height,matrix,true)
        try{
            val bytes=ByteArray(small.width*small.height*3)
            for(i in 0 until bytes.size/3){
                val c=small.getPixel(i%small.width,i/small.width)
                bytes[i*3]=(c shr 16).toByte()
                bytes[i*3+1]=(c shr 8).toByte()
                bytes[i*3+2]=c.toByte()
            }
            return PreviewRGB(small.width,small.height,bytes)
        }finally{if(small!==original)small.recycle()}
    }finally{original.recycle()}
}

@Composable private fun OneShutter(safe:()->Boolean,finish:(PreviewRGB?)->Unit){
    val context=LocalContext.current
    val owner=LocalLifecycleOwner.current
    val surface=remember{PreviewView(context).apply{implementationMode=PreviewView.ImplementationMode.COMPATIBLE}}
    val gate=remember{Shutter()}
    val executor=ContextCompat.getMainExecutor(context)
    var capture by remember{mutableStateOf<ImageCapture?>(null)}
    var active by remember{mutableStateOf(true)}
    DisposableEffect(owner){
        val future=ProcessCameraProvider.getInstance(context)
        var provider:ProcessCameraProvider?=null
        val preview=Preview.Builder().build().also{it.surfaceProvider=surface.surfaceProvider}
        val still=ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY).build()
        future.addListener({
            if(active && safe())runCatching{
                provider=future.get()
                provider?.bindToLifecycle(owner,CameraSelector.DEFAULT_BACK_CAMERA,preview,still)
                capture=still
            }.onFailure{finish(null)}
        },executor)
        onDispose{active=false;gate.close();provider?.unbind(preview,still)}
    }
    AndroidView(factory={surface},modifier=Modifier.fillMaxWidth().height(280.dp).clip(MaterialTheme.shapes.large))
    AdaButton({
        val camera=capture
        if(camera!=null && gate.fire(context.checkSelfPermission(Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED,safe())){
            capture=null
            runCatching{
                camera.takePicture(executor,object:ImageCapture.OnImageCapturedCallback(){
                    override fun onCaptureSuccess(image:ImageProxy){
                        try{if(active && safe())finish(runCatching{reduceImage(image)}.getOrNull())}
                        finally{image.close()}
                    }
                    override fun onError(exception:ImageCaptureException){if(active)finish(null)}
                })
            }.onFailure{finish(null)}
        }
    },Modifier.fillMaxWidth(),enabled=capture!=null){AdaIconGlyph(AdaIcon.Camera,Modifier.size(20.dp));Text("Capture one frame",Modifier.padding(start=AdaSpacing.small))}
}

@Composable private fun FramePreview(img:PreviewRGB,change:(PreviewRGB)->Unit){
    var generation by remember(img){mutableIntStateOf(0)}
    val bitmap=remember(img,generation){
        val colors=IntArray(img.width*img.height){i->
            android.graphics.Color.rgb(img.rgb[i*3].toInt() and 255,img.rgb[i*3+1].toInt() and 255,img.rgb[i*3+2].toInt() and 255)
        }
        Bitmap.createBitmap(colors,img.width,img.height,Bitmap.Config.ARGB_8888).also{colors.fill(0)}
    }
    DisposableEffect(bitmap){onDispose{bitmap.recycle()}}
    Image(bitmap.asImageBitmap(),"Selected private frame",Modifier.fillMaxWidth().height(240.dp).clip(MaterialTheme.shapes.large))
    var bounds by remember(img){mutableStateOf("0,0,${img.width/2},${img.height/2}")}
    AdaHint("Pixels · ${img.width} × ${img.height}. Adjust the rectangle from the top left.")
    AdaField(bounds,{bounds=it.take(28)},label={Text("Left, top, right, bottom")},singleLine=true)
    val parts=bounds.split(",").map{it.trim().toIntOrNull()?:-1}
    if(parts.size==4){
        val (x,y,r,b)=parts
        if(x in 0 until r && y in 0 until b && r<=img.width && b<=img.height){
            AdaActions{
                AdaOutlinedButton({img.mask(x,y,r,b);generation++}){Text("Black out rectangle")}
                if(r-x>=16 && b-y>=16)AdaOutlinedButton({change(img.crop(x,y,r,b))}){Text("Keep only rectangle")}
            }
        }
    }
}

@Composable internal fun VisionScreen(ctrl:VisionController,scopes:List<ScopeDto>,processor:String){
    val s by ctrl.state.collectAsStateWithLifecycle()
    val context=LocalContext.current
    val owner=LocalLifecycleOwner.current
    val lock=context.getSystemService(KeyguardManager::class.java)
    val view=LocalView.current
    var image by remember{mutableStateOf<PreviewRGB?>(null)}
    var text by remember{mutableStateOf("")}
    var notice by remember{mutableStateOf("")}
    val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){
        notice=if(it)"Permission granted. Choose a scope again to open the camera." else "Camera unavailable. Use a manual note."
    }
    fun safe()=view.hasWindowFocus() && owner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED) &&
        !lock.isDeviceLocked && !lock.isKeyguardLocked
    fun clear(){image?.clear();image=null;text="";ctrl.clear()}
    DisposableEffect(owner){
        val observer=LifecycleEventObserver{_,e->if(e==Lifecycle.Event.ON_PAUSE)clear()}
        owner.lifecycle.addObserver(observer)
        onDispose{owner.lifecycle.removeObserver(observer);clear()}
    }
    LaunchedEffect(s.id,s.answer){
        if(s.id!=null || s.answer!=null){
            repeat(240){if(!safe()){clear();return@LaunchedEffect};delay(250)}
            clear()
        }
    }
    AdaFeaturePage("One frame","Ask one question about one photo you review first.",AdaIcon.Camera){
        AdaCallout(if(processor=="asu") "ASU receives the reviewed frame and question for native vision. Check its answer for errors. No gallery copy."
            else "Review before sending. Pixel measurements only. No object or text recognition. No gallery copy.",icon=AdaIcon.Shield)
        if(processor=="asu")AdaHint("ADA sends a small copy of the photo. Move close, and expect fine print and distant details to be unreadable.")
        (s.notice?:notice).takeIf{it.isNotBlank()}?.let{AdaNotice(it)}
        s.answer?.let{AdaCard("Answer",icon=AdaIcon.Spark,highlighted=true){Text(it.answer)}}
        val id=s.id
        val frame=image
        val review=s.review
        LaunchedEffect(id,review){if(id==null || review!=null){image?.clear();image=null;text=""}}
        if(s.busy)AdaBusy("Checking…")
        else if(id==null){
            AdaScopePicker(scopes,null,true,explanation="Choosing a scope opens the camera.",preview = listOf(AdaIcon.Camera to "Take one photo. It is not copied to your gallery.", AdaIcon.Review to "Crop it or black out anything you do not want to send.", AdaIcon.Chat to "Ask one question about it.")){area->
                if(safe()){
                    clear()
                    if(context.checkSelfPermission(Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED)
                        ctrl.start(area)
                    else permission.launch(Manifest.permission.CAMERA)
                }
            }
        }else if(review!=null){
            AdaCard(review.title,java.time.Instant.ofEpochMilli(review.observed_at).toString(),AdaIcon.Review,highlighted=true){
                Text(review.text)
                val crop=review.crop_rgb
                if(crop!=null){
                    AdaHint("Include this encrypted crop in local history and managed backups")
                    SmallCrop(crop)
                }else AdaHint("Text only")
                AdaButton({ctrl.saveNote(id,review,::safe)},Modifier.fillMaxWidth()){Text("Save this observation")}
            }
        }else if(frame==null){
            OneShutter(::safe){img->
                if(img==null){clear();notice="Camera could not capture."}
                else image=img
            }
        }else{
            AdaCard("Review the frame","Hide or crop anything you do not want to send.",AdaIcon.Review){FramePreview(frame){image=it}}
            AdaCard("Ask about it",icon=AdaIcon.Chat,highlighted=true){
                AdaField(text,{text=it.take(300)},label={Text("One question")})
                AdaButton({if(safe()){ctrl.submit(id,frame,text,processor,::safe);image=null;text=""}},Modifier.fillMaxWidth(),enabled=text.isNotBlank()){Text(if(processor=="asu") "Send one frame to ASU" else "Send reviewed frame once")}
            }
            key(frame){
                var name by remember{mutableStateOf("")}
                var place by remember{mutableStateOf("")}
                var crop by remember{mutableStateOf(false)}
                AdaCard("Or save where you left something","Enable Where I left it in Private history first.",AdaIcon.Search){
                    AdaField(name,{name=it.take(120)},label={Text("Object label")},singleLine=true)
                    AdaField(place,{place=it.take(500)},label={Text("Where you saw it")})
                    if(frame.width>=32 && frame.height>=32)
                        AdaToggle(crop,"Keep an encrypted 32 × 32 center crop with this note",{crop=it})
                    AdaOutlinedButton({if(safe()){
                        val sample=if(crop)frame.centerSample() else null
                        frame.clear();image=null
                        ctrl.previewNote(id,name,place,sample,::safe)
                    }},Modifier.fillMaxWidth(),enabled=name.isNotBlank() && place.isNotBlank()){Text("Review observation and discard full frame")}
                }
            }
            AdaTextButton({frame.clear();image=null;text=""}){Text("Discard and retake")}
        }
        if(id!=null || s.answer!=null || s.busy)AdaOutlinedButton({clear()},Modifier.fillMaxWidth()){Text("Cancel and clear")}
    }
}

@Composable internal fun SmallCrop(crop:String){
    val image=remember(crop){
        val bytes=Base64.getDecoder().decode(crop)
        try{
            val pixels=IntArray(1024){i->android.graphics.Color.rgb(bytes[3*i].toInt() and 255,
                bytes[3*i+1].toInt() and 255,bytes[3*i+2].toInt() and 255)}
            Bitmap.createBitmap(pixels,32,32,Bitmap.Config.ARGB_8888).also{pixels.fill(0)}
        }finally{bytes.fill(0)}
    }
    DisposableEffect(image){onDispose{image.recycle()}}
    Image(image.asImageBitmap(),"Reviewed center crop",Modifier.size(128.dp))
}
