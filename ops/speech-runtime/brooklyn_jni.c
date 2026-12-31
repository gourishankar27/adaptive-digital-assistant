// Connects ADA's BrooklynVoice (Kotlin) to Phonon's C interface, ptts.h from xn-ptts 0.10.2.
#include <jni.h>
#include "ptts.h"

typedef struct {
    JNIEnv *env;
    jobject heard;
    jmethodID accept;
} Listener;

static bool on_audio(const float *pcm, size_t count, void *user) {
    Listener *to = user;
    JNIEnv *env = to->env;
    jfloatArray samples = (*env)->NewFloatArray(env, (jsize)count);
    if (!samples) return false;
    (*env)->SetFloatArrayRegion(env, samples, 0, (jsize)count, pcm);
    jboolean more = (*env)->CallBooleanMethod(env, to->heard, to->accept, samples);
    (*env)->DeleteLocalRef(env, samples);
    return !(*env)->ExceptionCheck(env) && more;
}

JNIEXPORT jlong JNICALL Java_dev_ada_assistant_audio_BrooklynNative_open(JNIEnv *env, jobject self, jstring folder, jstring voice) {
    (void)self;
    PttsHandle *handle = NULL;
    const char *dir = (*env)->GetStringUTFChars(env, folder, NULL);
    const char *path = dir ? (*env)->GetStringUTFChars(env, voice, NULL) : NULL;
    if (path) {
        handle = ptts_new(dir, PTTS_UNIT_CPU, "en");
        if (handle && !(ptts_add_voice(handle, "brooklyn", path) && ptts_set_voice(handle, "brooklyn"))) {
            ptts_free(handle);
            handle = NULL;
        }
        (*env)->ReleaseStringUTFChars(env, voice, path);
    }
    if (dir) (*env)->ReleaseStringUTFChars(env, folder, dir);
    return (jlong)(intptr_t)handle;
}

// The text arrives as UTF-8 ending in a zero byte, because Java's own C strings are not real UTF-8.
JNIEXPORT jboolean JNICALL Java_dev_ada_assistant_audio_BrooklynNative_speak(JNIEnv *env, jobject self, jlong handle, jbyteArray text, jobject heard) {
    (void)self;
    Listener to = {env, heard, (*env)->GetMethodID(env, (*env)->GetObjectClass(env, heard), "accept", "([F)Z")};
    if (!to.accept) return JNI_FALSE;
    jbyte *words = (*env)->GetByteArrayElements(env, text, NULL);
    if (!words) return JNI_FALSE;
    PttsResult result;
    bool spoken = ptts_speak((PttsHandle *)(intptr_t)handle, (const char *)words, on_audio, &to, &result);
    (*env)->ReleaseByteArrayElements(env, text, words, JNI_ABORT);
    return spoken;
}

JNIEXPORT void JNICALL Java_dev_ada_assistant_audio_BrooklynNative_close(JNIEnv *env, jobject self, jlong handle) {
    (void)env;
    (void)self;
    ptts_free((PttsHandle *)(intptr_t)handle);
}
