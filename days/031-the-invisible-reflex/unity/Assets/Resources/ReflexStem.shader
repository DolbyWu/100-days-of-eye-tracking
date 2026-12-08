Shader "RotationGaze/ReflexStem"
{
    Properties
    {
        _Color ("Tissue", Color) = (.51,.34,.49,1)
        _ModelStrength ("VOR teaching overlay", Range(0,1)) = 0
    }
    SubShader
    {
        Tags { "Queue"="Transparent-5" "RenderType"="Opaque" }
        Pass
        {
            ZWrite On
            CGPROGRAM
            #pragma vertex Vertex
            #pragma fragment Fragment
            #include "UnityCG.cginc"

            struct In { float4 vertex : POSITION; float3 normal : NORMAL; };
            struct Out { float4 clip : SV_POSITION; float3 world : TEXCOORD0; float3 normal : TEXCOORD1; };
            fixed4 _Color;
            float _ModelStrength;
            float4 _VN, _VI, _III;

            Out Vertex(In input)
            {
                Out output;
                output.clip = UnityObjectToClipPos(input.vertex);
                output.world = mul(unity_ObjectToWorld, input.vertex).xyz;
                output.normal = UnityObjectToWorldNormal(input.normal);
                return output;
            }

            float Area(float3 world, float4 anchor)
            {
                return 1 - smoothstep(anchor.w * .25, anchor.w, distance(world, anchor.xyz));
            }

            fixed4 Fragment(Out input) : SV_Target
            {
                float3 normal = normalize(input.normal);
                float depth = .40 + .59 * saturate(dot(normal, normalize(float3(.32,.62,.69))));
                float3 color = _Color.rgb * depth;
                float veins = max(Area(input.world, _VN), max(Area(input.world, _VI), Area(input.world, _III)));
                float3 lit = fixed3(.36, .98, .96) * (.65 + .35 * depth);
                return fixed4(lerp(color, lit, veins * _ModelStrength), 1);
            }
            ENDCG
        }
        Pass
        {
            ZWrite Off
            ZTest Always
            Cull Off
            Blend SrcAlpha One
            CGPROGRAM
            #pragma vertex VertexOverlay
            #pragma fragment FragmentOverlay
            #include "UnityCG.cginc"

            struct TissueInput { float4 vertex : POSITION; float3 normal : NORMAL; };
            struct TissuePixel { float4 clip : SV_POSITION; float3 world : TEXCOORD0; float3 normal : TEXCOORD1; };
            float _ModelStrength;
            float4 _VN, _VI, _III;

            TissuePixel VertexOverlay(TissueInput input)
            {
                TissuePixel output;
                output.clip = UnityObjectToClipPos(input.vertex);
                output.world = mul(unity_ObjectToWorld, input.vertex).xyz;
                output.normal = UnityObjectToWorldNormal(input.normal);
                return output;
            }

            float LocalTissue(float3 world, float4 anchor)
            {
                return 1 - smoothstep(anchor.w * .18, anchor.w, distance(world, anchor.xyz));
            }

            fixed4 FragmentOverlay(TissuePixel input) : SV_Target
            {
                float a = LocalTissue(input.world, _VN);
                float b = LocalTissue(input.world, _VI);
                float c = LocalTissue(input.world, _III);
                float active = max(a, max(b, c));
                float structure = .72 + .28 * saturate(dot(normalize(input.normal), normalize(float3(.42,.70,.44))));
                float intensity = pow(active, .72) * structure * smoothstep(.035, .47, _ModelStrength);
                clip(intensity - .01);
                float3 color = lerp(float3(.18,.94,.81), float3(.96,.57,.19), saturate(a - max(b, c)));
                return fixed4(color, intensity);
            }
            ENDCG
        }
    }
}

