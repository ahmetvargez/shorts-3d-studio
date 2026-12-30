Shader "ShortsStudio/CutawayBox"
{
    Properties
    {
        _BaseColor ("Base Color", Color) = (0.65, 0.67, 0.70, 1)
        _BaseMap ("Base Map", 2D) = "white" {}
        _CutEdgeColor ("Cut Edge Color", Color) = (0.95, 0.55, 0.15, 1)
        _EdgeWidth ("Cut Edge Width", Range(0.0, 0.25)) = 0.04
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
        Cull Off

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode"="UniversalForward" }

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            TEXTURE2D(_BaseMap);
            SAMPLER(sampler_BaseMap);

            CBUFFER_START(UnityPerMaterial)
                float4 _BaseColor;
                float4 _CutEdgeColor;
                float _EdgeWidth;
            CBUFFER_END

            float _CutEnabled;
            float4 _CutPlane;

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS : NORMAL;
                float2 uv : TEXCOORD0;
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                float3 normalWS : TEXCOORD1;
                float2 uv : TEXCOORD2;
            };

            Varyings vert(Attributes IN)
            {
                Varyings OUT;
                VertexPositionInputs posInputs = GetVertexPositionInputs(IN.positionOS.xyz);
                VertexNormalInputs normInputs = GetVertexNormalInputs(IN.normalOS);
                OUT.positionCS = posInputs.positionCS;
                OUT.positionWS = posInputs.positionWS;
                OUT.normalWS = normInputs.normalWS;
                OUT.uv = IN.uv;
                return OUT;
            }

            half4 frag(Varyings IN, bool isFrontFace : SV_IsFrontFace) : SV_Target
            {
                if (_CutEnabled > 0.5)
                {
                    float dist = dot(IN.positionWS, _CutPlane.xyz) + _CutPlane.w;
                    clip(dist);
                    if (dist < _EdgeWidth)
                    {
                        return _CutEdgeColor;
                    }
                }

                float3 n = normalize(isFrontFace ? IN.normalWS : -IN.normalWS);
                Light mainLight = GetMainLight();
                float ndotl = saturate(dot(n, mainLight.direction));
                half3 albedo = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, IN.uv).rgb * _BaseColor.rgb;
                half3 lit = albedo * (mainLight.color * ndotl + half3(0.32, 0.36, 0.42));
                return half4(lit, 1.0);
            }
            ENDHLSL
        }
    }
}
