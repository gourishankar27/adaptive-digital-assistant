using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using Ada.Client;

namespace Ada.Desktop.Models;

/// <summary>Only local drawing operations and validated plain labels are supported.</summary>
public sealed class ExamplePlot : Observable
{
    internal const int Width=560,Height=178;
    private int level;
    public string Function {get;}
    public Illustration? Scene {get;}
    public bool Delay=>Function=="delay";
    public string Unit=>Delay?"ms":"‰";
    public bool Movable {get;}
    public string Name=>Delay?"Response delay in milliseconds":"Comparison level in parts per thousand";
    public string Caption=>Scene!=null?Scene.Label:Delay?$"Response at {500+Level} ms · offset {Level} ms"+(Level==0?" · traces coincide":""):
        $"Comparison level {Level} ‰ · {Level/10.0:0.#}%";
    public string Description=>Scene?.Label??(Explanation+" "+Caption);
    public string Explanation=>"Example · "+(Function switch
    {
        "delay"=>"Solid step at 500 ms. Dashed response follows after the selected delay.",
        "line"=>"Compare slopes. The dashed slope is a fraction of the solid slope.",
        "sine"=>"Compare amplitudes. Dashed wave amplitude is a fraction of the solid wave.",
        "sum"=>"The dashed curve adds a fraction of a second wave to the solid wave.",
        "growth"=>"The dashed growth rate ranges from zero to four times the solid rate.",
        "decay"=>"The dashed decay rate ranges from zero to four times the solid rate.",
        "step"=>"The dashed step reaches a fraction of the solid output.",
        _=>throw new InvalidDataException()
    });
    public int Level
    {
        get=>level;
        set
        {
            if(!Movable || value is <0 or >1000 || value==level)return;
            level=value;
            Raise();Raise(nameof(Caption));Raise(nameof(Description));Raise(nameof(Picture));
        }
    }
    internal ExamplePlot(ExampleGraph graph,string? function=null,bool movable=true)
    {
        if(!graph.Valid)throw new InvalidDataException();
        Function=function??graph.Function;
        level=function==null?graph.Level:Function=="delay"?0:500;
        Scene=function==null?graph.Picture:null;
        Movable=movable && Scene==null;
        _=Explanation;
    }

    internal static bool Safe(Point[][] shapes)=>
        shapes is {Length:>0 and <=200} && shapes.Sum(x=>x.Length)<=1024 &&
        shapes.All(x=>x.Length is >=2 and <=256 && x.All(p=>double.IsFinite(p.X)&&double.IsFinite(p.Y)&&
            p.X is >=0 and <=1 && p.Y is >=0 and <=1));

    internal Point[] Trace(bool changed)
    {
        double n=changed?Level/1000d:1;
        if(Function is "step" or "delay")
        {
            var start=Delay && changed?(500+Level)/2000d:0.25;
            double top=Delay?1:n;
            return [new(0,0),new(start,0),new(start,top),new(1,top)];
        }
        double rate=changed?4*n:1;
        var points=new Point[161];
        for(int i=0;i<points.Length;i++)
        {
            double t=i/160d,a=Math.Tau*t;
            double y=Function switch
            {
                "line"=>t*n,
                "growth"=>0.015*Math.Exp(rate*t),
                "decay"=>Math.Exp(-rate*t),
                "sine"=>0.5+0.45*n*Math.Sin(a),
                "sum"=>0.5+0.24*(Math.Sin(a)+(changed?n*Math.Sin(2*a):0)),
                _=>throw new InvalidDataException()
            };
            points[i]=new Point(t,y);
        }
        return points;
    }

    private static Brush Ink(string name,Brush fallback)
        =>Application.Current?.TryFindResource(name) as Brush??fallback;

    internal static bool Fits(double width,double height)=>double.IsFinite(width) && double.IsFinite(height) &&
        width>=340 && width<=8192 && height>=90 && height<=4096;
    internal static DrawingImage? Columns(int?[] counts)
    {
        if(counts.Length is <2 or >14 || counts.Any(x=>x is null or <0 or >100000))return null;
        var top=Math.Max(1,counts.Max()!.Value);
        var bars=counts.Select((x,i)=>new[]{new Point((i+0.5)/counts.Length,0),new Point((i+0.5)/counts.Length,(double)x!.Value/top)}).ToArray();
        if(!Safe(bars))return null;
        try
        {
            DrawingGroup group=new();
            using(var g=group.Open())
            {
                g.DrawRectangle(Ink("Pane",Brushes.Black),null,new Rect(0,0,460,56));
                g.DrawLine(new Pen(Ink("Muted",Brushes.Silver),1),new(0,54),new(460,54));
                var brush=Ink("Text",Brushes.White);
                foreach(var bar in bars)
                {
                    double height=50*bar[1].Y;
                    if(height>0)g.DrawRectangle(brush,null,new Rect(460*bar[0].X-10,54-height,20,height));
                }
            }
            var image=new DrawingImage(group);
            image.Freeze();
            return image;
        }
        catch(InvalidOperationException){return null;}
    }

