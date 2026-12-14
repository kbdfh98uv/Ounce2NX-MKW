/* Part of the local-only 917504 decoder audit. All module edits are in RAM. */
static uint8_t *definition(const char *name)
{
    size_t len = strlen(name) + 1;
    for (unsigned i = 0; i < g_b.lay.count; ++i) {
        const O2nModuleLayout *m = &g_b.lay.mod[i];
        const O2nNsoHeader *h = &m->hdr;
        uint8_t *ro = (uint8_t *)(uintptr_t)g_b.src + m->offset + h->seg[1].mem_off;
        assert((uint64_t)h->seg[1].mem_off + h->dynsym_off + h->dynsym_size <= m->size);
        assert((uint64_t)h->seg[1].mem_off + h->dynstr_off + h->dynstr_size <= m->size);
        for (uint64_t pos = 0; pos + 24 <= h->dynsym_size; pos += 24) {
            uint8_t *sym = ro + h->dynsym_off + pos;
            uint32_t n = o2n_rd32(sym);
            if ((sym[6] || sym[7]) && (sym[4] & 15) == 2 && n + len <= h->dynstr_size &&
                !memcmp(ro + h->dynstr_off + n, name, len)) {
                return sym;
            }
        }
    }
    return NULL;
}

/* Hide definitions via st_shndx so shared suffixes in .dynstr stay intact. */
static void without(O2nRewriteTarget *t, const char *const *names, unsigned n, bool accepted)
{
    uint8_t *sym[4], saved[4][2];
    assert(n && n <= O2N_ARRAY_SIZE(sym));
    for (unsigned i = 0; i < n; ++i) {
        sym[i] = definition(names[i]);
        assert(sym[i]);
        memcpy(saved[i], sym[i] + 6, 2);
        memset(sym[i] + 6, 0, 2);
        assert(!find_sym(names[i], false));
    }
    assert(vdec_complete(false) == accepted);
    if (!accepted) {
        char err[256] = {0};
        uint64_t used = t->patch_used;
        assert(install_vdec(t, err, sizeof(err)) == 0);
        assert(t->patch_used == used && !sdk_functions.create_system_event);
    }
    for (unsigned i = 0; i < n; ++i) memcpy(sym[i] + 6, saved[i], 2);
}

