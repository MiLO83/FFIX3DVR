#!/usr/bin/env python3
"""Execute production movie-eye copying on asymmetric camera fixtures."""
from pathlib import Path
import subprocess
import tempfile
source=(Path(__file__).resolve().parents[1]/'memoria-patch-source/FF9DepthVRFieldRenderer.cs').read_text()
source=source[source.index('public sealed class FF9DepthVRMovieSbsStereo'):]
def method(signature):
    start=source.index(signature); end=source.index('{',start)+1; level=1
    while level:
        if source[end]=='{':level+=1
        if source[end]=='}':level-=1
        end+=1
    return source[start:end]
code='''using System;
struct Rect { public float x,y,width,height; public Rect(float a,float b,float c,float d){x=a;y=b;width=c;height=d;} }
class Transform { public int position,rotation,localScale; }
class Camera { public Rect rect; public float aspect,depth; public int projectionMatrix,cullingMask; public bool enabled; public Transform transform=new Transform();
public void CopyFrom(Camera c){rect=c.rect;aspect=c.aspect;depth=c.depth;projectionMatrix=c.projectionMatrix;cullingMask=c.cullingMask;enabled=c.enabled;} }
class Tests {
Camera _mainCamera=new Camera{projectionMatrix=173,cullingMask=3,depth=4};
Rect _mainRect; float _mainAspect=1.7777778f; int _extraCullingMask=8;
int _basePosition=17,_baseRotation=29,_baseScale=31; bool _mainCameraWasEnabled;
'''+method('internal static Rect NativeMovieEyeRect(')+'\n'+method('private void CopyNativeMovieEye(')+'''
static void Equal(float a,float b){if(Math.Abs(a-b)>0.000001)throw new Exception(a+" != "+b);}
void Check(Rect rect,bool enabled){
 _mainRect=rect;_mainCameraWasEnabled=enabled;
 Camera left=new Camera(),right=new Camera();CopyNativeMovieEye(left,false);CopyNativeMovieEye(right,true);
 Equal(left.rect.x,rect.x/2);Equal(right.rect.x,.5f+rect.x/2);
 foreach(var eye in new[]{left,right}){
 Equal(eye.rect.width,rect.width/2);Equal(eye.rect.y,rect.y);Equal(eye.rect.height,rect.height);Equal(eye.aspect,_mainAspect);
 if(eye.projectionMatrix!=173 || eye.cullingMask!=11 || eye.enabled!=enabled || eye.transform.position!=17 || eye.transform.rotation!=29 || eye.transform.localScale!=31)throw new Exception("native movie altered");
 }
 Equal(left.depth,4);Equal(right.depth,4.01f);
}
static void Main(){var t=new Tests();foreach(bool enabled in new[]{true,false}){
 t.Check(new Rect(0,0,1,1),enabled);t.Check(new Rect(.1f,.2f,.8f,.6f),enabled);
}Console.WriteLine("PASS: both movie eye viewports, letterboxing, identical projection/pose, source aspect, layers and enabled state");}
}'''
with tempfile.TemporaryDirectory(prefix='ffix-native-movie-') as directory:
    root=Path(directory)
    (root/'Tests.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework></PropertyGroup></Project>')
    (root/'Program.cs').write_text(code)
    subprocess.run(['dotnet','run','--project',str(root/'Tests.csproj'),'--verbosity','quiet'],check=True)
