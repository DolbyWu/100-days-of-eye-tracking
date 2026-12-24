using System;
using System.Text;
public class Interaction {
    public int Zone=-1, Pinned=-1;
    public float Dwell;
    public bool Mapped;
    public float X,Y;
    int hover=-1, blinks=-1;
    double first=-10, lastHit=-10;
    public void Point(int hit,float dt,double now){
        if(hit!=hover){hover=hit;Dwell=0;}
        if(hit>=0){
            lastHit=now;
            Dwell=Math.Min(1,Dwell+dt/.45f);
            if(Dwell>=1)Zone=hit;
        }else if(now-lastHit>.85)Zone=-1;
    }
    public void Blink(double now){
        if(now-first>=.1 && now-first<=.72){Pinned=Pinned==Zone?-1:Zone;first=-10;}
        else first=now;
    }
    static int Int(byte[] b,int i)=>b[i]<<24|b[i+1]<<16|b[i+2]<<8|b[i+3];
    public bool Packet(byte[] b,double now){
        if(b.Length<16||Encoding.ASCII.GetString(b,0,8)!="#bundle\0")return false;
        float x=-1,y=-1;int count=-1;bool valid=false,tracked=false;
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
                case "/blink":count=(int)v;break;
            }
            i+=n;
        }
        Mapped=valid&&tracked&&x>=0&&x<=1&&y>=0&&y<=1;
        X=x;Y=y;
        if(count>=0){
            if(blinks>=0&&count>blinks&&now-lastHit<.85)Blink(now);
            blinks=count;
        }
        return true;
    }
}
