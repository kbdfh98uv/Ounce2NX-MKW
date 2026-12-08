#include "o2n/config.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static O2nGameInfo gi;
int main(int argc, char **argv) {
    assert(argc == 2);
    FILE *f=fopen(argv[1],"w");assert(f);
    fputs("title_id = 1\nmemory = lazy_required\nlazy_heap_mib = 9728\nlazy_chunk_kib = 64\n",f);fclose(f);
    assert(o2n_game_info_load(&gi,argv[1]));assert(gi.memory==O2N_MEMORY_LAZY_REQUIRED);assert(gi.lazy_heap_mib==9728 && gi.lazy_chunk_kib==64 && !gi.mem_bad_line);
    f=fopen(argv[1],"w");assert(f);fputs("title_id = 1\nmemory = lazy_required\nlazy_chunk_kib = 3\n",f);fclose(f);assert(o2n_game_info_load(&gi,argv[1]));assert(gi.memory==O2N_MEMORY_LAZY_REQUIRED && gi.mem_bad_line==3);
    f=fopen(argv[1],"w");assert(f);fputs("title_id = 1\nmemory = real\n",f);fclose(f);assert(o2n_game_info_load(&gi,argv[1]));assert(gi.memory==O2N_MEMORY_REAL);
    f=fopen(argv[1],"w");assert(f);fputs("title_id = 1\n",f);fclose(f);assert(o2n_game_info_load(&gi,argv[1]));assert(gi.memory==O2N_MEMORY_LAZY);
    puts("4 memory profile cases passed");return 0;
}
