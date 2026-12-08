Shader "RotationGaze/ReflexPathway"
{
    Properties
    {
        _PathStrength ("Path visibility", Range(0,1)) = 0
        _TravelDelay ("Branch delay", Float) = 0
    }
    SubShader
    {
        Tags { "Queue"="Transparent+30" "RenderType"="Transparent" }
        Pass
        {
            Blend SrcAlpha One
            Cull Off
            ZWrite Off
            ZTest Always
            CGPROGRAM
            #pragma vertex Vertex
            #pragma fragment Fragment
            #include "UnityCG.cginc"

            struct VertexIn { float4 position : POSITION; float2 uv : TEXCOORD0; };
            struct VertexOut { float4 position : SV_POSITION; float2 uv : TEXCOORD0; };
            float _PathStrength, _TravelDelay;

            VertexOut Vertex(VertexIn input)
            {
                VertexOut output;
                output.position = UnityObjectToClipPos(input.position);
                output.uv = input.uv;
                return output;
            }

            fixed4 Fragment(VertexOut input) : SV_Target
            {
                float across = abs(input.uv.y * 2 - 1);
                float core = 1 - smoothstep(.12, .34, across);
                float halo = 1 - smoothstep(.18, 1, across);
                float travel = frac(_Time.y * 1.42) * 1.58 - .18 - _TravelDelay;
                float pulse = 1 - smoothstep(.015, .21, abs(input.uv.x - travel));
                float3 color = lerp(float3(.08, .73, .78), float3(.88, 1, .96), core * (.37 + .63 * pulse));
                float alpha = (core * (.46 + .54 * pulse) + halo * (.12 + .32 * pulse)) * _PathStrength;
                return fixed4(color, saturate(alpha));
            }
            ENDCG
        }
    }
}
