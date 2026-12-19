#pragma once
#include "o2n/nvn_raw.h"
#include <deko3d.h>

/* Allocated lazily. A slot belongs to a single command list and may not be
 * overwritten until that list's fence completes and its log has been read. */
#define O2N_RAW_SLOTS 3
typedef struct {
    DkMemBlock block;
    DkFence fence;
    bool flight;
} O2nRawPage;
typedef struct {
    O2nRawPage pages[O2N_RAW_SLOTS];
    O2nRawPage *current;
    DkBufExtents bind[4];
    uint32_t errors;
    O2nRawStatus fault;
} O2nRawQueue;

O2nRawStatus o2n_raw_poll(O2nRawQueue *r);
O2nRawStatus o2n_raw_record(O2nRawQueue *r, DkDevice dev, DkCmdBuf cb,
                            DkMemBlock (*make)(const DkMemBlockMaker *),
                            O2nRawStatus (*build)(O2nRawMap *));
void o2n_raw_signal(O2nRawQueue *r, DkCmdBuf cb);
void o2n_raw_submitted(O2nRawQueue *r, bool ok);
void o2n_raw_destroy_idle(O2nRawQueue *r);
