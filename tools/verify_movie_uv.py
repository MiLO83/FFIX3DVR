#!/usr/bin/env python3
"""Execute production UV/Alpha8 conversion helpers against asymmetric fixtures."""
from pathlib import Path
import subprocess
import tempfile
source=(Path(__file__).resolve().parents[1]/'memoria-patch-source/FF9DepthVRFieldRenderer.cs').read_text()
def method(signature):
    start=source.index(signature); opening=source.index('{',start); depth=1; end=opening+1
    while depth:
        if source[end]=='{':depth+=1
        if source[end]=='}':depth-=1
        end+=1
    return source[start:end]
code='''using System;
struct Vector2 { public float x,y; public Vector2(float a,float b){x=a;y=b;} }
struct Color32 { public byte r,g,b,a; public Color32(byte R,byte G,byte B,byte A){r=R;g=G;b=B;a=A;} }
class Texture2D { public Color32[] pixels; public Color32[] GetPixels32(){return pixels;} public void SetPixels32(Color32[] p){pixels=p;} public void Apply(bool a,bool b){} }
class Tests {
'''+method('internal static void CalculatePictureUv(')+'\n'+method('private static void CopyAlphaDepthToRgb(')+'''
static void Equal(float actual,float expected){if(Math.Abs(actual-expected)>0.000001)throw new Exception(actual+" != "+expected);}
static void Check(int w,int h,int x,int y,int stride,int height){
 Vector2 scale,offset; CalculatePictureUv(w,h,x,y,stride,height,out scale,out offset);
 Equal(offset.x,(float)x/stride); Equal(scale.x+offset.x,(float)(x+w)/stride);
 Equal(scale.y+offset.y,(float)y/height); Equal(offset.y,(float)(y+h)/height);
 if(scale.x<=0 || scale.y>=0)throw new Exception("wrong flip/rotation");
}
static void Main(){
 Check(1280,960,0,0,1280,960);
 Check(1365,1024,0,0,1376,1024);
 Check(101,57,5,3,112,64);
 bool rejected=false;try{Check(120,57,5,3,112,64);}catch(InvalidOperationException){rejected=true;}
 if(!rejected)throw new Exception("invalid crop accepted");
 foreach(byte value in new byte[]{0,1,127,254,255}){
  var t=new Texture2D{pixels=new[]{new Color32(255,255,255,value)}};
  CopyAlphaDepthToRgb(t); var p=t.pixels[0];
  if(p.r!=value || p.g!=value || p.b!=value || p.a!=255)throw new Exception("alpha depth conversion");
 }
 Console.WriteLine("PASS: crop corners, single Y flip, padded/cropped frames, invalid bounds, constant Alpha8 luminance");
}
}'''
with tempfile.TemporaryDirectory(prefix='ffix-uv-') as directory:
    root=Path(directory)
    (root/'Tests.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework></PropertyGroup></Project>')
    (root/'Program.cs').write_text(code)
    subprocess.run(['dotnet','run','--project',str(root/'Tests.csproj'),'--verbosity','quiet'],check=True)