    private static DrawingImage RenderIllustration(Illustration scene)
    {
        if(!scene.Valid)throw new InvalidDataException();
        var group=new DrawingGroup();
        using(var drawing=group.Open())
        {
            var bounds=new Rect(0,0,Width,Height);
            drawing.DrawRoundedRectangle(Ink("Pane",Brushes.Black),null,bounds,8,8);
            drawing.PushClip(new RectangleGeometry(bounds));
            foreach(var mark in scene.Shapes)
            {
                Brush brush=SystemParameters.HighContrast?SystemColors.WindowTextBrush:mark.Color switch
                {
                    "violet"=>Brushes.MediumPurple,"lilac"=>Brushes.Plum,"mint"=>Brushes.MediumAquamarine,
                    "gold"=>Brushes.SandyBrown,_=>Ink("Text",Brushes.White)
                };
                var pen=new Pen(brush,2.3);
                Point Position(int x,int y)=>new(10+x*(Width-20)/100d,10+y*(Height-20)/100d);
                var start=Position(mark.X,mark.Y);
                var end=Position(mark.X2,mark.Y2);
                var r=new Rect(start,end);
                switch(mark.Kind)
                {
                    case "line":drawing.DrawLine(pen,start,end);break;
                    case "circle":
                        var radius=Math.Min(r.Width,r.Height)/2;
                        drawing.DrawEllipse(null,pen,new Point(r.Left+r.Width/2,r.Top+r.Height/2),radius,radius);
                        break;
                    case "box":drawing.DrawRoundedRectangle(null,pen,r,4,4);break;
                    case "label":
                        var label=new FormattedText(mark.Text,CultureInfo.CurrentUICulture,FlowDirection.LeftToRight,
                            new Typeface("Segoe UI"),13,brush,1);
                        drawing.DrawText(label,new Point(Math.Min(Width-4-label.Width,start.X),Math.Min(Height-label.Height,start.Y)));
                        break;
                }
            }
            drawing.Pop();
        }
        group.Freeze();
        var image=new DrawingImage(group);
        image.Freeze();
        return image;
    }

    public DrawingImage? Picture
    {
        get
        {
            if(Scene!=null)return RenderIllustration(Scene);
            Point[][] traces=[Trace(false),Trace(true)];
            if(!Safe(traces))return null;
            DrawingGroup group=new();
            using(var g=group.Open())
            {
                g.DrawRectangle(Ink("Pane",Brushes.Black),null,new Rect(0,0,Width,Height));
                var text=Ink("Text",Brushes.White);
                if(!Label($"Example · {Function} · {Level} {Unit} · normalized output",16,3,530))return null;
                g.PushTransform(new TranslateTransform(0,26));
                var axis=new Pen(Ink("Muted",Brushes.Silver),1.5);
                Point ToScreen(Point p)=>new(60+470*p.X,109-84*p.Y);
                g.DrawLine(axis,new(53,112),new(53,12));
                g.DrawLine(axis,new(48,18),new(53,12));g.DrawLine(axis,new(58,18),new(53,12));
                g.DrawLine(axis,new(53,116),new(542,116));
                g.DrawLine(axis,new(536,111),new(542,116));g.DrawLine(axis,new(536,121),new(542,116));
                bool Label(string label,int x,int y,int max)
                {
                    var ft=new FormattedText(label,CultureInfo.InvariantCulture,FlowDirection.LeftToRight,
                        new Typeface("Segoe UI"),15,text,1);
                    if(ft.Width>max || ft.Height>24)return false;
                    g.DrawText(ft,new(x,y));
                    return true;
                }
                if(!Label("1",24,14,22)||!Label("0",24,96,22)||!Label("0",56,122,50)||
                    !Label(Delay?"500":"0.25",158,122,65)||!Label(Delay?"Time (ms)":"Time (s)",260,122,136)||
                    !Label(Delay?"2000":"1",493,122,60))return null;
                for(int i=0;i<2;i++)
                {
                    var pen=i==0?new Pen(Ink("Accent",Brushes.Violet),4):
                        new Pen(Ink("Cyan",Brushes.Cyan),2.5){DashStyle=DashStyles.Dash};
                    var curve=new StreamGeometry();
                    using(var line=curve.Open())
                    {
                        line.BeginFigure(ToScreen(traces[i][0]),false,false);
                        line.PolyLineTo(traces[i].Skip(1).Select(ToScreen).ToArray(),true,false);
                    }
                    g.DrawGeometry(null,pen,curve);
                }
                g.Pop();
            }
            group.Freeze();
            var image=new DrawingImage(group);
            image.Freeze();
            return image;
        }
    }
    internal BitmapSource Raster()
    {
        var reviewed=Picture??throw new InvalidDataException();
        var v=new DrawingVisual();
        using(var dc=v.RenderOpen())dc.DrawImage(reviewed,new Rect(0,0,Width,Height));
        var bmp=new RenderTargetBitmap(Width,Height,96,96,PixelFormats.Pbgra32);
        bmp.Render(v);
        bmp.Freeze();
        return bmp;
    }
    internal static byte[] Encode(BitmapSource bmp)
    {
        using var stream=new MemoryStream();
        var encoder=new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(bmp));
        encoder.Save(stream);
        return stream.ToArray();
    }
}
