// Exercise the opt-in ABI using only synthesized Ampere instructions.
using Ryujinx.Graphics.Shader;
using Ryujinx.Graphics.Shader.Translation;
using System;
using System.Buffers.Binary;
using System.Linq;
using System.Text.Json.Nodes;

static class RawWindowTest
{
    public static int Run()
    {
        var host = new JsonObject { ["QueryHostRawWindow"] = true };
        var job = new JsonObject { ["stage"] = "cs", ["local"] = new JsonArray(1, 1, 1) };
        var acc = new Accessor([], job, host);
        var off = new Accessor([], job, null) { Glsl = true };
        if (off.QueryHostRawWindow() || acc.QueryHostRawWindow())
            throw new InvalidOperationException("Raw window must be opt-in and GLSL only.");
        acc.Glsl = true;
        acc.MeshBody = true;
        if (acc.QueryHostRawWindow())
            throw new InvalidOperationException("Raw window reached diagnostic mesh mode.");

        var options = new TranslationOptions(TargetLanguage.Glsl, TargetApi.OpenGL,
                                             TranslationFlags.Ampere | TranslationFlags.Compute);
        byte[] code = new byte[5 * 16];
        const ulong noBarrier = 7UL << 46;
        Emit(0, 0x802 | (2UL << 16) | (8UL << 32), noBarrier | (15UL << 8)); // MOV R2, 8
        Emit(1, 0x802 | (3UL << 16) | (1UL << 32), noBarrier | (15UL << 8)); // MOV R3, 1
        Emit(2, 0x381 | (2UL << 24), (4UL << 9) | (1UL << 8)); // LDG R0, [R2.64]
        Emit(3, 0x386 | (2UL << 24) | (4UL << 40), noBarrier | (4UL << 9) | (1UL << 8) | (1UL << 52)); // STG [R2.64+4], R0
        Emit(4, 0x94d, noBarrier | (7UL << 23)); // EXIT

        ShaderProgram Translate() => Translator.CreateContext(0, new Accessor(code, job, host) { Glsl = true }, options).Translate();
        var program = Translate();
        var buffers = program.Info.SBuffers.OrderBy(b => b.SbCbOffset).ToArray();
        if (buffers.Length != 4 || buffers.Where((b, i) => b.SbCbSlot != 255 || b.SbCbOffset != i).Any() ||
            buffers.Select(b => b.Binding).Distinct().Count() != 4 ||
            !program.Code.Contains("LoadMultiRawWindow(8, 1)") || !program.Code.Contains("StoreMultiRawWindow(12, 1,") ||
            program.Code.Split("atomicOr(").Length != 3)
            throw new InvalidOperationException("Mixed raw LDG/STG must share four bindings and report misses independently.");

        // The physical vector optimization must not consume a word of the GLSL pair.
        Emit(2, 0x381 | (2UL << 24), (5UL << 9) | (1UL << 8));
        Emit(3, 0x386 | (2UL << 24) | (8UL << 40), noBarrier | (5UL << 9) | (1UL << 8) | (1UL << 52));
        string pair = Translate().Code;
        if (!pair.Contains("LoadMultiRawWindow(8, 1)") || !pair.Contains("LoadMultiRawWindow(12, 1)") ||
            !pair.Contains("StoreMultiRawWindow(16, 1,") || !pair.Contains("StoreMultiRawWindow(20, 1,"))
            throw new InvalidOperationException("Raw LDG.64/STG.64 lost a word.");

        Emit(3, 0x386 | (2UL << 24) | (4UL << 40), noBarrier | (4UL << 9) | (1UL << 8) | (1UL << 52));
        Emit(2, 0x381 | (2UL << 24), 1UL << 8); // LDG.U8 R0, [R2.64]
        ExpectUnsupported("Load GlobalMemoryU8");
        Emit(2, 0x3a8 | (2UL << 24) | (3UL << 32), 1UL << 8); // ATOMG.ADD R0, [R2.64], R3
        ExpectUnsupported("AtomicAdd GlobalMemory");
        Console.WriteLine("raw-window: scalar and paired LDG/STG, binding reuse, fault writes, LDG.U8 and ATOMG rejection passed");
        return 0;

        void ExpectUnsupported(string operation)
        {
            try
            {
                Translate();
                throw new InvalidOperationException($"Unsupported raw {operation} was accepted.");
            }
            catch (NotSupportedException ex) when (ex.Message.StartsWith($"Raw window ABI v1: {operation}", StringComparison.Ordinal))
            {
                // The unsupported access must fail translation before packaging.
            }
        }

        void Emit(int i, ulong low, ulong high)
        {
            BinaryPrimitives.WriteUInt64LittleEndian(code.AsSpan(16 * i), low | (7UL << 12));
            BinaryPrimitives.WriteUInt64LittleEndian(code.AsSpan(16 * i + 8), high);
        }
    }
}