int main(int argc, char **argv)
{
    char err[256] = {0};
    FILE *files[O2N_MAX_MODULES];
    long sizes[O2N_MAX_MODULES];
    assert(argc == 6);
    for (int i = 0; i < argc - 1; ++i) {
        FILE *f = fopen(argv[i + 1], "rb");
        assert(f && !fseek(f, 0, SEEK_END));
        files[i] = f;
        sizes[i] = ftell(f);
        rewind(f);
        O2nNsoHeader h;
        if (sizes[i] <= 0 || o2n_nso_read_header(f, sizes[i], &h, err, sizeof(err))) {
            fprintf(stderr, "module %d: %s\n", i, err);
            return 1;
        }
        o2n_layout_add(&g_b.lay, "module", &h);
    }
    O2nRewriteOptions opt = {.scale_ticks = true, .gate_entry = 0x7000000};
    uint64_t words = o2n_hook_reserve_words(g_o2n_vdec_hook_count);
    o2n_layout_finish(&g_b.lay, 0);
    uint8_t *images = calloc(1, g_b.lay.patch_offset);
    assert(images);
    g_b.src = (uintptr_t)images;
    g_b.dst = 0x100000000ull;
    for (unsigned i = 0; i < g_b.lay.count; ++i) {
        const O2nModuleLayout *m = &g_b.lay.mod[i];
        uint8_t *dst = images + m->offset;
        assert(!o2n_nso_load(&m->hdr, files[i], sizes[i], dst, m->size, err, sizeof(err)));
        fclose(files[i]);
        O2nRewriteStats st;
        o2n_rewrite_scan((uint32_t *)dst, m->hdr.seg[0].size / 4, &opt, &st);
        assert(!st.unsupported);
        words += st.patch_words;
    }
    o2n_layout_finish(&g_b.lay, words);
    O2nRewriteTarget t = {
        .patch = calloc(1, g_b.lay.patch_size),
        .patch_addr = g_b.dst + g_b.lay.patch_offset,
        .patch_cap = g_b.lay.patch_size / 4,
    };
    assert(t.patch);
    for (unsigned i = 0; i < g_b.lay.count; ++i) {
        const O2nModuleLayout *m = &g_b.lay.mod[i];
        t.text = (uint32_t *)(images + m->offset);
        t.text_addr = g_b.dst + m->offset;
        t.text_words = m->hdr.seg[0].size / 4;
        O2nRewriteStats st;
        assert(!o2n_rewrite_apply(&t, &opt, &st, err, sizeof(err)));
    }
    assert(vdec_complete(true));
    unsigned required = 0, available = 0;
    for (unsigned i = 0; i < g_o2n_vdec_hook_count; ++i) {
        uint64_t addr = find_sym(g_o2n_vdec_hooks[i].name, false);
        if (!g_o2n_vdec_hook_optional[i]) {
            assert(addr);
            without(&t, &g_o2n_vdec_hooks[i].name, 1, false);
            ++required;
        }
        if (addr) ++available;
    }
    unsigned variants = 0;
    for (unsigned i = 0; i < g_o2n_vdec_abi_group_count; ++i) {
        const char *names[4];
        unsigned found = 0;
        for (unsigned k = 0; k < 4; ++k) {
            const char *name = g_o2n_vdec_abi_groups[i].variants[k];
            if (!name || !find_sym(name, false)) continue;
            assert(i == 0 ? k >= 2 : k == 1);
            unsigned matches = 0;
            for (unsigned j = 0; j < g_o2n_vdec_hook_count; ++j) {
                if (!strcmp(name, g_o2n_vdec_hooks[j].name)) ++matches;
            }
            assert(matches == 1);
            names[found++] = name;
        }
        assert(found == (i == 0 ? 2u : 1u));
        without(&t, names, found, false);
        if (found == 2) {
            without(&t, &names[0], 1, true);
            without(&t, &names[1], 1, true);
        }
        variants += found;
    }
    unsigned optional = 0;
    for (unsigned i = 0; i < g_o2n_vdec_sym_count; ++i) {
        const O2nHookSym *s = &g_o2n_vdec_syms[i];
        assert(!s->object);
        without(&t, &s->name, 1, s->optional);
        optional += s->optional;
    }
    assert(required == 21 && g_o2n_vdec_abi_group_count == 4 && variants == 5);
    assert(g_o2n_vdec_sym_count == 9 && optional == 1);
    assert(!find_sym("_ZN2nn5codec29CalculateVp9DecoderWorkBufferEPmS1_mtt", false));
    int count = install_vdec(&t, err, sizeof(err));
    if (count < 0) fprintf(stderr, "%s\n", err);
    assert(count > 0 && (unsigned)count == available);
    unsigned helpers = 0;
    for (unsigned i = 0; i < g_o2n_vdec_sym_count; ++i) {
        const O2nHookSym *s = &g_o2n_vdec_syms[i];
        uint64_t value;
        memcpy(&value, (uint8_t *)&sdk_functions + s->off, sizeof(value));
        assert(value == find_sym(s->name, s->object));
        assert(value || s->optional);
        if (value) ++helpers;
    }
    unsigned verified = 0;
    for (unsigned i = 0; i < g_o2n_vdec_hook_count; ++i) {
        uint64_t addr = find_sym(g_o2n_vdec_hooks[i].name, false);
        if (!addr) continue;
        uint32_t insn = o2n_rd32(images + (addr - g_b.dst));
        assert(insn >> 26 == 5); /* B */
        uint64_t stub = addr + 4ull * (insn & 0x3ffffff);
        assert(stub >= t.patch_addr && stub + 24 <= t.patch_addr + t.patch_used * 4);
        uint32_t *v = t.patch + (stub - t.patch_addr) / 4;
        assert(v[0] == (0x52800011u | (i << 5)));
        assert(v[1] == 0x58000070 && v[2] == 0xd61f0200);
        assert(o2n_rd64((uint8_t *)(v + 4)) == g_o2n_vdec_hooks[i].target);
        ++verified;
    }
    assert(helpers == 9 && verified == 77 && g_o2n_vdec_hook_count == 97);
    puts("PASS 33 incomplete decoder sets rejected before installation, 3 alternatives accepted");
    printf("PASS %u common hooks, %u ABI groups, %u variants, %u helpers, %u/%u decoder entries\n",
           required, g_o2n_vdec_abi_group_count, variants, helpers, verified, g_o2n_vdec_hook_count);
    free(images);
    free(t.patch);
    return 0;
}
