#pragma once
#include <deko3d.h>
#include "o2n/mesh_binding.h"

/* Service thread only. The caller owns the cache for this physical command
 * stream, must invalidate it after any ordinary compute/helper binds or
 * list/queue reset, and handle deko3d command-buffer errors. No GPU dispatch. */
bool o2n_mb_bind_compute(DkCmdBuf cb,O2nMbCache *cache,const O2nMbBinds *want);
