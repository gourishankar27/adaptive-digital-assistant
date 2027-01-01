using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Recovery(ReviewSession c,bool move,Guid? approval=null)
    {
        var data=await c.Api.RecoveryAsync(c.Scope,c.State,approval,c.Stop);
        if(!Live(c))return;
        var rows=new List<PanelItem>();
        string heading=move?"Move ADA":approval==null?"Practise recovery":"Recovery result";
        string note=data.Synthetic?"Simulation · no real backup accessed. ":"";
        if(data.Ready)
        {
            var stamp=data.SnapshotAt>0?DateTimeOffset.FromUnixTimeMilliseconds(data.SnapshotAt).LocalDateTime.ToString("g"):"Example";
            rows.Add(new($"Owner backup · {stamp}",$"Schema {data.SchemaHead} · {data.Tables} tables · {data.Entries} journal files · {data.Bytes:N0} encrypted bytes"));
        }
        else note+="No matching verified backup is available. Check the managed folder, keys and latest deletion list in Check-up. ";
        if(move)
        {
            note+="Guide only. No files will be moved.";
            rows.Add(new("Pack on the source","Use the offline Move ADA guide. Include encrypted history, database documents, managed journal and model checksums. Carry the current erasures separately."));
            rows.Add(new("Restore paused","Use an empty destination. Match the owner, app version, schema, disk space and model files. Review restored data and set a new password."));
            rows.Add(new("Set up again","Windows sign-in, credentials, local media and model files stay behind. Review permissions and routines again."));
            rows.Add(new("One active installation","Require a release receipt from the stopped source before accepting. If the source is unavailable, stay paused. Return the receipt before resuming the source."));
        }
        else if(data.Verified)
            note+=data.Synthetic?"Walkthrough complete.":"Isolated restore passed. No open sessions. The temporary service has been removed.";
        else if(data.Ready && data.Stamp is Guid stamp)
            rows.Add(new("Rehearse this entire backup","Start a temporary local database in Docker, replay current erasures, check the restored contents and remove the test database. The running database stays unchanged. Review expires in two minutes.",
                Button(c,"Confirm isolated restore",()=>Recovery(c,false,stamp))));
        Show(c,heading,note,rows);
    }
}
