using System;

namespace NeonResearch
{
    /// <summary>Independent decoder of the documented big-endian Neon wire layouts.
    /// Not the SDK's converted coordinate representation. No physical accuracy claim.</summary>
    public static class NeonWireDecoder
    {
        public sealed class Datum
        {
            public bool supported, worn, binocular, eyeState, dualMonocular;
            public float x=float.NaN, y=float.NaN, leftPupil=float.NaN, rightPupil=float.NaN;
            public float leftX=float.NaN,leftY=float.NaN,rightX=float.NaN,rightY=float.NaN;
            public float opticalLx, opticalLy, opticalLz, opticalRx, opticalRy, opticalRz;
        }
        private static float F(byte[] bytes,int offset)
        {
            int bits = bytes[offset] << 24 | bytes[offset + 1] << 16 | bytes[offset + 2] << 8 | bytes[offset + 3];
            return BitConverter.Int32BitsToSingle(bits);
        }
        public static Datum Decode(byte[] bytes)
        {
            var d=new Datum(); if(bytes==null)return d;
            int n=bytes.Length;
            if(n!=9&&n!=17&&n!=25&&n!=65&&n!=89&&n!=105)return d;
            d.supported=true;d.worn=bytes[8]==255;d.binocular=n!=17;
            if(d.binocular){d.x=F(bytes,0);d.y=F(bytes,4);}
            d.eyeState=n==65||n==89||n==105;
            if(d.eyeState)
            {
                d.leftPupil=F(bytes,9); d.rightPupil=F(bytes,37);
                d.opticalLx=F(bytes,25); d.opticalLy=F(bytes,29); d.opticalLz=F(bytes,33);
                d.opticalRx=F(bytes,53); d.opticalRy=F(bytes,57); d.opticalRz=F(bytes,61);
            }
            d.dualMonocular=n==17||n==25||n==105;
            if(n==17){d.leftX=F(bytes,0);d.leftY=F(bytes,4);d.rightX=F(bytes,9);d.rightY=F(bytes,13);}
            else if(d.dualMonocular){int i=n==25?9:89;d.leftX=F(bytes,i);d.leftY=F(bytes,i+4);d.rightX=F(bytes,i+8);d.rightY=F(bytes,i+12);}
            return d;
        }
    }
}
