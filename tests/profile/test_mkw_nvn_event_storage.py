"""Host test of real NVN event-builder bodies and the runtime ABI header."""
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def body(source, name):
    match = re.search(r'^static [^\n]+\b' + name + r'\([^\n]*\)\n\{.*?\n\}', source, re.M | re.S)
    if not match:
        raise AssertionError(name)
    return match[0]


class EventStorage(unittest.TestCase):
    def test_roundtrip_and_no_object_overwrite(self):
        source = (ROOT / 'src/common/nvn_state.c').read_text()
        names = ('nvnEventBuilderSetDefaults', 'nvnEventBuilderSetStorage',
                 'nvnEventBuilderGetMemoryPool', 'nvnEventBuilderGetMemoryOffset',
                 'nvnEventBuilderGetStorage')
        funcs = '\n'.join(body(source, n) for n in names)
        with tempfile.TemporaryDirectory() as temp:
            p = pathlib.Path(temp)
            (p / 'event.c').write_text('#include <assert.h>\n#include "o2n/nvn_abi.h"\n' + funcs + r'''
int main(void) {
    NvnPool pool = {0};
    struct { uint64_t before; NvnEventBuilder builder; uint64_t after; } x = {0};
    struct { uint64_t before; int64_t offset; uint64_t after; } out = {0};
    x.before = 0x1234; x.after = 0x5678;
    out.before = 0xabc; out.after = 0xdef;
    nvnEventBuilderSetDefaults(&x.builder);
    out.offset = -1;
    assert(nvnEventBuilderGetStorage(&x.builder, &out.offset) == NULL && out.offset == 0);
    nvnEventBuilderSetStorage(&x.builder, &pool, INT64_C(0x100000080));
    assert(nvnEventBuilderGetStorage(&x.builder, &out.offset) == &pool);
    assert(out.offset == INT64_C(0x100000080));
    assert(x.builder.pool == &pool && x.builder.off == out.offset);
    assert(x.before == 0x1234 && x.after == 0x5678);
    assert(out.before == 0xabc && out.after == 0xdef);
    return 0;
}
''')
            subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                            '-I' + str(ROOT / 'include'), str(p / 'event.c'), '-o', str(p / 'event')], check=True)
            subprocess.run([str(p / 'event')], check=True)


if __name__ == '__main__':
    unittest.main()
