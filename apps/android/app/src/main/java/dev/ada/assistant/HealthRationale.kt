package dev.ada.assistant

import android.app.Activity
import android.os.Bundle
import android.widget.TextView

/** The system can open this explanation without any ADA account or data. */
class HealthRationale:Activity(){
    override fun onCreate(savedInstanceState:Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(TextView(this).apply {
            textSize=18f
            setPadding(48,72,48,48)
            text="ADA health permissions\n\nRead sleep intervals, step counts or heart-rate averages from the source you select. Each type is optional. Only foreground reads are supported. Review selected records before saving to your own ADA server. Automatic intake is off by default and needs separate approval. Stored records and backups are encrypted.\n\nStop access in Health Connect or in ADA. Delete retained copies separately in Health and listening. ADA never writes to Health Connect. Estimates are for personal reflection only."
        })
    }
}