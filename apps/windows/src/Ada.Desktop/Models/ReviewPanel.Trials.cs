using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    public Command Test {get;}

    private async Task Tests(ReviewSession c,Guid? claim=null,Guid? focus=null,TrialList? updated=null)
    {
        var data=updated??await c.Api.TrialsAsync(c.State,c.Scope,c.Stop,claim:claim);
        if(!Live(c))return;
        if(data.Draft is {} draft && !data.Items.Any(i=>i.Claim==draft.Claim))
        {
            Show(c,"Check this memory?","ADA will ask this question in isolation and compare the exact value and citation. The temporary answer never enters your chats.",
                [new("Expected answer · "+draft.Expected,draft.Quote,Button(c,"Confirm question and answer",async()=>
                {
                    if(Input.Trim().Length is <1 or >240){app.Notice="Use a question of 1 to 240 characters.";return;}
                    var result=await c.Api.TrialsAsync(c.State,c.Scope,c.Stop,"approve",draft.Claim,draft,Input.Trim());
                    if(Live(c))await Tests(c,claim:null,focus:result.Items.Single(x=>x.Claim==draft.Claim).Id,updated:result);
                }))],"Edit the question before confirming",draft.Question);
            return;
        }
        var entries=new List<PanelItem>();
        foreach(var row in data.Items.OrderByDescending(x=>x.Id==focus || x.Claim==claim))
        {
            var actions=new List<PanelButton>();
            if(row.Nights[0]=="gap")actions.Add(Button(c,"Check now",async()=>
            {
                var next=await c.Api.TrialsAsync(c.State,c.Scope,c.Stop,"run",row.Id);
                if(Live(c))await Tests(c,focus:row.Id,updated:next);
            }));
            actions.Add(Button(c,"Inspect nights",()=>
            {
                var results=row.Nights.Select((stage,i)=>new PanelItem(DateTimeOffset.UnixEpoch.AddDays(data.Day-i).ToString("D")+" · UTC",Stage(stage))).ToList();
                results.Insert(0,new("Expected · "+row.Expected,row.Quote,Button(c,"Back",()=>Tests(c,focus:row.Id)),Button(c,"Check source",()=>Source(c,row.Claim))));
                Show(c,"Recall history",row.Question,results);
                return Task.CompletedTask;
            }));
            actions.Add(Button(c,"Retire question",()=>
            {
                Show(c,"Retire this question?","The memory stays. This removes the question and its recorded checks.",[
                    new(row.Question,row.Expected,Button(c,"Keep",()=>Tests(c)),Button(c,"Remove question and checks",async()=>
                    {
                        var result=await c.Api.TrialsAsync(c.State,c.Scope,c.Stop,"retire",row.Id,row);
                        if(Live(c))await Tests(c,updated:result);
                    }))]);
                return Task.CompletedTask;
            }));
            var days=string.Join(" · ",row.Nights.Select(x=>x=="gap"?"–":x=="pass"?"✓":"×"));
            string recent=row.Attempts.Length==0?"":"\nLast check · "+string.Join(" then ",row.Attempts.Select(Stage));
            entries.Add(new((row.Regression?"Possible regression · ":"")+row.Question,days+"\nTonight · "+Stage(row.Nights[0])+recent,actions.ToArray()));
        }
        Show(c,"Memory checks",entries.Count==0?"Choose Test recall on a fact in Memory to add your first question.":
            "14 nights, newest first · ✓ passed · × missed · – no result. A gap never counts as a miss.",entries);
    }

    private static string Stage(string stage)=>stage switch
    {
        "pass"=>"Correct answer and source",
        "retrieval"=>"The fact was missing from retrieval.",
        "selection"=>"The fact did not fit the selected evidence.",
        "citation"=>"The citation was missing, incorrect or ambiguous.",
        "answer"=>"The answer differed from the confirmed value.",
        _=>"No result"
    };
}
