using System.Text.Json;
using System.Windows;
using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public sealed class DrawingTests
{
    [Fact]
    public void Illustrated_shapes_stay_in_a_small_inert_vocabulary()
    {
        var dot=new ShapeMark("circle","gold",20,40,40,60,"");
        var pic=new Illustration("Evening",[dot,new("label","mint",50,20,0,0,"Moon")]);
        Assert.True((Example() with {Picture=pic}).Valid);
        Assert.False((dot with {Kind="path"}).Valid);
        Assert.False((dot with {X2=101}).Valid);
        Assert.False((dot with {Color="#fff"}).Valid);
        Assert.False((pic with {Label="<svg>"}).Valid);
        Assert.False((pic with {Shapes=Enumerable.Repeat(dot,25).ToArray()}).Valid);
        Assert.Throws<JsonException>(()=>JsonSerializer.Deserialize<ShapeMark>("""{"Kind":"circle","href":"any"}"""));
    }

    private static ExampleGraph Example()=>new(1,Guid.NewGuid(),"note",Guid.NewGuid(),false,"delay",0,"ms","Example · Test delay");
    [Fact]
    public void Sixty_bounded_comparisons_and_delta()
    {
        var g=Example();
        string[] names=["delay","line","sine","step","decay","growth","sum"];
        for(int i=0;i<60;i++)
        {
            var view=new ExamplePlot(g,names[i%7]){Level=i*1000/59};
            Assert.True(ExamplePlot.Safe([view.Trace(false),view.Trace(true)]));
        }
        var delay=new ExamplePlot(g);
        Assert.Equal(delay.Trace(false),delay.Trace(true));
        var before=delay.Description;
        delay.Level=250;
        Assert.Equal(250,(delay.Trace(true)[1].X-delay.Trace(false)[1].X)*2000);
        Assert.NotEqual(before,delay.Description);
        Assert.Contains("750 ms",delay.Description);
        delay.Level=1001;
        Assert.Equal(250,delay.Level);
        Assert.True(ExamplePlot.Fits(340,100));
        Assert.False(ExamplePlot.Fits(270,100));
        Assert.False(ExamplePlot.Fits(340,double.PositiveInfinity));
    }

    [Fact]
    public void Malformed_graphs_cannot_supply_drawing_instructions()
    {
        var g=Example();
        Assert.False((g with {Unit="s"}).Valid);
        Assert.False((g with {Function="run"}).Valid);
        Assert.False((g with {Level=5000}).Valid);
        Assert.False((g with {Alternative="Example · <script>"}).Valid);
        Assert.False((g with {Alternative="Example · "+new string('x',151)}).Valid);
        var text=JsonSerializer.Serialize(g,AdaHttp.Json);
        Assert.Throws<JsonException>(()=>JsonSerializer.Deserialize<ExampleGraph>(text[..^1]+",\"href\":\"run\"}",AdaHttp.Json));
        foreach(var x in new[]{double.NaN,double.PositiveInfinity,double.NegativeInfinity,1.5,double.MaxValue})
            Assert.False(ExamplePlot.Safe([[new(x,0),new(0,0)]]));
        Assert.False(ExamplePlot.Safe(Enumerable.Repeat(new Point[2],201).ToArray()));
        Assert.False(ExamplePlot.Safe([new Point[257]]));
        Assert.False(ExamplePlot.Safe(Enumerable.Repeat(new Point[200],6).ToArray()));
    }
}
