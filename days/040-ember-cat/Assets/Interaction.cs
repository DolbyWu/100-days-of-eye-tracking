using System;
using System.Text;
public class Interaction {
    public bool Mapped;
    public float X,Y;
    static int Int(byte[] b,int i)=>b[i]<<24|b[i+1]<<16|b[i+2]<<8|b[i+3];
    public bool Packet(byte[] b,double now){
        if(b.Length<16||Encoding.ASCII.GetString(b,0,8)!="#bundle\0")return false;
        float x=-1,y=-1;bool valid=false,tracked=false;
        for(int i=16;i<b.Length;){
            if(i>b.Length-4)return false;
            int n=Int(b,i);i+=4;
            if(n<12||n>b.Length-i)return false;
            int z=Array.IndexOf(b,(byte)0,i,n);
            if(z<0||b[i+n-8]!=44||b[i+n-7]!=102)return false;
            float v=BitConverter.Int32BitsToSingle(Int(b,i+n-4));
            switch(Encoding.ASCII.GetString(b,i,z-i)){
                case "/gx":x=v;break;
                case "/gy":y=1-v;break;
                case "/valid":tracked=v==1;break;
                case "/surface_on":valid=v==1;break;

            }
            i+=n;
        }
        Mapped=valid&&tracked&&x>=0&&x<=1&&y>=0&&y<=1;
        X=x;Y=y;
        return true;
    }
}
