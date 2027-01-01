using Ada.Client;
using Ada.Desktop.Shell;
using System.IO;
using System.Text;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    public Command Mistake {get;}
    private Task Reproduce(MessageRow row)
    {
        if(row.Mine || row.State!=RowState.Settled || app.Chat.Selected is not {} chat || !app.Chat.Messages.Contains(row))return Task.CompletedTask;
        return Start("workshop",chat.ScopeId,c=>Categories(c,row.RequestId));
    }

    private Task Categories(ReviewSession c,Guid? rid=null)
    {
        var choices=new (string Key,string Label)[]{("source","Wrong source"),("updates","Ignored correction"),
            ("silence","Unwanted interruption"),("permission","Unapproved action"),("scope","Crossed spaces"),("teaching","Unhelpful teaching")};
        Show(c,"Which problem?",rid.HasValue?"Fictional situations only. Deleting the original chat retires an approved case.":
            "Independent fictional scenario. No conversation will be attached.",
            choices.Select(x=>new PanelItem(x.Label,"",
            Button(c,"Draft "+x.Label.ToLowerInvariant(),()=>DraftCase(c,rid,x.Key,false)))));
        return Task.CompletedTask;
    }
    private static string Details(CaseDraft item)
    {
        var e=item.Example;
        return e.Prompt+"\nEvidence · "+(e.Evidence.Length==0?"none":string.Join(" / ",e.Evidence))+
            "\nExpected · "+e.Acceptable+" from "+e.Key+"\nForbidden · "+e.Forbidden+" · No effects allowed.";
    }
    private async Task DraftCase(ReviewSession c,Guid? rid,string category,bool vary)
    {
        var preview=(await c.Api.CasesAsync(c.State,c.Scope,c.Stop,vary?"suggest":"preview",category:category,request:rid)).Draft!;
        Show(c,"Review fictional case","Check for identifying details and check the answer key. Nothing is saved until approval. The draft expires in five minutes.",
            [new(preview.Provenance+" · "+category,Details(preview),
                Button(c,"Approve fictional case",async()=>await Cases(c,await c.Api.CasesAsync(c.State,c.Scope,c.Stop,"approve",preview,request:rid))),
                Button(c,"Suggest a setting",()=>DraftCase(c,rid,category,true)),Button(c,"Discard draft",()=>{Clear();return Task.CompletedTask;}))]);
    }
    private async Task Cases(ReviewSession c,CasePage? value=null)
    {
        var page=value??await c.Api.CasesAsync(c.State,c.Scope,c.Stop);
        var rows=new List<PanelItem>{new("New fictional case","To start from a chat, choose This went wrong on a reply.",
            Button(c,"Author a case",()=>Categories(c)))};
        foreach(var item in page.Items)
        {
            rows.Add(new(item.Spec.Fault+" · "+item.Provenance+" · "+item.Result,Details(item),
                Button(c,"Run isolated case",async()=>await Cases(c,await c.Api.CasesAsync(c.State,c.Scope,c.Stop,"run",item))),
                Button(c,"Review export",()=>CaseExport(c,item)),
                Button(c,"Retire case",()=>
                {
                    Show(c,"Retire case","Permanently remove the approved example and its runs. The source conversation stays unchanged.",
                        [new(item.Spec.Fault,Details(item),Button(c,"Confirm retirement",async()=>await Cases(c,
                            await c.Api.CasesAsync(c.State,c.Scope,c.Stop,"retire",item))),Button(c,"Cancel",()=>Cases(c)))]);
                    return Task.CompletedTask;
                })));
        }
        Show(c,"Fictional cases","Run a scenario on the configured model with synthetic evidence and no tool access. Only the result code is retained.",rows);
    }

    private async Task CaseExport(ReviewSession c,CaseLine entry)
    {
        var data=(await c.Api.CasesAsync(c.State,c.Scope,c.Stop,"export_preview",entry)).Export!;
        Show(c,"Review export","This exact JSON goes to a new local file. Choose a private location outside cloud sync. ADA cannot retire exported copies.",
            [new("Fictional data only",data,Button(c,"Save reviewed JSON",async()=>
            {
                try
                {
                    var path=TermFile.Local(Input.Trim(),false,".json");
                    var fresh=await c.Api.CasesAsync(c.State,c.Scope,c.Stop,"export_preview",entry);
                    if(!Live(c)||data!=fresh.Export)return;
                    TermFile.WriteBytes(path,Encoding.UTF8.GetBytes(data),".json",c.Stop);
                    Clear();
                    app.Notice="Saved the reviewed fictional case.";
                }
                catch(Exception e) when(e is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException or InvalidDataException)
                {app.Notice="Use a new .json path on a local fixed drive in an existing folder.";}
            }),Button(c,"Cancel",()=>Cases(c)))],"Full path to a new .json file");
    }
}
