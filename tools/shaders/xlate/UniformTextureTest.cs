using Ryujinx.Graphics.Shader;
using Ryujinx.Graphics.Shader.Translation;
using System;
using System.Buffers.Binary;
using System.Linq;
using System.Text.Json.Nodes;

// Synthetic TEX with no other UBO reads. The handle must keep the UBO live.
static class UniformTextureTest
{
    static ShaderProgram Sample(int bank, int word, bool pools = true, bool separate = true)
    {
        const int header = 0x80;
        byte[] code = new byte[header + 4 * 16];
        BinaryPrimitives.WriteInt32LittleEndian(code, (int)ShaderStage.Fragment << 10);
        BinaryPrimitives.WriteInt32LittleEndian(code.AsSpan(0x48), 1);
        const ulong always = 7UL << 12;
        const ulong noBarrier = 7UL << 46;
        const ulong mov = noBarrier | (15UL << 8);
        Emit(0, always | 0x802 | (2UL << 16), mov); // MOV R2, 0
        Emit(1, always | 0x802 | (3UL << 16) | (0x3f000000UL << 32), mov); // MOV R3, 0.5
        Emit(2, always | 0xb60 | (2UL << 24) | (255UL << 32) |
                ((ulong)word << 40) | ((ulong)bank << 54) | (1UL << 61),
                255 | (1UL << 8) | (7UL << 17)); // TEX 2D, R0.x, R2:R3
        Emit(3, always | 0x94d, noBarrier | (7UL << 23) | (1UL << 52)); // EXIT

        var host = new JsonObject
        {
            ["QueryHostBindlessPoolHandles"] = pools,
            ["QueryHostSupportsSeparateSampler"] = separate,
        };
        var accessor = new Accessor(code, new JsonObject { ["stage"] = "ps" }, host) { Glsl = true };
        var options = new TranslationOptions(TargetLanguage.Glsl, TargetApi.OpenGL, TranslationFlags.Ampere);
        return Translator.CreateContext(0, accessor, options).Translate();

        void Emit(int i, ulong low, ulong high)
        {
            int offset = header + i * 16;
            BinaryPrimitives.WriteUInt64LittleEndian(code.AsSpan(offset), low);
            BinaryPrimitives.WriteUInt64LittleEndian(code.AsSpan(offset + 8), high);
        }
    }

    public static int Run()
    {
        foreach (var (bank, word, handle) in new[] { (3, 4, "fp_c3.data[1].x"), (16, 7, "fp_c16.data[1].w") })
        {
            ShaderProgram p = Sample(bank, word);
            if (!p.Info.CBuffers.Any(b => b.Slot == bank) || p.Info.Textures.Count != 2 ||
                !p.Info.Textures.Any(t => t.Type == SamplerType.Texture2D && t.ArrayLength == 1 << 20) ||
                !p.Info.Textures.Any(t => t.Type == SamplerType.None && t.ArrayLength == 1 << 12) ||
                !p.Code.Contains("texture(sampler2D(uvec2(") || p.Code.Contains("uniform sampler2D") ||
                !p.Code.Contains($"floatBitsToInt({handle}) & 0xFFFFF") ||
                !p.Code.Contains($"floatBitsToUint({handle}) >> 20") || !p.Code.Contains("<< 20"))
            {
                Console.Error.WriteLine($"uniform-texture: unexpected pool access for c[{bank}] word {word}\n{p.Code}");
                return 1;
            }
        }

        foreach (var (p, slot, word) in new[] {
            (Sample(2, 8), -1, 8), (Sample(3, 4, pools: false), 3, 4), (Sample(3, 4, separate: false), 3, 4) })
        {
            if (p.Info.Textures.Count != 1 || p.Info.Textures[0].CbufSlot != slot ||
                p.Info.Textures[0].HandleIndex != word || !p.Code.Contains("uniform sampler2D"))
            {
                Console.Error.WriteLine($"uniform-texture: unexpectedly changed static binding\n{p.Code}");
                return 1;
            }
        }

        Console.WriteLine("uniform-texture: Ampere TEX UBO handles and static controls passed");
        return 0;
    }
}
