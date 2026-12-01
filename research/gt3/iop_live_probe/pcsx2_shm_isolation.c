/* Linux-only research launcher shim for two stock PCSX2 processes.
 *
 * Stock PCSX2 2.9.129 can attempt shm_open("/GS.mem", O_EXCL), making
 * the second emulator abort with "Failed to open /GS.mem due to File
 * exists". Keep each emulator's GS memory in an independently named
 * POSIX shared memory object. Does not modify emulator/game code or
 * intercept any PS2 traffic. Test-process only: set PINELINK_SHM_SUFFIX
 * to a unique alphanumeric value on *each* emulator process.
 *
 * Build: cc -shared -fPIC -Wall -Wextra -Werror -o /tmp/pine-shm.so \
 *        pcsx2_shm_isolation.c -ldl
 * Launch: PINELINK_SHM_SUFFIX=A LD_PRELOAD=/tmp/pine-shm.so pcsx2...
 *         PINELINK_SHM_SUFFIX=B LD_PRELOAD=/tmp/pine-shm.so pcsx2...
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>

static const char *mapped(const char *name, char output[128]) {
    const char *suffix=getenv("PINELINK_SHM_SUFFIX");
    size_t i;
    if(!name || strcmp(name,"/GS.mem")!=0 || !suffix || !*suffix)
        return name;
    for(i=0;suffix[i];++i) {
        char c=suffix[i];
        if(i>=48 || !((c>='A'&&c<='Z') ||
                      (c>='a'&&c<='z') ||
                      (c>='0'&&c<='9')))return name;
    }
    if(snprintf(output,128,"/GS.mem.PiNE.%s",suffix)>=128)return name;
    return output;
}

int shm_open(const char *name,int flags,mode_t mode) {
    static int (*real_fn)(const char*,int,mode_t);
    char buffer[128];
    if(!real_fn)real_fn=dlsym(RTLD_NEXT,"shm_open");
    if(!real_fn)return -1;
    return real_fn(mapped(name,buffer),flags,mode);
}

int shm_unlink(const char *name) {
    static int (*real_fn)(const char*);
    char buffer[128];
    if(!real_fn)real_fn=dlsym(RTLD_NEXT,"shm_unlink");
    if(!real_fn)return -1;
    return real_fn(mapped(name,buffer));
}
