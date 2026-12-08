Shader "RotationGaze/PorousSkull"
{
    Properties
    {
        _BodyOpacity ("Bone opacity", Range(0,1)) = .44
        _BoneColor ("Bone", Color) = (.62,.82,.89,1)
        _RimColor ("Bone rim", Color) = (.85,.96,1,1)
    }
    SubShader
    {
        Tags { "Queue"="Transparent+10" "RenderType"="Transparent" }
        Cull Back
        ZWrite Off
        Blend SrcAlpha OneMinusSrcAlpha
        Pass
        {
            CGPROGRAM
            #pragma vertex Vertex
            #pragma fragment Fragment
            #include "UnityCG.cginc"

            struct Input { float4 vertex : POSITION; float3 normal : NORMAL; };
            struct Data { float4 clip : SV_POSITION; float3 world : TEXCOORD0; float3 normal : TEXCOORD1; };

            float _BodyOpacity;
            fixed4 _BoneColor, _RimColor;

            Data Vertex(Input vertex)
            {
                Data result;
                result.clip = UnityObjectToClipPos(vertex.vertex);
                result.world = mul(unity_ObjectToWorld, vertex.vertex).xyz;
                result.normal = UnityObjectToWorldNormal(vertex.normal);
                return result;
            }

            fixed4 Fragment(Data data) : SV_Target
            {
                float3 normal = normalize(data.normal);
                float3 view = normalize(_WorldSpaceCameraPos.xyz - data.world);
                float edge = pow(1 - saturate(dot(normal, view)), 2.2);
                float key = .53 + .42 * saturate(dot(normal, normalize(float3(.32,.68,.61))));
                float3 bone = lerp(_BoneColor.rgb * key, _RimColor.rgb, edge);
                return fixed4(bone, lerp(_BodyOpacity, .89, edge));
            }
            ENDCG
        }
    }
}

